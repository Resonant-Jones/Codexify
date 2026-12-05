import time
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import fakeredis
import pytest
from fastapi import HTTPException

from guardian.core import scout_push
from guardian.core.scout_account_transport import account_route
from guardian.core.session_store import SessionStore

SUBJECT = "scout@example.invalid"


def test_push_transport_is_admitted_only_for_exact_methods():
    path = "/api/auth/scout/push-watches"
    assert account_route(path, "PUT")
    assert account_route(path, "DELETE")
    assert not account_route(path, "GET")
    assert not account_route(path, "POST")
    assert not account_route(path + "/123", "PUT")


def test_session_delivery_lease_is_bounded_and_dies_with_logout():
    redis = fakeredis.FakeRedis()
    session = SessionStore(redis)
    token = "synthetic bearer fixture"
    session.store(token, SUBJECT, 120)
    identity = session.lease_delivery(token, SUBJECT, 500)
    key = session.delivery_key(identity)
    assert token not in key
    assert redis.get(key) == SUBJECT.encode()
    assert 0 < redis.ttl(key) <= 120

    session.revoke(token)
    assert redis.get(key) is None
    with pytest.raises(ValueError):
        session.lease_delivery(token, SUBJECT, 120)


def test_registration_rejects_the_wrong_thread_before_accessing_redis(monkeypatch):
    monkeypatch.setattr(
        scout_push, "authorize_task_event_read",
        lambda *args, **kwargs: SimpleNamespace(thread_id=5, thread={"user_id": "account-a"}),
    )
    redis_client = Mock(side_effect=AssertionError("Redis dispatch crossed the authority boundary"))
    monkeypatch.setattr(scout_push, "get_redis_client", redis_client)
    body = scout_push.PushWatchInput(
        generation=uuid4(), watch_id=uuid4(), task_id="chat-task", thread_id=99, alert_token="ab" * 32,
    )
    principal = scout_push.RequestUserScope(account_id="account-a", subject_id=SUBJECT, multi_user_enabled=True)
    with pytest.raises(HTTPException) as exc:
        scout_push.register_watch(body, token="unused", expires_at=int(time.time()) + 100,
                                  principal=principal, chatlog_db=object())
    assert exc.value.status_code == 404
    redis_client.assert_not_called()


def test_missing_assistant_row_does_not_report_ready(monkeypatch):
    watch = scout_push.Watch("watch-id", "gen", "account-a", SUBJECT, "scope", "task", 5, 500)
    monkeypatch.setattr(
        scout_push, "authorize_task_event_read", lambda *args, **kwargs: SimpleNamespace(thread_id=5)
    )
    monkeypatch.setattr(
        scout_push, "get_chat_completion_attempt_by_task_id",
        lambda *args: {"thread_id": 5, "completed_message_id": 11},
    )
    session = Mock()
    session.query.return_value.filter.return_value.first.return_value = None
    db = SimpleNamespace(_sa_session=lambda: nullcontext(session))

    assert scout_push._phase(db, Mock(), watch) == "waiting"

    session.query.return_value.filter.return_value.first.return_value = (11,)
    assert scout_push._phase(db, Mock(), watch) == "ready"


def test_terminal_watch_sends_both_channels_once_and_exposes_only_opaque_id(monkeypatch):
    now = int(time.time())
    redis = fakeredis.FakeRedis()
    monkeypatch.setattr(redis, "lock", lambda *args, **kwargs: nullcontext())
    monkeypatch.setattr(scout_push, "role_for_preview_email", lambda _: "guest")
    monkeypatch.setattr(scout_push, "_phase", lambda *args: "ready")
    watch = scout_push.Watch(
        str(uuid4()), str(uuid4()), "account-a", SUBJECT, "scoped-session", "private-task", 5,
        now + 100, "ab" * 32, "cd" * 32,
    )
    redis.set(SessionStore.delivery_key(watch.session_id), SUBJECT)
    scout_push._save(redis, watch, now)
    sender = Mock()
    sender.send.return_value = "accepted"
    client = Mock()

    scout_push._poll_watch(redis, sender, client, None, watch.watch_id, now)
    scout_push._poll_watch(redis, sender, client, None, watch.watch_id, now + 12)

    assert sender.send.call_count == 2
    live, alert = (call.args for call in sender.send.call_args_list)
    assert live[2] == "liveactivity"
    assert live[3]["aps"]["event"] == "end"
    assert live[3]["aps"]["content-state"] == {"phase": "ready"}
    assert alert[2] == "alert"
    assert alert[3]["watch_id"] == watch.watch_id
    assert watch.task_id not in str(alert[3])
    assert SUBJECT not in str(alert[3])
    assert redis.zscore(scout_push._DUE, watch.watch_id) is None


def test_opt_out_suppresses_already_registered_delivery(monkeypatch):
    now = int(time.time())
    redis = fakeredis.FakeRedis()
    monkeypatch.setattr(redis, "lock", lambda *args, **kwargs: nullcontext())
    monkeypatch.setattr(scout_push, "get_redis_client", lambda: redis)
    monkeypatch.setattr(scout_push, "role_for_preview_email", lambda _: "guest")
    generation = uuid4()
    watch = scout_push.Watch(
        str(uuid4()), str(generation), "account-a", SUBJECT, "scoped-session", "task", 5, now + 100,
        "ab" * 32,
    )
    redis.set(SessionStore.delivery_key(watch.session_id), SUBJECT)
    scout_push._save(redis, watch, now)
    scout_push.retire_generation(watch.owner, generation)
    sender = Mock()
    scout_push._poll_watch(redis, sender, Mock(), None, watch.watch_id, now)
    sender.send.assert_not_called()
    assert redis.get(scout_push._watch_key(watch.watch_id)) is None


def test_streaming_progress_survives_more_than_24_events(monkeypatch):
    redis = fakeredis.FakeRedis()
    watch = scout_push.Watch("watch-id", "gen", "account-a", SUBJECT, "scope", "task", 5, 500, activity_token="ab")
    monkeypatch.setattr(scout_push, "authorize_task_event_read", lambda *args, **kwargs: SimpleNamespace(thread_id=5))
    monkeypatch.setattr(scout_push, "get_chat_completion_attempt_by_task_id", lambda *args: {"thread_id": 5})
    redis.xadd(scout_push._stream_key("task"), {"type": "task.state", "data": '{"task_id":"task","thread_id":5,"state":"STREAMING"}'})
    for _ in range(30):
        redis.xadd(scout_push._stream_key("task"), {"type": "task.progress", "data": '{"thread_id":5,"token":"x"}'})
    assert scout_push._phase(None, redis, watch) == "working"


def test_terminal_state_takes_precedence_over_streaming_progress(monkeypatch):
    redis = fakeredis.FakeRedis()
    watch = scout_push.Watch("watch-id", "gen", "account-a", SUBJECT, "scope", "task", 5, 500, activity_token="ab")
    monkeypatch.setattr(scout_push, "authorize_task_event_read", lambda *args, **kwargs: SimpleNamespace(thread_id=5))
    monkeypatch.setattr(scout_push, "get_chat_completion_attempt_by_task_id", lambda *args: {"thread_id": 5, "terminal_event_type": "task.failed"})
    redis.xadd(scout_push._stream_key("task"), {"type": "task.progress", "data": '{"thread_id":5,"token":"x"}'})
    assert scout_push._phase(None, redis, watch) == "failed"


def test_chunk_progress_requires_the_authorized_task_and_thread(monkeypatch):
    redis = fakeredis.FakeRedis()
    watch = scout_push.Watch("watch-id", "gen", "account-a", SUBJECT, "scope", "task", 5, 500, activity_token="ab")
    monkeypatch.setattr(scout_push, "authorize_task_event_read", lambda *args, **kwargs: SimpleNamespace(thread_id=5))
    monkeypatch.setattr(scout_push, "get_chat_completion_attempt_by_task_id", lambda *args: {"thread_id": 5})
    redis.xadd(scout_push._stream_key("task"), {"type": "task.chunk", "data": '{"task_id":"other","thread_id":5,"delta":"x"}'})
    redis.xadd(scout_push._stream_key("task"), {"type": "task.progress", "data": '{"thread_id":6,"token":"x"}'})
    assert scout_push._phase(None, redis, watch) == "waiting"
    redis.xadd(scout_push._stream_key("task"), {"type": "task.chunk", "data": '{"task_id":"task","thread_id":5,"delta":"x"}'})
    assert scout_push._phase(None, redis, watch) == "working"


def test_poll_drains_a_bounded_batch_larger_than_eight(monkeypatch):
    now = int(time.time())
    redis = fakeredis.FakeRedis()
    for i in range(80):
        redis.zadd(scout_push._DUE, {str(i): now})
    monkeypatch.setattr(scout_push, "get_redis_client", lambda: redis)
    monkeypatch.setattr(scout_push, "_poll_watch", lambda client, sender, http, db, watch_id, current: client.zadd(scout_push._DUE, {watch_id: current + 12}))
    scout_push._poll(Mock(), None)
    assert redis.zcount(scout_push._DUE, "-inf", now) == 16


def test_concurrent_admission_never_exceeds_capacity(monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    redis = fakeredis.FakeRedis()
    locks = {}
    gate = threading.Lock()

    def named_lock(name, **kwargs):
        with gate:
            return locks.setdefault(name, threading.Lock())

    monkeypatch.setattr(redis, "lock", named_lock)
    monkeypatch.setattr(scout_push, "_MAX_WATCHES", 1)
    monkeypatch.setattr(scout_push, "get_redis_client", lambda: redis)
    monkeypatch.setattr(scout_push, "redis_operation_scope", nullcontext)
    monkeypatch.setattr(scout_push, "postgres_operation_scope", lambda _: nullcontext())
    monkeypatch.setattr(scout_push, "authorize_task_event_read", lambda *a, **kw: SimpleNamespace(thread_id=5, thread={"user_id": "account-a"}))
    monkeypatch.setattr(scout_push, "get_session_store", lambda: SimpleNamespace(lease_delivery=lambda *a: "session"))
    principal = scout_push.RequestUserScope(account_id="account-a", subject_id=SUBJECT, multi_user_enabled=True)
    start = threading.Barrier(2)

    def register(_):
        watch = scout_push.PushWatchInput(generation=uuid4(), watch_id=uuid4(), task_id="task", thread_id=5, alert_token="ab" * 32)
        start.wait(timeout=5)
        try:
            scout_push.register_watch(watch, token="fixture", expires_at=int(time.time()) + 120, principal=principal, chatlog_db=None)
            return 204
        except HTTPException as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(register, range(2)))
    assert sorted(results) == [204, 503]
    assert redis.zcard(scout_push._DUE) == 1


def test_poll_processes_watches_concurrently_and_bounds_each_batch(monkeypatch):
    import threading

    now = int(time.time())
    redis = fakeredis.FakeRedis()
    for i in range(80):
        redis.zadd(scout_push._DUE, {str(i): now})
    monkeypatch.setattr(scout_push, "get_redis_client", lambda: redis)
    barrier = threading.Barrier(16)

    def delivery(client, sender, http, db, watch_id, current):
        barrier.wait(timeout=5)
        client.zadd(scout_push._DUE, {watch_id: current + 12})

    monkeypatch.setattr(scout_push, "_poll_watch", delivery)
    scout_push._poll(Mock(), None)
    assert redis.zcount(scout_push._DUE, "-inf", now) == 16


def test_poll_retries_failed_delivery_without_leaking_credentials(monkeypatch, caplog):
    now = int(time.time())
    redis = fakeredis.FakeRedis()
    redis.zadd(scout_push._DUE, {"fixture-watch": now})
    monkeypatch.setattr(scout_push, "get_redis_client", lambda: redis)
    def failed(*args):
        raise RuntimeError("fixture-secret")
    monkeypatch.setattr(scout_push, "_poll_watch", failed)
    scout_push._poll(Mock(), None)
    assert redis.zscore(scout_push._DUE, "fixture-watch") >= now + 30
    assert "fixture-secret" not in caplog.text


def test_capacity_backlog_is_served_within_refresh_margin(monkeypatch):
    redis = fakeredis.FakeRedis()
    clock = [1_000]
    visited = []
    for i in range(scout_push._MAX_WATCHES):
        redis.zadd(scout_push._DUE, {str(i): clock[0]})
    monkeypatch.setattr(scout_push.time, "time", lambda: clock[0])
    monkeypatch.setattr(scout_push, "get_redis_client", lambda: redis)
    def delivery(client, sender, http, db, watch_id, now):
        visited.append((watch_id, now))
        client.zadd(scout_push._DUE, {watch_id: now + 120})
    monkeypatch.setattr(scout_push, "_poll_watch", delivery)
    for _ in range(4):
        scout_push._poll(Mock(), None)
        clock[0] += 4
        # Simulate expiry of the four-second cross-replica polling lease.
        redis.delete(scout_push._LOCK)
    assert len({watch_id for watch_id, _ in visited}) == scout_push._MAX_WATCHES
    assert max(visited_at for _, visited_at in visited) - 1_000 < 60


def test_busy_first_batch_does_not_starve_other_due_watches(monkeypatch):
    now = int(time.time())
    redis = fakeredis.FakeRedis()
    for index in range(scout_push._MAX_WATCHES):
        redis.zadd(scout_push._DUE, {f"{index:03}": now})
    monkeypatch.setattr(scout_push, "get_redis_client", lambda: redis)
    def delivery(client, sender, http, db, watch_id, current):
        if int(watch_id) >= 16:
            client.zadd(scout_push._DUE, {watch_id: current + 120})
    monkeypatch.setattr(scout_push, "_poll_watch", delivery)
    scout_push._poll(Mock(), None)
    assert redis.zcount(scout_push._DUE, "-inf", now) == 16


def test_overlapping_pollers_do_not_duplicate_terminal_delivery(monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager

    now = int(time.time())
    redis = fakeredis.FakeRedis()
    mutex = threading.Lock()
    entered = threading.Event()
    release = threading.Event()

    @contextmanager
    def watch_lock(*args, **kwargs):
        if not mutex.acquire(blocking=False):
            raise scout_push.LockError("busy")
        try:
            yield
        finally:
            mutex.release()

    monkeypatch.setattr(redis, "lock", watch_lock)
    monkeypatch.setattr(scout_push, "role_for_preview_email", lambda _: "guest")
    monkeypatch.setattr(scout_push, "_phase", lambda *args: "ready")
    watch = scout_push.Watch(
        str(uuid4()), str(uuid4()), "account-a", SUBJECT, "scoped-session", "task", 5,
        now + 100, "ab" * 32,
    )
    redis.set(SessionStore.delivery_key(watch.session_id), SUBJECT)
    scout_push._save(redis, watch, now)
    sender = Mock()
    def send(*args):
        entered.set()
        assert release.wait(timeout=5)
        return "accepted"
    sender.send.side_effect = send

    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(scout_push._poll_watch, redis, sender, Mock(), None, watch.watch_id, now)
        assert entered.wait(timeout=5)
        second = workers.submit(scout_push._poll_watch, redis, sender, Mock(), None, watch.watch_id, now)
        second.result(timeout=5)
        release.set()
        first.result(timeout=5)
    sender.send.assert_called_once()
    assert redis.zscore(scout_push._DUE, watch.watch_id) is None
