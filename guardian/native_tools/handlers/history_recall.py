"""Private trusted-worker binding. No public route or queue-supplied authority.

The caller supplies infrastructure, never account authority. Every use resolves
original custody and current policy. Completed reads live only in CommandRun;
bus responses/events are content-free and delivery is separately authorized.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import text

from guardian.command_bus.redaction_policy import compute_args_hash
from guardian.core import account_history_recall as reader
from guardian.core.chat_account_custody import (
    ChatAccountCustodyUnavailable,
    resolve_accepted_chat_account,
    resolve_accepted_chat_intent,
    resolve_accepted_chat_work_identity,
)
from guardian.core.chat_postgres_deadline import (
    AcceptedDeadlineConnection,
    AcceptedDeadlineQueuePool,
    postgres_assistant_retry_cutoff,
    require_accepted_work_budget,
)
from guardian.db.models import (
    ChatCompletionAttempt,
    ChatMessage,
    ChatThread,
    CommandRun,
    User,
)
from guardian.tasks.chat_deadline import accepted_chat_deadline_for_task
from guardian.tools.chat_exposure import HISTORY_SEARCH_COMMAND_ID


def refuse():
    raise ChatAccountCustodyUnavailable("private_recall_unavailable")


def bounded_search(grant: reader.HistoryRecallGrant, raw: Mapping) -> dict:
    """Canonical effective arguments for both the frozen decision and the read.

    Parse the reader's UTC calendar-day semantics *before* intersection. In
    particular a date-only upper bound includes that entire day. Do not allow
    null, blank, unzoned or malformed values to become absent restrictions.
    """
    if not isinstance(raw, Mapping) or set(raw) - {"q", "start", "end", "limit"}:
        refuse()
    query = raw.get("q")
    if not isinstance(query, str) or len(query) > reader.MAX_QUERY_CHARACTERS:
        refuse()
    query = reader.bound_history_recall_query(
        grant, reader.normalize_recall_query(query)
    )
    limit = reader.normalize_recall_limit(raw.get("limit", reader.MAX_RETURNED_MATCHES))

    def instant(key):
        if key not in raw:
            return None
        value = raw[key]
        if not isinstance(value, str) or len(value) > reader.MAX_DATE_BOUND_CHARACTERS:
            refuse()
        parsed = reader.parse_recall_bound(value, is_end=key == "end")
        if parsed is None:
            refuse()
        return parsed.isoformat()

    start, end = reader.bound_history_recall_window(
        grant, window_start=instant("start"), window_end=instant("end")
    )
    if (
        start
        and end
        and reader.parse_recall_bound(start, is_end=False)
        > reader.parse_recall_bound(end, is_end=True)
    ):
        refuse()
    effective = {"q": query}
    if start:
        effective["start"] = start
    if end:
        effective["end"] = end
    # Preserve the existing q-only private checkpoint for the default limit.
    if limit != reader.MAX_RETURNED_MATCHES:
        effective["limit"] = limit
    return effective


class _AdmissionAuthority:
    """Borrow one canonical transaction for the existing authority resolvers.

    Contains no independent authority or cache. No resolver may commit/close
    the borrowed session, and no Redis/provider operation occurs in this scope.
    """

    def __init__(self, session):
        self.session = session

    @contextmanager
    def _sa_session(self):
        yield self.session

    get_session = _sa_session

    def get_chat_thread(self, thread_id):
        row = self.session.query(ChatThread).filter_by(id=thread_id).one_or_none()
        if row is None:
            return None
        return {
            "id": row.id,
            "user_id": row.user_id,
            "project_id": row.project_id,
            "origin_system": row.origin_system,
        }


@dataclass(frozen=True)
class PrivateHistoryRead:
    db: Any
    task: Any
    sessions: Callable

    @contextmanager
    def _authority(self):
        if require_accepted_work_budget() is None:
            refuse()
        if isinstance(self.db, _AdmissionAuthority):
            # _admit already owns this transaction and the exact source locks.
            yield self
            return
        try:
            with (
                postgres_assistant_retry_cutoff(time.monotonic() + 5.0),
                self.db._sa_session() as session,
            ):
                if session.get_bind().dialect.name != "postgresql":
                    refuse()
                session.execute(text("SET LOCAL lock_timeout = '500ms'"))
                session.execute(text("SET LOCAL statement_timeout = '2s'"))
                yield replace(self, db=_AdmissionAuthority(session))
        except ChatAccountCustodyUnavailable:
            raise
        except Exception:  # noqa: BLE001 - deny unavailable authority
            raise ChatAccountCustodyUnavailable("private_recall_unavailable") from None

    def advertisement_grant(self):
        """Verify accepted work and the dedicated reader before exposing Search."""
        with self._authority() as locked:
            identity, grant = locked._live_grant()
            attempt = (
                locked.db.session.query(ChatCompletionAttempt)
                .filter_by(request_id=identity.request_id)
                .one()
            )
            if (
                attempt.recall_admitted_at is not None
                or attempt.tool_command_id not in (None, HISTORY_SEARCH_COMMAND_ID)
            ):
                refuse()
        with self._session() as session:
            self._readonly(session)
        require_accepted_work_budget()
        return grant

    def _live_grant(self):
        identity = resolve_accepted_chat_work_identity(self.db, self.task)
        # Keep the verified row stable through the existing grant interpreter.
        # Both reads share this transaction. No lock spans historical retrieval.
        self.db.session.query(ChatMessage.id).filter_by(
            id=identity.accepted_user_message_id
        ).with_for_update(read=True, nowait=True).one()
        resolve_accepted_chat_intent(self.db, self.task)
        deadline = accepted_chat_deadline_for_task(self.task)
        decision = reader.resolve_history_recall_authorization(
            self.db,
            authenticated_account_id=identity.account_id,
            request_id=identity.request_id,
            turn_id=identity.turn_id,
            thread_id=identity.thread_id,
            source_message_id=identity.accepted_user_message_id,
            expires_at=deadline.work_deadline_at.isoformat(),
            # Anchor relative phrases to this authenticated request. Expiry
            # and live permissions below still use the current clock and rows.
            now=deadline.accepted_at,
        )
        grant = decision.grant
        if not reader.history_recall_grant_is_live(
            grant,
            account_id=identity.account_id,
            request_id=identity.request_id,
            turn_id=identity.turn_id,
            source_message_id=identity.accepted_user_message_id,
            project_id=identity.current_project_id,
        ):
            refuse()
        return identity, grant

    def authorize(self, arguments, *, checkpoint=True):
        with self._authority() as locked:
            identity, grant = locked._live_grant()
            if arguments.path_params or arguments.query or arguments.headers:
                refuse()
            if not isinstance(arguments.body, dict):
                refuse()
            raw = dict(arguments.body)
            scope = raw.pop("scope", None)
            if (
                scope != {"project_id": identity.current_project_id}
                or type(scope["project_id"]) is not int
            ):
                refuse()
            effective = bounded_search(grant, raw)
            if checkpoint:
                resolve_accepted_chat_account(
                    locked.db,
                    locked.task,
                    command_id=HISTORY_SEARCH_COMMAND_ID,
                    args_hash=compute_args_hash(
                        arguments.model_dump(mode="json", exclude_none=False)
                    ),
                )
            return identity, grant, effective

    def _session(self):
        return self.sessions()

    @staticmethod
    def _readonly(session):
        engine = session.get_bind()
        if (
            require_accepted_work_budget() is None
            or engine.dialect.name != "postgresql"
            or not isinstance(engine.pool, AcceptedDeadlineQueuePool)
        ):
            refuse()
        connection = session.connection(execution_options={"postgresql_readonly": True})
        if not isinstance(
            connection.connection.driver_connection, AcceptedDeadlineConnection
        ):
            refuse()
        # Infrastructure must use a separate role with no write privileges,
        # rather than merely setting a serving owner's transaction read-only.
        ok = session.execute(text("""
            SELECT NOT rolsuper AND NOT rolcreaterole AND NOT rolcreatedb
                AND NOT rolbypassrls
                AND current_setting('transaction_read_only')='on'
                AND current_setting('transaction_isolation')='read committed'
                AND has_table_privilege(current_user, 'public.projects', 'SELECT')
                AND has_table_privilege(current_user, 'public.chat_threads', 'SELECT')
                AND has_table_privilege(current_user, 'public.chat_messages', 'SELECT')
                AND has_table_privilege(current_user, 'public.chat_completion_attempts', 'SELECT')
                AND NOT EXISTS (
                    SELECT 1 FROM information_schema.tables t
                    WHERE t.table_schema='public' AND (
                        has_table_privilege(current_user, quote_ident(t.table_schema)||'.'||quote_ident(t.table_name), 'INSERT,UPDATE,DELETE,TRUNCATE')
                    )
                )
            FROM pg_roles WHERE rolname=current_user
        """)).scalar_one()
        if not ok:
            refuse()

    @staticmethod
    def _versions(session, identity):
        """Bounded metadata revalidation, no historical content or search SQL.

        Whole-Project coverage snapshot and the unchanged initial admission
        caps. Source validity is checked separately at delivery. Include global
        assistant witnesses for scoped messages, as the reader does.
        """
        params = {
            "account": identity.account_id,
            "project": identity.current_project_id,
        }
        statements = (
            "SELECT id::text, xmin::text FROM projects WHERE id=:project AND user_id=:account",
            "SELECT id::text, xmin::text FROM chat_threads WHERE project_id=:project AND user_id=:account ORDER BY id LIMIT 2001",
            "SELECT m.id::text, m.xmin::text FROM chat_messages m JOIN chat_threads t ON t.id=m.thread_id WHERE t.project_id=:project AND t.user_id=:account ORDER BY m.id LIMIT 1001",
            "SELECT a.request_id, a.xmin::text FROM chat_completion_attempts a JOIN chat_messages m ON m.id=a.completed_message_id JOIN chat_threads t ON t.id=m.thread_id WHERE t.project_id=:project AND t.user_id=:account LIMIT 1001",
        )
        versions = [
            list(map(list, session.execute(text(sql), params).all()))
            for sql in statements
        ]
        if len(versions[0]) != 1 or any(
            len(v) > cap for v, cap in zip(versions[1:], (2000, 1000, 1000))
        ):
            refuse()
        versions[3].sort()  # Overflow was rejected before comparison.
        return versions

    @staticmethod
    def _source_versions(session, identity, packet):
        """Revalidate the exact returned objects and their complete dependencies.

        One PostgreSQL statement observes source headers, owning threads,
        Project and *all* bindings for selected assistants at one snapshot.
        No historical content or search is selected. Row versions bind every
        metadata column, including provenance fields not projected below.
        """
        from guardian.core.dependencies import RequestUserScope

        results = packet.get("results")
        if (
            packet.get("account_id") != identity.account_id
            or packet.get("project_id") != identity.current_project_id
            or packet.get("treatment") != "inert_evidence"
            or not isinstance(results, list)
            or len(results) > reader.MAX_RETURNED_MATCHES
        ):
            refuse()
        selected = {}
        for item in results:
            if (
                not isinstance(item, dict)
                or type(item.get("message_id")) is not int
                or not 0 < item["message_id"] < 2**63
                or item["message_id"] in selected
                or type(item.get("thread_id")) is not int
                or item.get("role") not in ("user", "assistant")
            ):
                refuse()
            selected[item["message_id"]] = item
        row = (
            session.execute(
                text("""
            WITH sources AS (
              SELECT m.id, m.thread_id, m.user_id, m.role, m.kind, m.extra_meta,
                m.native_origin_custody, m.hosted_room_participant_id,
                m.sender_display_name_snapshot, m.xmin::text AS version,
                t.xmin::text AS thread_version, t.origin_system, t.is_diary, t.diary_mode
              FROM chat_messages m JOIN chat_threads t ON t.id=m.thread_id
              WHERE m.id=ANY(CAST(:ids AS bigint[])) AND m.user_id=:account
                AND t.user_id=:account AND t.project_id=:project
            ), witnesses AS (
              SELECT a.request_id, a.backend_task_id, a.turn_id, a.thread_id,
                a.completed_message_id, a.accepted_at, a.accepted_account_id,
                a.terminal_event_type, a.xmin::text AS version
              FROM chat_completion_attempts a
              WHERE a.completed_message_id=ANY(CAST(:assistants AS bigint[]))
              LIMIT :witness_limit
            )
            SELECT
              (SELECT jsonb_build_array(p.id::text,p.xmin::text) FROM projects p
                WHERE p.id=:project AND p.user_id=:account) AS project,
              COALESCE((SELECT jsonb_agg(to_jsonb(s) ORDER BY s.id) FROM sources s),'[]'::jsonb) AS sources,
              COALESCE((SELECT jsonb_agg(to_jsonb(w) ORDER BY w.request_id) FROM witnesses w),'[]'::jsonb) AS witnesses
        """),
                {
                    "ids": list(selected),
                    "assistants": [
                        i for i, v in selected.items() if v["role"] == "assistant"
                    ],
                    "account": identity.account_id,
                    "project": identity.current_project_id,
                    "witness_limit": reader.MAX_VERIFICATION_WITNESSES + 1,
                },
            )
            .mappings()
            .one()
        )
        if (
            row["project"] is None
            or len(row["sources"]) != len(selected)
            or len(row["witnesses"]) > reader.MAX_VERIFICATION_WITNESSES
        ):
            refuse()
        by_message = {}
        for witness in row["witnesses"]:
            by_message.setdefault(witness["completed_message_id"], []).append(witness)
        threads = {}
        messages = []
        for source in row["sources"]:
            item = selected[source["id"]]
            if (
                item["thread_id"] != source["thread_id"]
                or item["role"] != source["role"]
                or source["kind"] in reader._EXCLUDED_MESSAGE_KINDS
                or source["hosted_room_participant_id"] is not None
                or source["sender_display_name_snapshot"] is not None
                or reader._thread_is_imported(source)
                or reader._thread_is_diary(source)
            ):
                refuse()
            reader.require_thread_read_access(
                source["thread_id"],
                RequestUserScope(
                    user_id=identity.account_id,
                    account_id=identity.account_id,
                ),
                thread=source,
            )
            bindings = by_message.get(source["id"], [])
            verified = False
            if bindings:
                witness = bindings[0]
                # Same eligibility predicate as the typed reader's exact-message
                # assistant witness. Never filter failed/foreign bindings away.
                verified = (
                    len(bindings) == 1
                    and witness["thread_id"] == source["thread_id"]
                    and witness["accepted_account_id"] in (None, source["user_id"])
                    and witness["accepted_at"] is not None
                    and witness["terminal_event_type"] is None
                    and all(
                        isinstance(witness[k], str)
                        and bool(witness[k])
                        and witness[k] == witness[k].strip()
                        for k in ("request_id", "backend_task_id", "turn_id")
                    )
                )
                if not verified:
                    refuse()
            if not reader.classify_message_origin(
                source["extra_meta"],
                native_origin_custody=source["native_origin_custody"],
                role=source["role"],
                trusted_native_witness=verified,
            ).is_native:
                refuse()
            threads[str(source["thread_id"])] = source["thread_version"]
            messages.append([str(source["id"]), source["version"]])
        return {
            "project": [row["project"]],
            "threads": sorted(map(list, threads.items())),
            "messages": messages,
            "witnesses": [
                [str(w["completed_message_id"]), w["request_id"], w["version"]]
                for w in row["witnesses"]
            ],
        }

    @staticmethod
    def _bind_sources(sources, versions):
        """Require complete source stamps from the original bounded read."""
        if not isinstance(versions, list) or len(versions) != 4:
            refuse()
        maps = []
        for rows, cap in zip(versions, (1, 2000, 1000, 1000)):
            if (
                not isinstance(rows, list)
                or len(rows) > cap
                or any(
                    not isinstance(r, list)
                    or len(r) != 2
                    or any(not isinstance(v, str) or not v for v in r)
                    for r in rows
                )
            ):
                refuse()
            mapping = dict(rows)
            if len(mapping) != len(rows):
                refuse()
            maps.append(mapping)
        if sources["project"] != versions[0]:
            refuse()
        for key, mapping in zip(("threads", "messages"), maps[1:3]):
            if any(mapping.get(i) != version for i, version in sources[key]):
                refuse()
        if any(
            maps[3].get(request) != version
            for _, request, version in sources["witnesses"]
        ):
            refuse()

    def execute(self, arguments):
        identity, _, search = self.authorize(arguments)
        from guardian.core.dependencies import RequestUserScope

        # A committed admission cannot be replayed by creating another run,
        # even if its original cache is no longer available.
        with self.db._sa_session() as authority:
            attempt = (
                authority.query(ChatCompletionAttempt)
                .filter_by(request_id=identity.request_id)
                .one()
            )
            if attempt.recall_admitted_at is not None:
                refuse()

        with self._session() as session:
            self._readonly(session)
            before = self._versions(session, identity)
            result = reader.search_account_history(
                session,
                principal=RequestUserScope(
                    user_id=identity.account_id, account_id=identity.account_id
                ),
                project_id=identity.current_project_id,
                query=search["q"],
                start_at=reader.parse_recall_bound(search.get("start"), is_end=False),
                end_at=reader.parse_recall_bound(search.get("end"), is_end=True),
                result_limit=search.get("limit", reader.MAX_RETURNED_MATCHES),
            )
            packet = result.to_payload()
            sources = self._source_versions(session, identity, packet)
            self._bind_sources(sources, before)
            if before != self._versions(session, identity):
                refuse()
        self.authorize(arguments)
        return {"recall": packet, "versions": before, "source_versions": sources}

    def deliver(self, *, store, run_id, arguments, consume):
        identity, _, search = self.authorize(arguments)
        binding = resolve_accepted_chat_account(
            self.db,
            self.task,
            command_id=HISTORY_SEARCH_COMMAND_ID,
            args_hash=compute_args_hash(
                arguments.model_dump(mode="json", exclude_none=False)
            ),
        )
        if not store.uses_accepted_chat_sessions(self.db):
            refuse()
        run = store._get_private_history_run(run_id)
        if not run or any(
            (
                run["status"] != "completed",
                (run.get("args_redacted") or {}).get("private_history_read")
                is not True,
                run["command_id"] != HISTORY_SEARCH_COMMAND_ID,
                run["auth_subject"] != binding.request_id,
                run["actor_kind"] != "system",
                run["actor_id"] != binding.request_id,
                run["delegated_by"] is not None,
                run["actor_session_id"] != binding.tool_turn_id,
                run["args_hash"] != binding.args_hash,
                run["idempotency_key"]
                != f"{binding.request_id}:{binding.tool_turn_id}:{HISTORY_SEARCH_COMMAND_ID}",
            )
        ):
            refuse()
        cached = run.get("result_json") or {}
        packet = cached.get("recall")
        if (
            not isinstance(packet, dict)
            or packet.get("query") != search["q"]
            or packet.get("window") != {k: search.get(k) for k in ("start", "end")}
            or not isinstance(packet.get("results"), list)
            or len(packet["results"]) > search.get("limit", reader.MAX_RETURNED_MATCHES)
        ):
            refuse()
        # The answer consumes the rendered blocks, while source freshness
        # validates the typed excerpts. Require one exact projection so that
        # an unrelated or reordered cached block cannot cross admission.
        blocks = []
        for item in packet["results"]:
            fields = dict(item)
            fields["thread_title"] = fields.pop("conversation")
            excerpt = reader.HistoryRecallExcerpt(**fields)
            if item != excerpt.to_payload():
                refuse()
            blocks.append(excerpt.to_evidence_block())
        if packet.get("evidence_blocks") != blocks or packet["coverage"][
            "returned_records"
        ] != len(blocks):
            refuse()
        with self._session() as session:
            self._readonly(session)
            coverage_versions = self._versions(session, identity)
            sources = self._source_versions(session, identity, packet)
            if cached.get("source_versions") != sources:
                refuse()
            self._bind_sources(sources, cached.get("versions"))
        # Validation above uses the dedicated reader. Admission must still
        # check the exact versions under the locks shared with canonical writers.
        if not self._admit(identity, binding, arguments, run, sources):
            return {"outcome": "already_admitted"}

        # No lock spans the callback. A failure or crash after commit can leave
        # an unsent claim. Reentry cannot safely infer transport receipt.
        with self._session() as session:
            self._readonly(session)
            latest = self._versions(session, identity)
            if (
                latest != cached["versions"]
                and self._source_versions(session, identity, packet) != sources
            ):
                refuse()
        stale = cached["versions"] != coverage_versions or cached["versions"] != latest
        payload = self._delivery_payload(packet, stale=stale)
        self.authorize(arguments)
        require_accepted_work_budget()
        consume(payload)
        return {"outcome": "admitted"}

    @staticmethod
    def _delivery_payload(packet, *, stale):
        payload = deepcopy(packet)
        coverage = payload["coverage"]
        coverage.update(as_of_read=True, current_completeness_verified=False)
        if stale:
            coverage.update(
                stale=True,
                could_not_confirm=not bool(payload["results"]),
                consistency_verified=False,
                window_exhausted=False,
                continuation_available=False,
            )
        # The temporal labels also occupy bytes on an unchanged read.
        for _ in range(4):
            size = len(
                json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            )
            if size + reader.ROUTE_ENVELOPE_BYTES > reader.MAX_RESPONSE_BYTES:
                refuse()
            if coverage["response_bytes"] == size:
                return payload
            coverage["response_bytes"] = size
        refuse()

    @staticmethod
    def _lock_dependencies(session, identity, sources, packet):
        """Fence exact versions without fetching historical bodies as a writer.

        SHARE blocks policy and source changes but permits other readers and
        unrelated appends. The message parent requires UPDATE to conflict with
        the FK KEY SHARE check for any *new* assistant completion binding.
        Existing witnesses are locked in a subsequent READ COMMITTED statement,
        across all threads. NOWAIT prevents waiting on an inverse writer order.
        """
        session.query(User.id).filter_by(id=identity.account_id).with_for_update(
            read=True, nowait=True
        ).one()
        project = session.execute(
            text(
                "SELECT id::text, xmin::text FROM projects "
                "WHERE id=:project AND user_id=:owner FOR SHARE NOWAIT"
            ),
            {"project": identity.current_project_id, "owner": identity.account_id},
        ).one()
        if [list(project)] != sources["project"]:
            refuse()

        results = packet["results"]
        thread_ids = sorted({identity.thread_id, *(r["thread_id"] for r in results)})
        message_ids = sorted(
            {identity.accepted_user_message_id, *(r["message_id"] for r in results)}
        )
        threads = dict(
            session.execute(
                text(
                    "SELECT id::text, xmin::text FROM chat_threads "
                    "WHERE id=ANY(CAST(:ids AS bigint[])) ORDER BY id FOR SHARE NOWAIT"
                ),
                {"ids": thread_ids},
            ).all()
        )
        messages = dict(
            session.execute(
                text(
                    "SELECT id::text, xmin::text FROM chat_messages "
                    "WHERE id=ANY(CAST(:ids AS bigint[])) ORDER BY id FOR UPDATE NOWAIT"
                ),
                {"ids": message_ids},
            ).all()
        )
        if (
            len(threads) != len(thread_ids)
            or len(messages) != len(message_ids)
            or any(threads.get(i) != stamp for i, stamp in sources["threads"])
            or any(messages.get(i) != stamp for i, stamp in sources["messages"])
        ):
            refuse()

        assistants = [r["message_id"] for r in results if r["role"] == "assistant"]
        if assistants:
            rows = session.execute(
                text(
                    "SELECT completed_message_id::text, request_id, xmin::text "
                    "FROM chat_completion_attempts "
                    "WHERE completed_message_id=ANY(CAST(:ids AS bigint[])) "
                    "LIMIT :cap FOR SHARE NOWAIT"
                ),
                {"ids": assistants, "cap": reader.MAX_VERIFICATION_WITNESSES + 1},
            ).all()
            if len(rows) > reader.MAX_VERIFICATION_WITNESSES or sorted(
                map(list, rows)
            ) != sorted(sources["witnesses"]):
                refuse()

    def _admit(self, identity, binding, arguments, run, sources):
        """Commit one local evidence claim on the original accepted attempt."""
        try:
            if require_accepted_work_budget() is None:
                refuse()
            # The existing physical cutoff clips pool, wire and commit waits
            # together. It never refreshes the task or borrows terminal time.
            with (
                postgres_assistant_retry_cutoff(time.monotonic() + 5.0),
                self.db._sa_session() as authority,
            ):
                if authority.get_bind().dialect.name != "postgresql":
                    refuse()
                authority.connection(
                    execution_options={"isolation_level": "READ COMMITTED"}
                )
                authority.execute(text("SET LOCAL lock_timeout = '500ms'"))
                authority.execute(text("SET LOCAL statement_timeout = '2s'"))
                self._lock_dependencies(
                    authority, identity, sources, run["result_json"]["recall"]
                )
                attempt = (
                    authority.query(ChatCompletionAttempt)
                    .filter_by(request_id=identity.request_id)
                    .with_for_update(nowait=True)
                    .one()
                )
                # The same immutable checkpoint, command and packet must still
                # exist. No memory-backed run or stale copy can stand in for it.
                command = (
                    authority.query(CommandRun)
                    .filter_by(run_id=run["run_id"])
                    .with_for_update(read=True, nowait=True)
                    .one()
                )
                if any(
                    getattr(command, key) != run[key]
                    for key in (
                        "status",
                        "command_id",
                        "actor_kind",
                        "actor_id",
                        "delegated_by",
                        "actor_session_id",
                        "auth_subject",
                        "args_hash",
                        "idempotency_key",
                        "args_redacted",
                        "result_json",
                    )
                ):
                    refuse()
                locked = replace(self, db=_AdmissionAuthority(authority))
                current, _, _ = locked.authorize(arguments)
                if current != identity or attempt.tool_turn_id != binding.tool_turn_id:
                    refuse()
                if attempt.recall_admitted_at is not None:
                    return False
                require_accepted_work_budget()
                # The successful conditional update orders the decision. It
                # authorizes a callback only after the enclosing commit returns.
                claimed = authority.execute(
                    text("""
                        WITH decision AS (SELECT clock_timestamp() AS at)
                        UPDATE chat_completion_attempts
                        SET recall_admitted_at = decision.at
                        FROM decision
                        WHERE request_id=:request AND backend_task_id=:task
                          AND cancel_requested_at IS NULL AND recall_admitted_at IS NULL
                          AND completed_message_id IS NULL AND terminal_event_type IS NULL
                          AND decision.at < (deadline_snapshot->>'work_deadline_at')::timestamptz
                        RETURNING recall_admitted_at
                    """),
                    {"request": identity.request_id, "task": identity.backend_task_id},
                ).scalar_one_or_none()
                if claimed is None:
                    refuse()
            return True
        except ChatAccountCustodyUnavailable:
            raise
        except Exception:  # noqa: BLE001 - every unknown commit outcome must withhold
            # Includes contention and indeterminate commit. Never retry a
            # callback here or return a successful empty packet.
            raise ChatAccountCustodyUnavailable("private_recall_unavailable") from None
