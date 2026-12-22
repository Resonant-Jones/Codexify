"""Guardian acquisition with real local account/Project/credential checks and scripted HTTP."""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import asdict
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import FastAPI, HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from guardian.connections import knowledge_oauth, oauth_providers, oauth_store
from guardian.connections.notion import acquisition, credentials, service
from guardian.connections.notion.router import operations_router
from guardian.core.supported_profile import load_supported_profile
from guardian.db import models
from guardian.services import structured_content_ingestion as ingestion

ROOT, CHILD, DB, SCHEMA, ROW, OTHER, BLOCK, TABLE, TABLE_ROW = [
    str(UUID(int=i)) for i in range(1, 10)
]
STAMP = "2026-11-30T12:00:00Z"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("GUARDIAN_API_KEY", "test-key")
    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "a")
    monkeypatch.setenv("CODEXIFY_ENABLE_KNOWLEDGE_OAUTH", "0")
    monkeypatch.setattr(ingestion, "_now", lambda: STAMP)
    engine = create_engine("sqlite://")
    for model in (
        models.User,
        models.Project,
        models.NotionConnectionCredential,
        models.GitHubKnowledgeCredential,
        models.KnowledgeOAuthFlow,
        models.KnowledgeOAuthCredential,
    ):
        model.__table__.create(engine)
    factory = sessionmaker(engine)

    @contextmanager
    def session():
        with factory() as s:
            yield s

    db = SimpleNamespace(get_session=session)
    with session() as s:
        for i, owner in enumerate(("a", "b"), 1):
            s.add(models.User(id=owner, username=owner, password_hash="unused"))
            s.add(models.Project(id=i, user_id=owner, name=f"Work {i}"))
        s.commit()
    credentials.configure_token(db, "a", "a-key")
    credentials.configure_token(db, "b", "b-key")
    app = FastAPI()
    app.include_router(operations_router)
    request = Request(
        {"type": "http", "app": app, "headers": [(b"x-api-key", b"test-key")]}
    )
    return request, db


def page(key, **extra):
    return {
        "object": "page",
        "id": key,
        "properties": {},
        "last_edited_time": STAMP,
        **extra,
    }


def block(key, kind, payload, **extra):
    return {
        "object": "block",
        "id": key,
        "type": kind,
        kind: payload,
        "has_children": False,
        **extra,
    }


def batch(items, cursor=None):
    return {
        "object": "list",
        "results": items,
        "has_more": cursor is not None,
        "next_cursor": cursor,
    }


def prop_item(key):
    return {
        "object": "property_item",
        "id": "r%3A",
        "type": "relation",
        "relation": {"id": key},
    }


def scripts(split=False):
    row = page(
        ROW,
        parent={"type": "data_source_id", "data_source_id": SCHEMA},
        properties={
            "Links": {
                "id": "r%3A",
                "type": "relation",
                "relation": [{"id": CHILD}],
                "has_more": True,
            }
        },
    )
    first = block(CHILD, "child_page", {"title": "Notes"})
    second = block(DB, "child_database", {"title": "Work"})
    items = [prop_item(CHILD), prop_item(OTHER)]
    replies = {
        ("GET", f"/pages/{ROOT}", None): page(ROOT, revision="rev-3"),
        ("GET", f"/blocks/{ROOT}/children", None): (
            batch([first], "c") if split else batch([first, second])
        ),
        ("GET", f"/pages/{CHILD}", None): page(CHILD),
        ("GET", f"/blocks/{CHILD}/children", None): batch(
            [block(TABLE, "table", {"table_width": 1}, has_children=True)]
        ),
        ("GET", f"/blocks/{TABLE}/children", None): batch(
            [block(TABLE_ROW, "table_row", {"cells": [[]]})]
        ),
        ("GET", f"/databases/{DB}", None): {
            "object": "database",
            "id": DB,
            "data_sources": [{"id": SCHEMA}],
        },
        ("GET", f"/data_sources/{SCHEMA}", None): {
            "object": "data_source",
            "id": SCHEMA,
            "properties": {"Links": {"id": "r%3A", "type": "relation", "relation": {}}},
        },
        ("POST", f"/data_sources/{SCHEMA}/query", None): (
            batch([], "q") if split else batch([row])
        ),
        ("GET", f"/blocks/{ROW}/children", None): batch(
            [block(BLOCK, "paragraph", {"rich_text": [{"plain_text": "  read me\n"}]})]
        ),
        ("GET", f"/pages/{ROW}/properties/r%3A", None): (
            batch(items[:1], "p") if split else batch(items)
        ),
    }
    if split:
        replies["GET", f"/blocks/{ROOT}/children", "c"] = batch([second])
        replies["POST", f"/data_sources/{SCHEMA}/query", "q"] = batch([row])
        replies["GET", f"/pages/{ROW}/properties/r%3A", "p"] = batch(items[1:])
    return replies


def script_http(monkeypatch, replies, after=None):
    calls = []

    def send(method, url, **kwargs):
        assert url.startswith(service.NOTION_API_BASE + "/")
        assert kwargs["allow_redirects"] is False and kwargs["stream"]
        assert kwargs["headers"]["Notion-Version"] == service.NOTION_API_VERSION
        params = kwargs["json" if method == "POST" else "params"]
        key = (
            method,
            url.removeprefix(service.NOTION_API_BASE),
            params.get("start_cursor"),
        )
        calls.append((key, kwargs["headers"]["Authorization"]))
        payload = replies[key]

        class Response:
            status_code = payload if isinstance(payload, int) else 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                if after:
                    after(len(calls))

            def iter_content(self, size):
                yield json.dumps(payload).encode()

        return Response()

    monkeypatch.setattr(service.requests, "request", send)
    return calls


def run(env, roots=None, project=1, **kwargs):
    selection = ingestion.NotionSelection(
        project, "selected-source", roots or (acquisition.Root("page", ROOT),)
    )
    return ingestion.acquire_notion_content(*env, selection, **kwargs)


def test_composed_capture_and_exact_authorized_requests_are_pagination_invariant(
    env, monkeypatch
):
    results = []
    for split in (False, True):
        replies = scripts(split)
        calls = script_http(monkeypatch, replies)
        result = run(
            env,
            (
                acquisition.Root("page", ROOT),
                acquisition.Root("database", DB),
                acquisition.Root("page", ROW),
            ),
        )
        assert [call[0] for call in calls] == list(
            dict.fromkeys(call[0] for call in calls)
        )
        assert {call[0] for call in calls} == set(replies)
        assert {call[1] for call in calls} == {"Bearer a-key"}
        assert result.source_workspace_id is None
        assert result.coverage.api_version == service.NOTION_API_VERSION
        assert result.coverage.requests == len(replies)
        assert asdict(result.coverage)["traversal_complete"] is True
        assert not result.coverage.point_in_time_verified
        assert (
            acquisition.RevisionObservation(ROOT, "page", STAMP, "rev-3")
            in result.coverage.revisions
        )
        assert result.normalized.documents[DB].schemas[0].records[0].source_id == ROW
        assert result.normalized.documents[ROW].body[0].runs[0].text == "  read me\n"
        assert [
            ref.source_id
            for ref in result.normalized.documents[ROW].values["r%3A"].value
        ] == [CHILD, OTHER]
        assert result.normalized.documents[CHILD].body[0].children[0].cells == [[]]
        assert OTHER not in result.normalized.documents
        results.append(result.normalized)
    assert results[0] == results[1]


@pytest.mark.parametrize(
    "case", ["foreign", "disconnected", "unauthenticated", "quarantined", "unmounted"]
)
def test_admission_refusal_precedes_first_request(env, monkeypatch, case):
    request, db = env
    calls = script_http(monkeypatch, {})
    if case == "disconnected":
        credentials.disconnect(db, "a")  # b is still configured.
    elif case == "quarantined":
        request.app.state.supported_profile_manifest = load_supported_profile(
            "v1-whooshd-deepseek-web"
        )
    elif case == "unmounted":
        request.scope["app"] = FastAPI()
    elif case == "unauthenticated":
        request.scope["headers"] = []
    with pytest.raises((PermissionError, HTTPException)):
        run(env, project=2 if case == "foreign" else 1)
    assert calls == []


@pytest.mark.parametrize("change", ["disconnect", "replace", "project"])
def test_last_inflight_response_is_discarded_on_authority_loss(
    env, monkeypatch, change
):
    _, db = env
    replies = {
        ("GET", f"/pages/{ROOT}", None): page(ROOT),
        ("GET", f"/blocks/{ROOT}/children", None): batch([]),
    }

    def after(n):
        if n != 2:
            return
        if change == "disconnect":
            credentials.disconnect(db, "a")
        elif change == "replace":
            credentials.configure_token(db, "a", "a-key")
        else:
            with db.get_session() as s:
                s.query(models.Project).filter_by(id=1).update({"user_id": "b"})
                s.commit()

    calls = script_http(monkeypatch, replies, after)
    with pytest.raises(PermissionError):
        run(env)
    assert len(calls) == 2


@pytest.mark.parametrize(
    "case",
    [
        "denied",
        "throttled",
        "missing_cursor",
        "repeated_cursor",
        "malformed",
        "wrong_id",
        "capped",
        "budget",
        "bytes",
        "depth",
    ],
)
def test_partial_coverage_is_machine_readable(env, monkeypatch, case):
    replies = scripts()
    location = ("GET", f"/blocks/{ROOT}/children", None)
    options = {}
    if case == "denied":
        replies[location] = 403
    elif case == "throttled":
        replies[location] = 429
    elif case == "missing_cursor":
        replies[location] = {**batch([]), "has_more": True}
    elif case == "repeated_cursor":
        replies[location] = replies[("GET", location[1], "s")] = batch([], "s")
    elif case == "wrong_id":
        replies[("GET", f"/pages/{ROOT}", None)] = page(OTHER)
    elif case == "malformed":
        replies[location] = {"object": "list", "results": False}
    elif case == "capped":
        replies[("POST", f"/data_sources/{SCHEMA}/query", None)]["request_status"] = {
            "type": "incomplete",
            "incomplete_reason": "query_result_limit_reached",
        }
    else:
        options = {
            "limits": acquisition.Limits(
                **{
                    "budget": {"requests": 1},
                    "depth": {"depth": 0},
                    "bytes": {"bytes": 1},
                }[case]
            )
        }
    script_http(monkeypatch, replies)
    result = run(env, **options)
    report = result.coverage
    assert not asdict(report)["traversal_complete"]
    assert not report.point_in_time_verified
    assert result.normalized is not None
    if case in ("denied", "throttled"):
        assert any(r.http_status == replies[location] for r in report.reads)
    elif case in ("missing_cursor", "repeated_cursor"):
        assert any(r.cursor_failure for r in report.reads)
    elif case == "wrong_id":
        assert any(r.conflicting_identity for r in report.reads)
    elif case == "malformed":
        assert any(r.malformed for r in report.reads)
    elif case == "capped":
        assert any(
            r.provider_incomplete and r.source.object_id == SCHEMA for r in report.reads
        )
    elif case == "budget":
        assert report.request_limit_reached
    elif case == "bytes":
        assert report.byte_limit_reached
    else:
        assert any(r.depth_exhausted for r in report.reads)


def oauth_connect(db, token):
    start = oauth_store.begin_flow(
        db, "a", "notion", "https://example.test/callback", browser_binding="b"
    )
    flow = oauth_store.consume_flow(db, "notion", start.state, browser_binding="b")
    assert oauth_store.complete_flow(
        db, flow, token, "refresh", 1000, {"workspace_id": ROOT, "bot_id": CHILD}
    )


@pytest.mark.parametrize("reconnect", [False, True])
def test_real_oauth_generation_rotation_vs_new_grant_to_same_source(
    env, monkeypatch, reconnect
):
    _, db = env
    monkeypatch.setenv("CODEXIFY_ENABLE_KNOWLEDGE_OAUTH", "1")
    oauth_connect(db, "first")
    generation = oauth_store.status(db, "a", "notion")["generation"]
    monkeypatch.setattr(knowledge_oauth, "config", lambda provider: object())
    monkeypatch.setattr(
        oauth_providers,
        "refresh_tokens",
        lambda *a, **kw: oauth_providers.OAuthTokens(
            "second", "next-refresh", 3600, None, {}
        ),
    )

    def after(n):
        if n == 1:
            if reconnect:
                oauth_store.disconnect(db, "a", "notion")
                oauth_connect(db, "replacement")
            else:
                with db.get_session() as s:
                    s.query(models.KnowledgeOAuthCredential).filter_by(
                        user_id="a"
                    ).update({"expires_at": 1})
                    s.commit()

    replies = {
        ("GET", f"/pages/{ROOT}", None): page(ROOT),
        ("GET", f"/blocks/{ROOT}/children", None): batch([]),
    }
    calls = script_http(monkeypatch, replies, after)
    if reconnect:
        with pytest.raises(PermissionError):
            run(env)
        assert len(calls) == 1
    else:
        result = run(env)
        assert result.coverage.traversal_complete
        assert result.source_workspace_id == ROOT
        assert [c[1] for c in calls] == ["Bearer first", "Bearer second"]
    assert oauth_store.status(db, "a", "notion")["generation"] != generation


def test_outstanding_refresh_holds_acquisition_without_replacing_grant(
    env, monkeypatch
):
    _, db = env
    monkeypatch.setenv("CODEXIFY_ENABLE_KNOWLEDGE_OAUTH", "1")
    oauth_connect(db, "first")
    claim = oauth_store.claim_refresh(db, "a", "notion")
    assert claim is not None
    calls = script_http(monkeypatch, scripts())
    with pytest.raises(credentials.AcquisitionRefreshPending):
        run(env)
    assert not calls
    assert oauth_store.complete_refresh(
        db, claim, "second", "next", 3600, claim.credential.metadata
    )
    assert run(env).coverage.capture_complete


def test_mixed_revisions_are_observations_and_prevent_clean_capture(env, monkeypatch):
    replies = scripts()
    old = replies["POST", f"/data_sources/{SCHEMA}/query", None]["results"][0]
    replies["GET", f"/pages/{ROW}", None] = {
        **old,
        "last_edited_time": "2026-11-29T12:00:00Z",
    }
    script_http(monkeypatch, replies)
    result = run(env, (acquisition.Root("page", ROW), acquisition.Root("database", DB)))
    assert result.coverage.source_change_observed
    assert not result.coverage.point_in_time_verified
    assert not result.coverage.capture_complete
    assert [
        v.last_edited_time for v in result.coverage.revisions if v.object_id == ROW
    ] == ["2026-11-29T12:00:00Z", STAMP]


@pytest.mark.parametrize("result_type", ["number", "array", "unsupported"])
def test_rollup_retains_observed_items_and_terminal_result(
    env, monkeypatch, result_type
):
    replies = scripts()
    row = replies["POST", f"/data_sources/{SCHEMA}/query", None]["results"][0]
    row["properties"]["Total"] = {
        "id": "x",
        "type": "rollup",
        "rollup": {"type": "incomplete", "incomplete": {}},
    }
    item = {"object": "property_item", "id": "count", "type": "number", "number": 3}
    terminal = {
        "type": result_type,
        result_type: {"number": 3, "array": [], "unsupported": {}}[result_type],
    }
    replies["GET", f"/pages/{ROW}/properties/x", None] = {
        **batch([item]),
        "property_item": {"id": "x", "type": "rollup", "rollup": terminal},
    }
    script_http(monkeypatch, replies)
    result = run(env)
    assert result.coverage.capture_complete == (result_type != "unsupported")
    preserved = [field.value for field in result.normalized.evidence.preserved]
    assert [item] in preserved
    if result_type == "number":
        assert result.normalized.documents[ROW].values["x"].value.value == 3
    elif result_type == "array":
        assert {
            "type": "array",
            "array": [{"type": "number", "number": 3}],
        } in preserved
    else:
        assert terminal in preserved


@pytest.mark.parametrize("denied", [False, True])
def test_schema_declared_missing_value_is_retrieved_or_reported(
    env, monkeypatch, denied
):
    replies = scripts()
    schema = replies["GET", f"/data_sources/{SCHEMA}", None]
    schema["properties"]["Budget"] = {"type": "number", "number": {}, "id": "budget"}
    replies["GET", f"/pages/{ROW}/properties/budget", None] = (
        403
        if denied
        else {"object": "property_item", "id": "budget", "type": "number", "number": 0}
    )
    script_http(monkeypatch, replies)
    result = run(env)
    values = result.normalized.documents[ROW].values
    assert result.coverage.capture_complete == (not denied)
    if denied:
        assert "budget" not in values
    else:
        assert values["budget"].value == 0


def test_deadline_stops_further_requests(env, monkeypatch):
    clock = SimpleNamespace(now=0)
    monotonic = SimpleNamespace(monotonic=lambda: clock.now)
    monkeypatch.setattr(acquisition, "time", monotonic)
    monkeypatch.setattr(service, "time", monotonic)
    calls = script_http(
        monkeypatch, scripts(), after=lambda n: setattr(clock, "now", 2)
    )
    result = run(env, limits=acquisition.Limits(seconds=1))
    assert len(calls) == 1
    assert result.coverage.deadline_reached and not result.coverage.capture_complete


def test_attachment_and_link_metadata_never_select_remote_targets(env, monkeypatch):
    secret = "https://uploads.example.test/path?X-Amz-Signature=secret"
    replies = {
        ("GET", f"/pages/{ROOT}", None): page(ROOT),
        ("GET", f"/blocks/{ROOT}/children", None): batch(
            [
                block(
                    BLOCK,
                    "file",
                    {"name": "notes.pdf", "type": "file", "file": {"url": secret}},
                ),
                block(CHILD, "link_to_page", {"type": "page_id", "page_id": OTHER}),
            ]
        ),
    }
    calls = script_http(monkeypatch, replies)
    result = run(env)
    assert len(calls) == 2 and result.coverage.capture_complete
    body = result.normalized.documents[ROOT].body
    assert body[0].asset.filename == "notes.pdf" and body[1].target.source_id == OTHER
    assert secret not in repr(result) and "Bearer a-key" not in repr(result)


def test_unrepresentable_wiki_member_stays_in_evidence(env, monkeypatch):
    replies = scripts()
    extra = {"object": "data_source", "id": OTHER, "description": "wiki entry"}
    replies["POST", f"/data_sources/{SCHEMA}/query", None]["results"].append(extra)
    script_http(monkeypatch, replies)
    result = run(env)
    assert not result.coverage.capture_complete
    assert any(read.unsupported_member for read in result.coverage.reads)
    assert extra in [field.value for field in result.normalized.evidence.preserved]
    assert OTHER not in result.normalized.documents


def test_normalization_failure_is_separate_from_finished_traversal(env, monkeypatch):
    replies = scripts()
    row = replies["POST", f"/data_sources/{SCHEMA}/query", None]["results"][0]
    row["properties"]["Bad value"] = {"id": "n", "type": "number", "number": "3"}
    script_http(monkeypatch, replies)
    result = run(env)
    assert result.coverage.traversal_complete and result.coverage.normalization_failed
    assert not result.coverage.capture_complete and result.normalized is None


def test_revoked_provider_token_discards_inflight_capture(env, monkeypatch):
    replies = scripts()
    replies["GET", f"/blocks/{ROW}/children", None] = 401
    script_http(monkeypatch, replies)
    with pytest.raises(PermissionError):
        run(env)


def test_explicit_root_with_different_parent_is_not_adopted(env, monkeypatch):
    replies = scripts()
    replies["GET", f"/pages/{CHILD}", None] = page(
        CHILD, parent={"type": "page_id", "page_id": OTHER}
    )
    script_http(monkeypatch, replies)
    result = run(env, (acquisition.Root("page", CHILD), acquisition.Root("page", ROOT)))
    assert not result.coverage.capture_complete
    assert any(r.conflicting_identity for r in result.coverage.reads)


def test_rotated_token_can_retry_a_stale_401_within_the_request_budget(
    env, monkeypatch
):
    _, db = env
    monkeypatch.setenv("CODEXIFY_ENABLE_KNOWLEDGE_OAUTH", "1")
    oauth_connect(db, "first")
    root = ("GET", f"/pages/{ROOT}", None)
    replies = {root: 401, ("GET", f"/blocks/{ROOT}/children", None): batch([])}

    def rotate(n):
        if n == 1:
            claim = oauth_store.claim_refresh(db, "a", "notion")
            assert oauth_store.complete_refresh(
                db, claim, "second", "next", 3600, claim.credential.metadata
            )
            replies[root] = page(ROOT)

    calls = script_http(monkeypatch, replies, rotate)
    result = run(env)
    assert result.coverage.capture_complete and result.coverage.requests == 3
    assert [auth for _, auth in calls] == [
        "Bearer first",
        "Bearer second",
        "Bearer second",
    ]
