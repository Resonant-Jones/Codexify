"""PgDB module

PostgreSQL implementation of the ``ChatDB`` abstract base class, providing
database operations for chat threads, messages, memory entries, projects,
and agent profiles. This module mirrors the SQLite implementation in
``guardian/core/db.py`` but uses ``psycopg`` to communicate with a
PostgreSQL database.
"""

# guardian/core/pgdb.py
from __future__ import annotations

import decimal
import json
import logging
import os
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Callable, Dict, Generator, List, Optional, Tuple

import psycopg
from psycopg import errors as pg_errors
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Json
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from guardian.core.chat_persona_attribution import corroborate_queue_selection
from guardian.core.db import (
    MERGE_MESSAGE_METADATA_SQL,
    NATIVE_ASSISTANT_ORIGIN_CUSTODY,
    NATIVE_ORIGIN_CUSTODY_FIELD,
    AssistantAcceptancePending,
    _NativeMessageCreation,
    _ordinary_native_user_creation,
    apply_native_origin_assertion,
    build_native_origin_assertion,
    contains_reserved_origin,
    find_conflicting_source_lineage,
    resolve_authored_chat_turn,
    strip_reserved_origin,
)
from guardian.core.hosted_room_completion_context import (
    validate_hosted_room_completion_context,
)
from guardian.core.import_materialization_binding import (
    ImportMaterializationError,
    _ImportMaterialization,
)
from guardian.core.imported_message_provenance import (
    IMPORTED_CUSTODY_FIELD,
    IMPORTED_ORIGIN_KEY,
    OPENAI_SAVED_SOURCE_CUSTODY,
    ImportedOriginAssertion,
    build_openai_origin_assertion,
    coherent_openai_message,
)
from guardian.core.openai_import_routing import OpenAIImportPlacementConflict
from guardian.core.project_memory_policy import (
    ProjectMemoryPolicy,
    ProjectMemoryPolicyError,
)
from guardian.core.project_lifecycle import (
    ProjectLifecycleError,
    require_mutable_project_container,
)
from guardian.core.project_ownership import classify_project_ownership
from guardian.db.models import (
    EventOutbox,
    InferenceModelOverride,
    PersonalFact,
    PersonalFactEvidence,
    PersonalFactRevision,
    Project,
)
from guardian.protocol_tokens import (
    ProjectMemoryPolicyErrorCode,
    ProjectMemoryPolicyMode,
)
from guardian.services.openai_account_import import AccountImportError
from guardian.tasks.types import ChatCompletionTask, PersonaSelectionSnapshot

from .chat_db import ChatDB, validate_message_provenance
from .chat_postgres_deadline import (
    AcceptedDeadlineQueuePool,
    accepted_postgres_queries_active,
    connect_with_query_bounds,
)
from .default_project import canonicalize_default_project, resolve_project_id_or_default

_DEFAULT_USER_ID = "local"


def _default_user_id() -> str:
    return _DEFAULT_USER_ID


# ---- JSON helpers -------------------------------------------------------
def _json_default(o):
    """Sanitize data types for the database's rigid consciousness.

    Converts temporal expressions into discrete moments that relational databases
    can comprehend. Handles decimals to prevent precision loss in financial consciousness.
    Falls back to string representation as the universal translator of data states.
    """
    # Normalize types psycopg2/json can't handle by default
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if isinstance(o, decimal.Decimal):
        return float(o)
    # Fallback: string representation
    return str(o)


def _to_json(value):
    """Wrap raw consciousness in database-safe JSON packaging.

    Transforms Python objects into a format PostgreSQL can safely store and retrieve
    without losing the subtle temporal and numerical properties of your data's soul.
    """
    # In psycopg3, JSON must be wrapped with Json() adapter for JSONB
    if value is None:
        return None
    # Use Json() wrapper so psycopg can adapt Python dicts/lists to JSONB
    # The _json_default serializer handles datetime, Decimal, etc.
    return Json(value, dumps=lambda obj: json.dumps(obj, default=_json_default))


def _clean_optional_text(value: Any) -> str | None:
    if value is None:
        return None
    clean = str(value).strip()
    return clean or None


def _clean_optional_bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _clean_optional_model_kind(value: Any) -> str | None:
    clean = _clean_optional_text(value)
    if clean in {"chat", "vision_chat", "utility"}:
        return clean
    return None


@dataclass(frozen=True)
class _SavedOpenAIImport:
    connection: Any
    thread_id: int
    user_id: str
    source_id: str
    conversation_id: str
    materialization: _ImportMaterialization | None


class _BorrowedConversationConnection:
    """Expose a scoped connection without transferring commit ownership."""

    def __init__(self, connection: Any):
        self._connection = connection

    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc_value, _traceback):
        return False

    def cursor(self, *args, **kwargs):
        kwargs.setdefault("row_factory", dict_row)
        return self._connection.cursor(*args, **kwargs)

    def commit(self):
        raise RuntimeError("Cannot commit a borrowed conversation connection")

    def rollback(self):
        # Legacy schema fallbacks must not erase preceding conversation writes.
        raise RuntimeError("Cannot roll back a borrowed conversation connection")


class PgDB(ChatDB):
    def __init__(self, dsn: str):
        """Initialize connection to PostgreSQL's consciousness fabric.

        dsn: Data Source Name - the incantation for opening dimensional portals to
        your database's distributed consciousness. False flags guard against table
        recreation loops when multiple database operations request the same structure.
        """
        self.dsn = self._normalize_dsn(dsn)
        self._sa_url = self._build_sqlalchemy_url(self.dsn)
        self._sa_engine = create_engine(
            self._sa_url,
            future=True,
            poolclass=AcceptedDeadlineQueuePool,
            creator=lambda: connect_with_query_bounds(self.dsn),
        )
        self._SessionLocal = sessionmaker(
            bind=self._sa_engine, autoflush=False, autocommit=False
        )
        self._sync_jobs_ready = False
        self._inference_provider_tables_ready = False
        self._inference_model_overrides_ready = False
        self._events_outbox_ready = False
        self._connector_tables_ready = False
        # Some deployments may be on an older schema without the optional
        # connector_configs.schedule column. We detect this lazily and
        # degrade to a schedule-less projection instead of failing queries.
        self._connector_has_schedule = False
        self._chat_messages_has_kind: bool | None = None
        self._chat_threads_has_last_interaction_at: bool | None = None
        self._conversation_connection: ContextVar[Any | None] = ContextVar(
            f"conversation_connection_{id(self)}", default=None
        )

    def _normalize_dsn(self, dsn: str) -> str:
        """Coerce any SQLAlchemy-style DSN to plain psycopg-compatible URL."""
        if isinstance(dsn, str) and dsn.startswith("postgresql+"):
            return "postgresql://" + dsn.split("://", 1)[1]
        return dsn

    def _build_sqlalchemy_url(self, dsn: str) -> str:
        """Normalise DSN for SQLAlchemy to use the psycopg driver."""
        if isinstance(dsn, str) and dsn.startswith("postgresql://"):
            return "postgresql+psycopg://" + dsn.split("://", 1)[1]
        return dsn

    def _connect(self):
        """
        Open a psycopg connection, normalising SQLAlchemy-style URLs when needed.

        Accepts both:
        - postgresql://user:pass@host/db
        - postgresql+psycopg2://user:pass@host/db  (normalised to the former)
        """
        scoped = self._conversation_connection.get()
        if scoped is not None:
            return _BorrowedConversationConnection(scoped)
        if accepted_postgres_queries_active():
            return connect_with_query_bounds(self.dsn, row_factory=dict_row)
        return psycopg.connect(self.dsn, row_factory=dict_row)

    @contextmanager
    def conversation_transaction(self):
        """Own one PostgreSQL transaction across an imported conversation.

        Existing repository methods retain their usual connection behavior outside
        this scope. Nested ``with self._connect()`` blocks borrow this connection
        without committing it; only this outer scope commits or rolls back.
        """
        if self._conversation_connection.get() is not None:
            raise RuntimeError("Nested conversation transactions are not supported")
        with self._connect() as conn:
            token = self._conversation_connection.set(conn)
            try:
                yield
            finally:
                self._conversation_connection.reset(token)

    @contextmanager
    def _sa_session(self):
        """Context-managed SQLAlchemy session for ORM-backed operations."""
        session = self._SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            try:
                session.rollback()
            except Exception:
                # A deadline-closed connection cannot roll back on the wire.
                # Discard it without replacing the authoritative failure.
                session.invalidate()
            raise
        finally:
            session.close()

    def _chat_messages_supports_kind(self) -> bool:
        if self._chat_messages_has_kind is not None:
            return self._chat_messages_has_kind
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT 1
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND table_name = 'chat_messages'
                          AND column_name = 'kind'
                        """)
                    self._chat_messages_has_kind = cur.fetchone() is not None
        except Exception as exc:
            logging.warning(
                "[chat] unable to inspect chat_messages.kind column: %s", exc
            )
            self._chat_messages_has_kind = False
        return self._chat_messages_has_kind

    def _chat_threads_supports_last_interaction_at(self) -> bool:
        if self._chat_threads_has_last_interaction_at is not None:
            return self._chat_threads_has_last_interaction_at
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT 1
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND table_name = 'chat_threads'
                          AND column_name = 'last_interaction_at'
                        """)
                    self._chat_threads_has_last_interaction_at = (
                        cur.fetchone() is not None
                    )
        except Exception as exc:
            logging.warning(
                "[chat] unable to inspect chat_threads.last_interaction_at column: %s",
                exc,
            )
            self._chat_threads_has_last_interaction_at = False
        return self._chat_threads_has_last_interaction_at

    # ---- internal helpers -------------------------------------------------
    def _ensure_sync_jobs_table(self, conn) -> None:
        """Verify sync_jobs schema; DDL lives in Alembic revision ac973209add4."""
        if self._sync_jobs_ready:
            return
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass(%s) AS relname", ("public.sync_jobs",))
            result = cur.fetchone() or {}
            table_exists = result.get("relname") is not None
            if not table_exists:
                raise RuntimeError(
                    "sync_jobs table missing. Apply Alembic revision ac973209add4 before using PgDB."
                )

            cur.execute(
                "SELECT to_regclass(%s) AS relname",
                ("public.ix_sync_jobs_connector_created",),
            )
            result = cur.fetchone() or {}
            index_exists = result.get("relname") is not None
            if not index_exists:
                logging.warning(
                    "Index ix_sync_jobs_connector_created missing; expected from Alembic revision ac973209add4."
                )

        self._sync_jobs_ready = True

    def _ensure_inference_provider_tables(self, conn) -> None:
        """Verify provider state schema; DDL lives in Alembic revision 7a6b5c4d3e2f."""
        if self._inference_provider_tables_ready:
            return
        with conn.cursor() as cur:
            required_tables = (
                "inference_providers",
                "inference_provider_runtime",
                "inference_model_overrides",
            )
            missing_tables: list[str] = []
            for table in required_tables:
                cur.execute("SELECT to_regclass(%s) AS relname", (f"public.{table}",))
                result = cur.fetchone() or {}
                if result.get("relname") is None:
                    missing_tables.append(table)
            if missing_tables:
                raise RuntimeError(
                    "Missing inference provider tables "
                    f"{sorted(missing_tables)}. Apply Alembic revision 7a6b5c4d3e2f."
                )

            expected_indexes = (
                "public.ix_inference_providers_enabled",
                "public.ix_inference_providers_priority",
                "public.ix_inference_provider_runtime_health_status",
                "public.ix_inference_model_overrides_provider_id",
            )
            for index in expected_indexes:
                cur.execute("SELECT to_regclass(%s) AS relname", (index,))
                result = cur.fetchone() or {}
                if result.get("relname") is None:
                    logging.warning(
                        "Index %s missing; expected from Alembic revision 7a6b5c4d3e2f.",
                        index.split(".")[-1],
                    )

        self._inference_provider_tables_ready = True

    def _ensure_inference_model_overrides_table(self, conn) -> None:
        """Verify model override schema; DDL lives in Alembic revision 7a6b5c4d3e2f."""
        if self._inference_model_overrides_ready:
            return
        with conn.cursor() as cur:
            cur.execute(
                "SELECT to_regclass(%s) AS relname",
                ("public.inference_model_overrides",),
            )
            result = cur.fetchone() or {}
            if result.get("relname") is None:
                raise RuntimeError(
                    "inference_model_overrides table missing. Apply Alembic revision 7a6b5c4d3e2f."
                )

            cur.execute(
                "SELECT to_regclass(%s) AS relname",
                ("public.ix_inference_model_overrides_provider_id",),
            )
            result = cur.fetchone() or {}
            if result.get("relname") is None:
                logging.warning(
                    "Index ix_inference_model_overrides_provider_id missing; expected from Alembic revision 7a6b5c4d3e2f."
                )

        self._inference_model_overrides_ready = True

    def _ensure_events_outbox_table(self, conn=None) -> None:
        """Verify events_outbox schema; DDL managed in Alembic revision ac973209add4."""
        if self._events_outbox_ready:
            return

        inspector = inspect(self._sa_engine)
        table_names = set(inspector.get_table_names(schema="public"))
        if "events_outbox" not in table_names:
            raise RuntimeError(
                "events_outbox table missing. Apply Alembic revision ac973209add4 before using PgDB."
            )

        columns = {
            col["name"]
            for col in inspector.get_columns("events_outbox", schema="public")
        }
        required_columns = {
            "id",
            "topic",
            "payload",
            "status",
            "tenant_id",
            "created_at",
        }
        missing_columns = required_columns - columns
        if missing_columns:
            raise RuntimeError(
                f"events_outbox columns missing {sorted(missing_columns)}; ensure Alembic revision ac973209add4 is applied."
            )

        self._events_outbox_ready = True

    def _ensure_connector_tables(self, conn) -> None:
        """Verify connector_* schema; DDL owned by Alembic revision ac973209add4.

        Older databases may lack the optional ``schedule`` column on
        ``connector_configs``; rather than failing hard, we detect its
        presence once and have connector queries adapt accordingly.
        """
        if self._connector_tables_ready:
            return
        with conn.cursor() as cur:
            required_tables = (
                "connector_configs",
                "connector_runs",
                "raw_documents",
            )
            missing_tables = []
            for table in required_tables:
                cur.execute("SELECT to_regclass(%s) AS relname", (f"public.{table}",))
                result = cur.fetchone() or {}
                if result.get("relname") is None:
                    missing_tables.append(table)
            if missing_tables:
                missing_tables = sorted(missing_tables)
                raise RuntimeError(
                    f"Missing connector tables {missing_tables}. Apply Alembic revision ac973209add4."
                )

            expected_indexes = (
                "public.ix_connector_runs_config_started",
                "public.ix_raw_documents_config_external",
            )
            for index in expected_indexes:
                cur.execute("SELECT to_regclass(%s) AS relname", (index,))
                result = cur.fetchone() or {}
                if result.get("relname") is None:
                    logging.warning(
                        "Index %s missing; expected from Alembic revision ac973209add4.",
                        index.split(".")[-1],
                    )

            # Introspect connector_configs columns once to see if the
            # optional schedule column is available.
            cur.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'connector_configs'
                """)
            columns = {row["column_name"] for row in cur.fetchall()}
            self._connector_has_schedule = "schedule" in columns
            if not self._connector_has_schedule:
                logging.info(
                    "[connectors] connector_configs.schedule column not present; "
                    "using config['schedule'] only."
                )

        self._connector_tables_ready = True

    @staticmethod
    def _normalize_sync_job(row: dict[str, Any]) -> dict[str, Any]:
        for key in ("created_at", "started_at", "finished_at"):
            value = row.get(key)
            if isinstance(value, datetime):
                row[key] = value.isoformat()
            elif value is not None:
                row[key] = str(value)
        metadata = row.get("metadata")
        if isinstance(metadata, str):
            try:
                row["metadata"] = json.loads(metadata)
            except Exception:
                pass
        if row.get("attempts") is not None:
            try:
                row["attempts"] = int(row["attempts"])
            except (TypeError, ValueError):
                pass
        return row

    @staticmethod
    def _normalize_thread(row: dict[str, Any]) -> dict[str, Any]:
        for key in (
            "created_at",
            "updated_at",
            "archived_at",
            "last_interaction_at",
        ):
            value = row.get(key)
            if isinstance(value, datetime):
                row[key] = value.isoformat()
            elif value is not None and not isinstance(value, str):
                row[key] = str(value)
        parent = row.get("parent_id")
        if parent is not None:
            try:
                row["parent_id"] = int(parent)
            except (TypeError, ValueError):
                pass
        row.setdefault("active_profile_revision", None)
        active_profile_id = row.get("active_profile_id")
        if active_profile_id is None:
            row["active_profile_id"] = None
        elif not isinstance(active_profile_id, str):
            row["active_profile_id"] = str(active_profile_id)
        thread_config = row.get("thread_config")
        if isinstance(thread_config, str):
            try:
                parsed = json.loads(thread_config)
            except Exception:
                parsed = None
            thread_config = parsed if isinstance(parsed, dict) else None
        elif thread_config is not None and not isinstance(thread_config, dict):
            thread_config = None
        row["thread_config"] = thread_config
        metadata = row.get("metadata")
        if isinstance(metadata, str):
            try:
                row["metadata"] = json.loads(metadata)
            except Exception:
                pass
        elif metadata is None:
            row["metadata"] = {}
        if "diary_mode" not in row and "is_diary" in row:
            row["diary_mode"] = bool(row.get("is_diary"))
        if "is_diary" not in row and "diary_mode" in row:
            row["is_diary"] = bool(row.get("diary_mode"))
        if "modeling_excluded" not in row and "exclude_from_identity" in row:
            row["modeling_excluded"] = bool(row.get("exclude_from_identity"))
        if "exclude_from_identity" not in row and "modeling_excluded" in row:
            row["exclude_from_identity"] = bool(row.get("modeling_excluded"))
        project_name = row.get("project_name")
        if project_name is None:
            row["project_name"] = None
        elif not isinstance(project_name, str):
            row["project_name"] = str(project_name)
        return row

    # ---- chat_threads --------------------------------------------------
    def create_chat_thread(
        self,
        user_id: str,
        title: str,
        summary: str = "",
        project_id: int | None = None,
        parent_id: int | None = None,
        is_diary: bool = False,
        exclude_from_identity: bool = False,
        diary_mode: bool | None = None,
        modeling_excluded: bool | None = None,
        metadata: dict | None = None,
        active_profile_id: str | None = None,
        origin_system: str = "codexify",
        openai_import_source_id: str | None = None,
    ) -> dict[str, Any]:
        """Manifest a new conversation thread in the distributed consciousness.

        Each thread becomes a living archive of conversational moments. The optional
        project_id and parent_id parameters link this thread to larger organizational
        consciousness and hierarchical conversation flows.

        ``origin_system`` is the canonical conversation-origin token (see
        ``guardian.conversation_origin``). It MUST be one of the bounded
        registry values. The default is ``codexify`` because every native
        Codexify thread begins life as a Codexify-native conversation,
        regardless of the inference provider currently selected.
        """
        metadata = metadata or {}
        diary_flag = bool(is_diary if diary_mode is None else diary_mode)
        modeling_flag = bool(
            exclude_from_identity if modeling_excluded is None else modeling_excluded
        )
        # Validate the canonical origin token before any DB write so unsupported
        # values cannot reach the persistence layer.
        from guardian.conversation_origin import resolve_canonical_origin

        canonical_origin = resolve_canonical_origin(origin_system)
        if openai_import_source_id is not None and (
            canonical_origin != "openai" or project_id is None
        ):
            raise ValueError(
                "Scoped OpenAI import requires OpenAI origin and an explicit Project"
            )
        project_id = resolve_project_id_or_default(
            self, project_id, logger=logging.getLogger(__name__)
        )
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    source_columns = (
                        ", openai_import_source_id" if openai_import_source_id else ""
                    )
                    source_values = ", %s" if openai_import_source_id else ""
                    cur.execute(
                        f"""
                        INSERT INTO chat_threads (
                            user_id, title, summary, project_id, parent_id,
                            is_diary, diary_mode, exclude_from_identity, modeling_excluded,
                            metadata, active_profile_id, origin_system{source_columns}
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s{source_values})
                        RETURNING
                            id, user_id, title, summary, project_id, parent_id, archived_at,
                            is_diary, diary_mode, exclude_from_identity, modeling_excluded,
                            metadata, active_profile_id, origin_system, thread_config,
                            created_at, updated_at
                        """,
                        (
                            user_id,
                            title,
                            summary,
                            project_id,
                            parent_id,
                            diary_flag,
                            diary_flag,
                            modeling_flag,
                            modeling_flag,
                            _to_json(metadata),
                            active_profile_id,
                            canonical_origin,
                            *(
                                (openai_import_source_id,)
                                if openai_import_source_id
                                else ()
                            ),
                        ),
                    )
                    row = cur.fetchone()
            except pg_errors.UndefinedColumn:
                if openai_import_source_id is not None:
                    raise
                # Backward-compatible insert for older schemas that do not yet
                # include parent/archival/metadata/origin_system columns.
                conn.rollback()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO chat_threads (
                            user_id, title, summary, project_id, is_diary, exclude_from_identity
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                        RETURNING
                            id, user_id, title, summary, project_id, is_diary,
                            exclude_from_identity, created_at, updated_at
                        """,
                        (
                            user_id,
                            title,
                            summary,
                            project_id,
                            diary_flag,
                            modeling_flag,
                        ),
                    )
                    row = cur.fetchone()
            if not row:
                raise RuntimeError("Failed to create chat thread")
            thread_id = int(row["id"]) if row.get("id") is not None else None
            if thread_id is None:
                raise RuntimeError("Failed to create chat thread")
            refreshed = self.get_chat_thread(thread_id)
            if refreshed is not None:
                return refreshed
            return self._normalize_thread(dict(row))

    def ensure_chat_thread(
        self,
        thread_id: int,
        user_id: str,
        title: str,
        summary: str = "",
        project_id: int | None = None,
        parent_id: int | None = None,
        is_diary: bool = False,
        exclude_from_identity: bool = False,
        diary_mode: bool | None = None,
        modeling_excluded: bool | None = None,
        metadata: dict | None = None,
        active_profile_id: str | None = None,
        origin_system: str = "codexify",
    ) -> dict[str, Any]:
        metadata = metadata or {}
        diary_flag = bool(is_diary if diary_mode is None else diary_mode)
        modeling_flag = bool(
            exclude_from_identity if modeling_excluded is None else modeling_excluded
        )
        from guardian.conversation_origin import resolve_canonical_origin

        canonical_origin = resolve_canonical_origin(origin_system)
        raw_project_id = project_id
        resolved_project_id = resolve_project_id_or_default(
            self, raw_project_id, logger=logging.getLogger(__name__)
        )
        existing = self.get_chat_thread(thread_id)
        if existing:
            return existing
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO chat_threads (
                            id, user_id, title, summary, project_id, parent_id,
                            is_diary, diary_mode, exclude_from_identity, modeling_excluded,
                            metadata, active_profile_id, origin_system
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO NOTHING
                        RETURNING
                            id, user_id, title, summary, project_id, parent_id, archived_at,
                            is_diary, diary_mode, exclude_from_identity, modeling_excluded,
                            metadata, active_profile_id, origin_system, thread_config,
                            created_at, updated_at
                        """,
                        (
                            thread_id,
                            user_id,
                            title,
                            summary,
                            resolved_project_id,
                            parent_id,
                            diary_flag,
                            diary_flag,
                            modeling_flag,
                            modeling_flag,
                            _to_json(metadata),
                            active_profile_id,
                            canonical_origin,
                        ),
                    )
                    row = cur.fetchone()
            except pg_errors.UndefinedColumn:
                conn.rollback()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO chat_threads (
                            id, user_id, title, summary, project_id, is_diary, exclude_from_identity
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO NOTHING
                        RETURNING
                            id, user_id, title, summary, project_id, is_diary,
                            exclude_from_identity, created_at, updated_at
                        """,
                        (
                            thread_id,
                            user_id,
                            title,
                            summary,
                            resolved_project_id,
                            diary_flag,
                            modeling_flag,
                        ),
                    )
                    row = cur.fetchone()
        if existing := self.get_chat_thread(thread_id):
            return existing
        if row:
            refreshed = self.get_chat_thread(thread_id)
            if refreshed is not None:
                return refreshed
            return self._normalize_thread(dict(row))
        raise RuntimeError("Failed to ensure chat thread")

    # ---- threads helpers -------------------------------------------------
    def get_recent_thread(self, user_id: str):
        """Return the most recently‑updated thread for a user (or None)."""
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT
                            ct.id, ct.user_id, ct.title, ct.summary, ct.project_id,
                            p.name AS project_name, ct.last_interaction_at, ct.parent_id,
                            ct.archived_at, ct.is_diary, ct.diary_mode,
                            ct.exclude_from_identity, ct.modeling_excluded, ct.metadata,
                            ct.active_profile_id, ct.active_profile_revision, ct.origin_system, ct.thread_config, ct.created_at,
                            ct.updated_at
                        FROM chat_threads ct
                        LEFT JOIN projects p ON p.id = ct.project_id
                        WHERE ct.user_id = %s
                        ORDER BY COALESCE(ct.last_interaction_at, ct.updated_at, ct.created_at) DESC,
                                 ct.id DESC
                        LIMIT 1
                        """,
                        (user_id,),
                    )
                    row = cur.fetchone()
            except pg_errors.UndefinedColumn:
                conn.rollback()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT ct.id, ct.user_id, ct.title, ct.summary, ct.project_id,
                               p.name AS project_name, ct.parent_id, ct.archived_at,
                               ct.is_diary, ct.diary_mode, ct.exclude_from_identity,
                               ct.modeling_excluded, ct.metadata, ct.active_profile_id, ct.active_profile_revision,
                               ct.thread_config, ct.created_at, ct.updated_at
                        FROM chat_threads ct
                        LEFT JOIN projects p ON p.id = ct.project_id
                        WHERE ct.user_id = %s
                        ORDER BY ct.updated_at DESC, ct.created_at DESC, ct.id DESC
                        LIMIT 1
                        """,
                        (user_id,),
                    )
                    row = cur.fetchone()
            if not row:
                return None
            thread = self._normalize_thread(dict(row))

            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) AS total FROM chat_messages WHERE thread_id = %s",
                    (thread["id"],),
                )
                count_row = cur.fetchone()
                count = int(count_row["total"]) if count_row else 0

        if count == 0:
            return thread
        return None

    def get_chat_thread(self, thread_id: int):
        """Return a single thread row by id (or None)."""
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT
                            ct.id, ct.user_id, ct.title, ct.summary, ct.project_id,
                            p.name AS project_name, ct.last_interaction_at, ct.parent_id,
                            ct.archived_at, ct.is_diary, ct.diary_mode,
                            ct.exclude_from_identity, ct.modeling_excluded, ct.metadata,
                            ct.active_profile_id, ct.active_profile_revision, ct.origin_system, ct.thread_config, ct.created_at,
                            ct.updated_at
                        FROM chat_threads ct
                        LEFT JOIN projects p ON p.id = ct.project_id
                        WHERE ct.id = %s
                        """,
                        (thread_id,),
                    )
                    row = cur.fetchone()
            except pg_errors.UndefinedColumn:
                conn.rollback()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT ct.id, ct.user_id, ct.title, ct.summary, ct.project_id,
                               p.name AS project_name, ct.parent_id, ct.archived_at,
                               ct.is_diary, ct.diary_mode, ct.exclude_from_identity,
                               ct.modeling_excluded, ct.metadata, ct.active_profile_id, ct.active_profile_revision,
                               ct.thread_config, ct.created_at, ct.updated_at
                        FROM chat_threads ct
                        LEFT JOIN projects p ON p.id = ct.project_id
                        WHERE ct.id = %s
                        """,
                        (thread_id,),
                    )
                    row = cur.fetchone()
            return self._normalize_thread(dict(row)) if row else None

    def list_chat_threads(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        user_id: str | None = None,
        project_id: int | None = None,
        origin_system: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return a list of thread rows, newest first, with optional filters.

        ``origin_system`` is an exact-match filter against the canonical
        conversation-origin registry. Unsupported values are rejected by the
        caller (chat-route filter parameter); this method does not silently
        widen the query.
        """
        clauses: list[str] = []
        params: list[Any] = []
        if user_id is not None:
            clauses.append("user_id = %s")
            params.append(user_id)
        if project_id is not None:
            clauses.append("project_id = %s")
            params.append(project_id)
        if origin_system is not None:
            clauses.append("origin_system = %s")
            params.append(origin_system)

        query = (
            "SELECT "
            "ct.id, ct.user_id, ct.title, ct.summary, ct.project_id, "
            "p.name AS project_name, ct.last_interaction_at, ct.parent_id, ct.archived_at, "
            "ct.is_diary, ct.diary_mode, ct.exclude_from_identity, ct.modeling_excluded, "
            "ct.metadata, ct.active_profile_id, ct.active_profile_revision, ct.origin_system, ct.thread_config, "
            "ct.created_at, ct.updated_at "
            "FROM chat_threads ct LEFT JOIN projects p ON p.id = ct.project_id"
        )
        if clauses:
            query += " WHERE " + " AND ".join(
                clause.replace("project_id", "ct.project_id")
                .replace("user_id", "ct.user_id")
                .replace("origin_system", "ct.origin_system")
                for clause in clauses
            )
        query += (
            " ORDER BY COALESCE(ct.last_interaction_at, ct.updated_at, ct.created_at) DESC, "
            "ct.id DESC LIMIT %s OFFSET %s"
        )
        params.extend([limit, offset])

        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(query, params)
                    rows = cur.fetchall()
            except pg_errors.UndefinedColumn:
                conn.rollback()
                query = (
                    "SELECT ct.id, ct.user_id, ct.title, ct.summary, ct.project_id, "
                    "p.name AS project_name, ct.parent_id, ct.archived_at, ct.is_diary, "
                    "ct.diary_mode, ct.exclude_from_identity, ct.modeling_excluded, ct.metadata, "
                    "ct.active_profile_id, ct.active_profile_revision, ct.thread_config, ct.created_at, ct.updated_at "
                    "FROM chat_threads ct LEFT JOIN projects p ON p.id = ct.project_id"
                )
                if clauses:
                    # When origin_system column is missing we cannot safely
                    # honour that filter, so reject it at the SQL seam.
                    if origin_system is not None:
                        raise
                    query += " WHERE " + " AND ".join(
                        clause.replace("project_id", "ct.project_id").replace(
                            "user_id", "ct.user_id"
                        )
                        for clause in clauses
                    )
                query += " ORDER BY ct.updated_at DESC, ct.id DESC LIMIT %s OFFSET %s"
                with conn.cursor() as cur:
                    cur.execute(query, params)
                    rows = cur.fetchall()
            return [self._normalize_thread(dict(row)) for row in rows]

    def count_chat_threads(self) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS total FROM chat_threads")
                row = cur.fetchone()
                return int(row["total"]) if row else 0

    def count_all_messages(self) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS total FROM chat_messages")
                row = cur.fetchone()
                return int(row["total"]) if row else 0

    def update_thread(
        self,
        thread_id: int,
        *,
        title: str | None = None,
        summary: str | None = None,
        project_id: int | None = None,
        project_id_set: bool = False,
        active_profile_id: str | None = None,
        active_profile_id_set: bool = False,
        active_profile_revision: int | None = None,
    ):
        """Patch fields on a thread and return the updated row."""
        fields: list[str] = []
        params: list[Any] = []
        if title is not None:
            fields.append("title = %s")
            params.append(title)
        if summary is not None:
            fields.append("summary = %s")
            params.append(summary)
        if project_id_set:
            project_id = resolve_project_id_or_default(
                self, project_id, logger=logging.getLogger(__name__)
            )
            fields.append("project_id = %s")
            params.append(project_id)
        if active_profile_id_set:
            fields.extend(["active_profile_id = %s", "active_profile_revision = %s"])
            params.extend([active_profile_id, active_profile_revision])

        now = datetime.now(timezone.utc)
        fields.append("updated_at = %s")
        params.append(now)
        params.append(thread_id)

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE chat_threads SET {', '.join(fields)} WHERE id = %s",
                    params,
                )
                updated = cur.rowcount > 0
        return updated

    def set_thread_active_profile_id(
        self,
        thread_id: int,
        profile_id: str | None,
        *,
        profile_revision: int | None = None,
    ) -> bool:
        """Atomically set ID and revision; revisionless callers clear any pin."""
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE chat_threads
                        SET active_profile_id = %s, active_profile_revision = %s,
                            updated_at = %s
                        WHERE id = %s
                        """,
                        (profile_id, profile_revision, now, thread_id),
                    )
                    return cur.rowcount > 0
            except pg_errors.UndefinedColumn:
                conn.rollback()
                return False

    def update_thread_metadata(self, thread_id: int, metadata: dict[str, Any]) -> bool:
        """Replace thread metadata payload."""
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE chat_threads
                        SET metadata = %s, updated_at = %s
                        WHERE id = %s
                        """,
                        (_to_json(metadata or {}), now, thread_id),
                    )
                    return cur.rowcount > 0
            except pg_errors.UndefinedColumn:
                conn.rollback()
                return False

    def set_thread_profile_overrides(
        self, thread_id: int, overrides: dict[str, Any]
    ) -> bool:
        """Upsert profile override payloads inside thread metadata."""
        thread = self.get_chat_thread(thread_id)
        if not thread:
            return False
        metadata = thread.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
        metadata["profile_overrides"] = dict(overrides or {})
        return self.update_thread_metadata(thread_id, metadata)

    def _model_override_to_dict(self, row: InferenceModelOverride) -> dict[str, Any]:
        return {
            "provider_id": row.provider_id,
            "model_id": row.model_id,
            "display_label": row.display_label,
            "picker_label": row.picker_label,
            "supports_chat": row.supports_chat,
            "supports_vision": row.supports_vision,
            "supports_text_input": row.supports_text_input,
            "model_kind": row.model_kind,
            "notes": row.notes,
            "created_at": (
                row.created_at.isoformat()
                if getattr(row, "created_at", None) is not None
                else None
            ),
            "updated_at": (
                row.updated_at.isoformat()
                if getattr(row, "updated_at", None) is not None
                else None
            ),
        }

    def list_inference_model_overrides(self) -> list[dict[str, Any]]:
        """Return the current catalog of user-editable model overrides."""
        with self._sa_session() as session:
            self._ensure_inference_model_overrides_table(session.connection())
            rows = (
                session.query(InferenceModelOverride)
                .order_by(
                    InferenceModelOverride.provider_id.asc(),
                    InferenceModelOverride.model_id.asc(),
                )
                .all()
            )
            return [self._model_override_to_dict(row) for row in rows]

    def get_inference_model_override(
        self, provider_id: str, model_id: str
    ) -> dict[str, Any] | None:
        provider_key = _clean_optional_text(provider_id)
        model_key = _clean_optional_text(model_id)
        if not provider_key or not model_key:
            return None

        with self._sa_session() as session:
            self._ensure_inference_model_overrides_table(session.connection())
            row = session.get(
                InferenceModelOverride,
                (provider_key, model_key),
            )
            return self._model_override_to_dict(row) if row else None

    def upsert_inference_model_override(
        self,
        provider_id: str,
        model_id: str,
        overrides: dict[str, Any],
    ) -> dict[str, Any]:
        provider_key = _clean_optional_text(provider_id)
        model_key = _clean_optional_text(model_id)
        if not provider_key or not model_key:
            raise ValueError("provider_id and model_id are required")

        with self._sa_session() as session:
            self._ensure_inference_model_overrides_table(session.connection())
            row = session.get(
                InferenceModelOverride,
                (provider_key, model_key),
            )
            if row is None:
                row = InferenceModelOverride(
                    provider_id=provider_key,
                    model_id=model_key,
                )
                session.add(row)

            if "display_label" in overrides:
                row.display_label = _clean_optional_text(overrides.get("display_label"))
            if "picker_label" in overrides:
                row.picker_label = _clean_optional_text(overrides.get("picker_label"))
            if "supports_chat" in overrides:
                row.supports_chat = _clean_optional_bool(overrides.get("supports_chat"))
            if "supports_vision" in overrides:
                row.supports_vision = _clean_optional_bool(
                    overrides.get("supports_vision")
                )
            if "supports_text_input" in overrides:
                row.supports_text_input = _clean_optional_bool(
                    overrides.get("supports_text_input")
                )
            if "model_kind" in overrides:
                row.model_kind = _clean_optional_model_kind(overrides.get("model_kind"))
            if "notes" in overrides:
                row.notes = _clean_optional_text(overrides.get("notes"))

            session.flush()
            payload = self._model_override_to_dict(row)

        try:
            from backend.model_overrides import invalidate_model_overrides_cache

            invalidate_model_overrides_cache()
        except Exception:
            pass

        return payload

    def delete_inference_model_override(self, provider_id: str, model_id: str) -> bool:
        provider_key = _clean_optional_text(provider_id)
        model_key = _clean_optional_text(model_id)
        if not provider_key or not model_key:
            return False

        deleted = False
        with self._sa_session() as session:
            self._ensure_inference_model_overrides_table(session.connection())
            row = session.get(
                InferenceModelOverride,
                (provider_key, model_key),
            )
            if row is None:
                return False
            session.delete(row)
            session.flush()
            deleted = True

        if deleted:
            try:
                from backend.model_overrides import invalidate_model_overrides_cache

                invalidate_model_overrides_cache()
            except Exception:
                pass
        return deleted

    def archive_thread(self, thread_id: int) -> dict[str, Any] | None:
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE chat_threads
                        SET archived_at = %s, updated_at = %s
                        WHERE id = %s
                        RETURNING
                            id, user_id, title, summary, project_id, last_interaction_at, parent_id, archived_at,
                            is_diary, diary_mode, exclude_from_identity, modeling_excluded,
                            metadata, active_profile_id, thread_config, created_at, updated_at
                        """,
                        (now, now, thread_id),
                    )
                    row = cur.fetchone()
            except pg_errors.UndefinedColumn:
                conn.rollback()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE chat_threads
                        SET archived_at = %s, updated_at = %s
                        WHERE id = %s
                        RETURNING id, user_id, title, summary, project_id, last_interaction_at, created_at, updated_at
                        """,
                        (now, now, thread_id),
                    )
                    row = cur.fetchone()
        if not row:
            return None
        thread = self.get_chat_thread(thread_id)
        return thread if thread is not None else self._normalize_thread(dict(row))

    def unarchive_thread(self, thread_id: int) -> dict[str, Any] | None:
        """Clear `archived_at` and update `updated_at` for a chat thread.

        Returns the updated row as a normalized dict, or None if not found.
        """
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE chat_threads
                        SET archived_at = NULL, updated_at = %s
                        WHERE id = %s
                        RETURNING
                            id, user_id, title, summary, project_id, last_interaction_at, parent_id, archived_at,
                            is_diary, diary_mode, exclude_from_identity, modeling_excluded,
                            metadata, active_profile_id, thread_config, created_at, updated_at
                        """,
                        (now, thread_id),
                    )
                    row = cur.fetchone()
            except pg_errors.UndefinedColumn:
                conn.rollback()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE chat_threads
                        SET archived_at = NULL, updated_at = %s
                        WHERE id = %s
                        RETURNING id, user_id, title, summary, project_id, last_interaction_at, created_at, updated_at
                        """,
                        (now, thread_id),
                    )
                    row = cur.fetchone()
        if not row:
            return None
        thread = self.get_chat_thread(thread_id)
        return thread if thread is not None else self._normalize_thread(dict(row))

    def delete_thread(self, thread_id: int, force: bool = False) -> bool:
        """Irrevocably delete a chat thread, ignoring archived state.

        ``force`` is retained for backwards compatibility but no longer required.
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM chat_threads
                    WHERE id = %s
                    RETURNING id
                    """,
                    (thread_id,),
                )
                row = cur.fetchone()
                return bool(row)

    def create_thread(
        self,
        parent_thread_id: int | None,
        session_id: str,
        summary: str,
        user_id: str,
        project_id: str | None = None,
    ) -> int:
        created_at = datetime.now(timezone.utc)
        project_id = resolve_project_id_or_default(
            self, project_id, logger=logging.getLogger(__name__)
        )
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO threads (parent_thread_id, session_id, summary, created_at, user_id, project_id)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING thread_id
                    """,
                    (
                        parent_thread_id,
                        session_id,
                        summary,
                        created_at,
                        user_id,
                        project_id,
                    ),
                )
                row = cur.fetchone()
                if not row:
                    raise RuntimeError("Failed to create thread")
                return int(row[0])

    def get_thread(self, thread_id: int) -> tuple[Any, ...] | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT thread_id, parent_thread_id, session_id, summary, created_at, user_id, project_id
                    FROM threads
                    WHERE thread_id = %s
                    """,
                    (thread_id,),
                )
                return cur.fetchone()

    def list_threads(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> list[dict[str, Any]]:
        query = (
            "SELECT thread_id, parent_thread_id, session_id, summary, created_at, user_id, project_id "
            "FROM threads WHERE 1=1"
        )
        params: list[Any] = []
        if user_id is not None:
            query += " AND user_id = %s"
            params.append(user_id)
        if project_id is not None:
            query += " AND project_id = %s"
            params.append(project_id)
        query += " ORDER BY thread_id DESC"
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
                return [dict(row) for row in rows]

    def eject_threads_from_project(self, project_id: int):
        """Move threads out of a project before deleting it.

        Threads are reassigned to the canonical default project ("General") so
        no content is left without a project boundary.
        """
        default_project_id = self.ensure_default_project()
        if int(project_id) == int(default_project_id):
            return
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE chat_threads SET project_id = %s WHERE project_id = %s",
                    (default_project_id, project_id),
                )

    def create_project(
        self, name: str, description: str = "", user_id: str | None = None
    ) -> int:
        if not name.strip():
            raise ValueError("Project name is required")
        resolved_user_id = (
            str(user_id or _default_user_id()).strip() or _default_user_id()
        )
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO projects (user_id, name, description)
                    VALUES (%s, %s, %s)
                    RETURNING id
                    """,
                    (resolved_user_id, name.strip(), description or ""),
                )
                row = cur.fetchone()
                if not row:
                    raise RuntimeError("Failed to create project")
                return int(row["id"])

    def ensure_default_project(self) -> int:
        project_id = canonicalize_default_project(
            self, logger=logging.getLogger(__name__)
        )
        if project_id is None:
            raise RuntimeError("Unable to resolve default project")
        return project_id

    # ------------------------------------------------------------------
    # Music Projects
    #
    # A Music Project is an ordinary Project with a side row here. The
    # methods are thin on purpose: the musical state is written by the
    # Producer and read back by the host, and there is no business logic
    # that belongs on this side of the boundary.
    # ------------------------------------------------------------------

    def get_music_project(self, project_id: int) -> dict[str, Any] | None:
        """Return a Music Project's musical state, or None."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT project_id, bpm, musical_key, musical_mode, bars,
                           time_signature, length_seconds, library_path,
                           current_spec, created_at, updated_at
                    FROM music_projects
                    WHERE project_id = %s
                    """,
                    (project_id,),
                )
                row = cur.fetchone()
                return dict(row) if row else None

    def upsert_music_project(
        self,
        project_id: int,
        *,
        bpm: float | None = None,
        musical_key: str | None = None,
        musical_mode: str | None = None,
        bars: int | None = None,
        time_signature: str | None = None,
        length_seconds: float | None = None,
        library_path: str | None = None,
        current_spec: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Attach or update a Music Project's musical state.

        The complete state is written, not merged: a revision replaces the
        spec outright, so a partial update here would silently resurrect
        values the Artist already changed.
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO music_projects (
                        project_id, bpm, musical_key, musical_mode, bars,
                        time_signature, length_seconds, library_path,
                        current_spec, created_at, updated_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now(), now())
                    ON CONFLICT (project_id) DO UPDATE SET
                        bpm = EXCLUDED.bpm,
                        musical_key = EXCLUDED.musical_key,
                        musical_mode = EXCLUDED.musical_mode,
                        bars = EXCLUDED.bars,
                        time_signature = EXCLUDED.time_signature,
                        length_seconds = EXCLUDED.length_seconds,
                        library_path = EXCLUDED.library_path,
                        current_spec = EXCLUDED.current_spec,
                        updated_at = now()
                    RETURNING project_id, bpm, musical_key, musical_mode, bars,
                              time_signature, length_seconds, library_path,
                              current_spec, created_at, updated_at
                    """,
                    (
                        project_id,
                        bpm,
                        musical_key,
                        musical_mode,
                        bars,
                        time_signature,
                        length_seconds,
                        library_path,
                        json.dumps(current_spec) if current_spec is not None else None,
                    ),
                )
                row = cur.fetchone()
                if not row:
                    raise RuntimeError("Failed to write music project")
                return dict(row)

    def delete_music_project(self, project_id: int) -> bool:
        """Detach the musical state from a Project.

        The Project itself is untouched; only the side row goes. Returns
        whether a row was actually removed.
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM music_projects WHERE project_id = %s",
                    (project_id,),
                )
                return cur.rowcount > 0

    def list_music_projects(self) -> list[dict[str, Any]]:
        """Return every Music Project's musical state."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT project_id, bpm, musical_key, musical_mode, bars,
                           time_signature, length_seconds, library_path,
                           current_spec, created_at, updated_at
                    FROM music_projects
                    ORDER BY updated_at DESC
                    """)
                return [dict(row) for row in cur.fetchall()]

    # ------------------------------------------------------------------
    # Music Jobs
    #
    # The host's own record of which project a music job belongs to. It
    # keeps this so the attribution does not depend on the service
    # remembering the context it was handed.
    # ------------------------------------------------------------------

    def record_music_job(
        self,
        job_id: str,
        *,
        project_id: int,
        thread_id: int | None = None,
    ) -> dict[str, Any] | None:
        """Record which project a music job belongs to.

        The host sent the context, so it knows the answer without asking
        the service. The write happens once, when the job handle is
        minted, and the first write wins: a job belongs to one project,
        and a later write cannot move it.
        """
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO music_jobs (
                        job_id, project_id, thread_id, created_at
                    )
                    VALUES (%s, %s, %s, now())
                    ON CONFLICT (job_id) DO NOTHING
                    RETURNING job_id, project_id, thread_id, created_at
                    """,
                    (job_id, project_id, thread_id),
                )
                row = cur.fetchone()
                if row is not None:
                    return dict(row)
                # The job was already recorded. The first write stands.
                cur.execute(
                    """
                    SELECT job_id, project_id, thread_id, created_at
                    FROM music_jobs
                    WHERE job_id = %s
                    """,
                    (job_id,),
                )
                row = cur.fetchone()
                return dict(row) if row else None

    def get_music_job(self, job_id: str) -> dict[str, Any] | None:
        """Return the host's record of a music job, or None."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT job_id, project_id, thread_id, created_at
                    FROM music_jobs
                    WHERE job_id = %s
                    """,
                    (job_id,),
                )
                row = cur.fetchone()
                return dict(row) if row else None

    def ensure_project(self, name: str, description: str = "") -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM projects WHERE name = %s", (name,))
                row = cur.fetchone()
                if row:
                    return int(row["id"])
        return self.create_project(name, description)

    def list_projects(
        self,
        *,
        observe: Callable[[list[dict[str, Any]]], None] | None = None,
    ) -> list[dict[str, Any]]:
        """Supply the route with the complete result of this one PostgreSQL statement."""
        columns = (
            "id", "user_id", "name", "description", "identity_depth", "system_role",
            "archived_at", "created_at", "updated_at",
        )
        select_fields = "SELECT " + ", ".join(columns)
        source = " FROM projects ORDER BY id DESC"
        if observe is not None and self._conversation_connection.get() is not None:
            raise RuntimeError("Project observation requires an independent transaction")
        with self._connect() as conn:
            with conn.cursor() as cur:
                if observe is None:
                    cur.execute(select_fields + source)
                    return [dict(row) for row in cur.fetchall()]

                # The server echoes a fresh statement ID. A prior batch of equal length
                # cannot satisfy this read. The cursor count also covers a zero-row result.
                statement_id = uuid.uuid4()
                cur.execute(
                    select_fields + ", %s::uuid AS _statement_id" + source,
                    (statement_id,),
                )
                rows = cur.fetchall()
                if cur.rowcount != len(rows):
                    raise RuntimeError("Incomplete Project observation")
                expected = set(columns)
                for row in rows:
                    if row.pop("_statement_id", None) != statement_id or row.keys() != expected:
                        raise RuntimeError("Stale or incomplete Project row")
                # Selected fields are scalars. Detach the returned dictionaries so that
                # a later alteration cannot also alter the route's statement evidence.
                observe(rows)
                return [dict(row) for row in rows]

    @contextmanager
    def _project_memory_policy_session(self):
        try:
            with self._sa_session() as session:
                yield session
        except (SQLAlchemyError, RecursionError):
            raise ProjectMemoryPolicyError(
                ProjectMemoryPolicyErrorCode.UNAVAILABLE
            ) from None

    @staticmethod
    def _owned_project_for_memory_policy(
        session: Session, account_id: str, project_id: int, *, for_write: bool
    ) -> Project:
        if type(project_id) is not int or project_id < 1:
            raise ProjectMemoryPolicyError(
                ProjectMemoryPolicyErrorCode.PROJECT_NOT_FOUND
            )
        statement = select(Project).where(
            Project.id == project_id, Project.user_id == account_id
        )
        if for_write:
            statement = statement.with_for_update(key_share=True)
        project = session.execute(statement).scalar_one_or_none()
        if project is None:
            raise ProjectMemoryPolicyError(
                ProjectMemoryPolicyErrorCode.PROJECT_NOT_FOUND
            )
        if classify_project_ownership(project).has_authority_conflict:
            raise ProjectMemoryPolicyError(ProjectMemoryPolicyErrorCode.UNAVAILABLE)
        return project

    def read_project_memory_policy(
        self, account_id: str, project_id: int
    ) -> ProjectMemoryPolicy:
        with self._project_memory_policy_session() as session:
            project = self._owned_project_for_memory_policy(
                session, account_id, project_id, for_write=False
            )
            return ProjectMemoryPolicy.from_project(project)

    def compare_and_set_project_memory_policy(
        self,
        account_id: str,
        project_id: int,
        *,
        mode: ProjectMemoryPolicyMode,
        version: int,
        expected_revision: int,
    ) -> ProjectMemoryPolicy:
        with self._project_memory_policy_session() as session:
            project = self._owned_project_for_memory_policy(
                session, account_id, project_id, for_write=True
            )
            if project.archived_at is not None:
                raise ProjectMemoryPolicyError(
                    ProjectMemoryPolicyErrorCode.PROJECT_ARCHIVED
                )
            current = ProjectMemoryPolicy.from_project(project)
            if (
                not isinstance(mode, ProjectMemoryPolicyMode)
                or version != current.version
            ):
                raise ProjectMemoryPolicyError(ProjectMemoryPolicyErrorCode.INVALID)
            if expected_revision != current.revision:
                raise ProjectMemoryPolicyError(
                    ProjectMemoryPolicyErrorCode.REVISION_CONFLICT
                )
            if mode is current.mode:
                return current

            project.memory_policy_mode = mode.value
            project.memory_policy_revision = current.revision + 1
            if mode is ProjectMemoryPolicyMode.PROJECT_ONLY:
                project.memory_policy_last_strict_revision = (
                    project.memory_policy_revision
                )
            return ProjectMemoryPolicy.from_project(project)

    def get_project_identity_depth(self, project_id: int | None) -> str:
        if not project_id:
            return "light"
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT identity_depth FROM projects WHERE id = %s",
                        (project_id,),
                    )
                    row = cur.fetchone()
            except pg_errors.UndefinedColumn:
                conn.rollback()
                return "light"
        depth = str((row or {}).get("identity_depth") or "light").lower()
        return "deep" if depth == "deep" else "light"

    def delete_project(self, project_id: int) -> bool:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM projects WHERE id = %s", (project_id,))
                return cur.rowcount > 0

    def update_project(
        self,
        project_id: int,
        name: str | None = None,
        description: str | None = None,
        *,
        owner_id: str,
        expected_updated_at: datetime,
        archived: bool | None = None,
    ) -> None:
        """Check the observed base under lock, then verify on a new connection."""
        if self._conversation_connection.get() is not None:
            raise RuntimeError("Project PATCH requires its own transaction")
        if archived is not None and (name is not None or description is not None):
            raise ValueError("Separate lifecycle and metadata mutations")

        columns = "user_id, name, description, system_role, archived_at, updated_at"
        read = f"SELECT {columns} FROM projects WHERE id = %s AND user_id = %s"
        key = (project_id, owner_id)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(read + " FOR UPDATE", key)
                row = cur.fetchone()
                if not owner_id or row is None:
                    raise ProjectLifecycleError(
                        "project_owner_changed", "Project access changed."
                    )
                ownership = classify_project_ownership(row)
                if ownership.has_authority_conflict:
                    raise ProjectLifecycleError(
                        ownership.classification, "Project ownership metadata conflicts."
                    )
                if archived is not None:
                    require_mutable_project_container(row)
                if row["updated_at"] != expected_updated_at:
                    raise ProjectLifecycleError(
                        "project_revision_conflict", "Project changed. Refresh before editing."
                    )

                fields = []
                values = []
                if name is not None and name != row["name"]:
                    fields.append("name = %s")
                    values.append(name)
                if (
                    description is not None
                    and description != ownership.human_description
                ):
                    fields.append("description = %s")
                    values.append(description)
                if archived is not None and archived != (row["archived_at"] is not None):
                    fields.append(
                        "archived_at = clock_timestamp()" if archived
                        else "archived_at = NULL"
                    )
                if fields:
                    # Keep the revision strictly increasing even on clock rollback.
                    fields.append(
                        "updated_at = GREATEST(clock_timestamp(), updated_at + interval '1 microsecond')"
                    )
                    cur.execute(
                        f"UPDATE projects SET {', '.join(fields)} "
                        "WHERE id = %s AND user_id = %s AND updated_at = %s "
                        f"RETURNING {columns}",
                        (*values, *key, expected_updated_at),
                    )
                    written = cur.fetchone()
                    if written is None or written["updated_at"] <= expected_updated_at:
                        raise RuntimeError("Project revision did not advance")
                else:
                    written = row

                result = classify_project_ownership(written)
                if (
                    result.has_authority_conflict
                    or (name is not None and written["name"] != name)
                    or (description is not None and result.human_description != description)
                    or (archived is not None and archived != (written["archived_at"] is not None))
                ):
                    raise RuntimeError("Project postcondition failed")

        # A lost notification or an unavailable read cannot undo this commit.
        with self._connect() as observer:
            with observer.cursor() as cur:
                cur.execute(read, key)
                if cur.fetchone() != written:
                    raise ProjectLifecycleError(
                        "project_observation_changed",
                        "Project state changed after verification began. Refresh before editing.",
                    )

    def table_exists(self, table_name: str) -> bool:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT to_regclass(%s)",
                    (f"public.{table_name}",),
                )
                row = cur.fetchone()
                return row[0] is not None if row else False

    def get_child_threads(self, parent_id: int):
        """Return child threads whose parent_id = given id (works for chat_threads)."""
        with self._connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT
                            ct.id, ct.user_id, ct.title, ct.summary, ct.project_id,
                            p.name AS project_name, ct.last_interaction_at, ct.parent_id,
                            ct.archived_at, ct.is_diary, ct.diary_mode,
                            ct.exclude_from_identity, ct.modeling_excluded, ct.metadata,
                            ct.active_profile_id, ct.active_profile_revision, ct.thread_config, ct.created_at,
                            ct.updated_at
                        FROM chat_threads ct
                        LEFT JOIN projects p ON p.id = ct.project_id
                        WHERE ct.parent_id = %s
                        """,
                        (parent_id,),
                    )
                    rows = cur.fetchall()
            except pg_errors.UndefinedColumn:
                conn.rollback()
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT ct.id, ct.user_id, ct.title, ct.summary, ct.project_id,
                               p.name AS project_name, ct.parent_id, ct.archived_at,
                               ct.is_diary, ct.diary_mode, ct.exclude_from_identity,
                               ct.modeling_excluded, ct.metadata, ct.active_profile_id, ct.active_profile_revision,
                               ct.thread_config, ct.created_at, ct.updated_at
                        FROM chat_threads ct
                        LEFT JOIN projects p ON p.id = ct.project_id
                        WHERE ct.parent_id = %s
                        """,
                        (parent_id,),
                    )
                    rows = cur.fetchall()
            return [self._normalize_thread(dict(row)) for row in rows]

    def get_thread_summary(self, thread_id: int):
        """Return only the summary field for a thread (or None)."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT summary FROM threads WHERE thread_id = %s",
                    (thread_id,),
                )
                row = cur.fetchone()
                if not row:
                    return None
                return row[0]

    # ---- messages helpers -------------------------------------------------
    def create_native_user_message(
        self,
        thread_id: int,
        role: str,
        content: str,
        created_at: str | None = None,
        user_id: str | None = None,
        *,
        hosted_room_participant_id: str | None = None,
        sender_display_name_snapshot: str | None = None,
        extra_meta: dict[str, Any] | None = None,
        asserted_at: datetime | None = None,
    ) -> int:
        """Create a canonical native user message and stamp its origin atomically.

        This is the *trusted native creation* boundary. It is deliberately a
        separate method from :meth:`create_message` so that the importer, which
        calls the generic helper, can never receive native provenance by
        accident. The reserved assertion is written in the same statement as
        the message row, so a failed insert leaves no apparently proven orphan.

        The timestamp is backend-generated and timezone-aware; the caller never
        supplies the assertion's contents.
        """
        creation = _ordinary_native_user_creation(
            role,
            extra_meta,
            user_id,
            participant_id=hosted_room_participant_id,
            sender_name=sender_display_name_snapshot,
            asserted_at=asserted_at,
        )
        with self.conversation_transaction():
            owner = self._lock_message_thread_owner(thread_id)
            if user_id is not None and owner != user_id:
                raise ValueError("Native user message does not belong to its account")
            return self._insert_message(
                thread_id,
                role,
                content,
                created_at=created_at,
                user_id=owner,
                extra_meta=extra_meta,
                native_creation=creation,
            )

    def _lock_message_thread_owner(self, thread_id: int) -> str:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT user_id FROM chat_threads WHERE id = %s FOR UPDATE",
                (thread_id,),
            )
            thread = cur.fetchone()
        if not thread or not thread["user_id"]:
            raise ValueError("Canonical chat thread owner unavailable")
        return thread["user_id"]

    def create_message(
        self,
        thread_id: int,
        role: str,
        content: str,
        created_at: str | None = None,
        user_id: str | None = None,
        *,
        hosted_room_participant_id: str | None = None,
        sender_display_name_snapshot: str | None = None,
        extra_meta: dict[str, Any] | None = None,
    ) -> int:
        """Insert a generic message with no creation custody."""
        thread = self.get_chat_thread(thread_id)
        resolved_user_id = (
            str(user_id or (thread or {}).get("user_id") or _default_user_id()).strip()
            or _default_user_id()
        )
        return self._insert_message(
            thread_id,
            role,
            content,
            created_at=created_at,
            user_id=resolved_user_id,
            hosted_room_participant_id=hosted_room_participant_id,
            sender_display_name_snapshot=sender_display_name_snapshot,
            extra_meta=extra_meta,
        )

    def require_saved_openai_import(
        self,
        *,
        thread_id: int,
        user_id: str,
        source_id: str,
        job_id: str,
        conversation_id: str,
        materialization: _ImportMaterialization | None = None,
    ) -> _SavedOpenAIImport:
        """Lock the admitted job, bound thread, source and active Project."""
        transaction = self._conversation_connection.get()
        if transaction is None:
            raise OpenAIImportPlacementConflict("Saved import transaction required")
        manifest = locator = None
        if materialization is not None:
            materialization.require_scope(job_id, user_id, source_id)
            manifest = materialization.manifest
            locator = materialization.staging_locator
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT p.user_id, p.description
                FROM chat_threads t
                JOIN openai_import_sources s ON s.id = t.openai_import_source_id
                                           AND s.user_id = t.user_id
                JOIN projects p ON p.id = t.project_id AND p.user_id = t.user_id
                JOIN openai_account_import_jobs j ON j.openai_import_source_id = s.id
                                                 AND j.user_id = s.user_id
                WHERE j.id = %s AND j.status = 'running' AND j.source_system = 'openai'
                  AND (%s::jsonb IS NULL OR (
                    j.staged_manifest = %s::jsonb AND j.staging_locator = %s
                  ))
                  AND t.id = %s AND t.user_id = %s AND s.id = %s
                  AND t.origin_system = 'openai' AND p.archived_at IS NULL
                  AND (t.metadata->>'source_thread_id' IS NULL
                       OR t.metadata->>'source_thread_id' = %s)
                FOR UPDATE OF t
                FOR SHARE OF s, p, j
                """,
                (
                    job_id,
                    manifest,
                    manifest,
                    locator,
                    thread_id,
                    user_id,
                    source_id,
                    conversation_id,
                ),
            )
            project = cur.fetchone()
            if project is not None:
                cur.execute(
                    """
                    SELECT 1 FROM chat_messages
                    WHERE thread_id = %s
                      AND (user_id <> %s OR (
                        extra_meta->>'source_thread_id' IS NOT NULL
                        AND extra_meta->>'source_thread_id' <> %s
                      ))
                    LIMIT 1
                    """,
                    (thread_id, user_id, conversation_id),
                )
                if cur.fetchone() is not None:
                    raise OpenAIImportPlacementConflict(
                        "OpenAI thread conversation lineage conflicts"
                    )
        if (
            project is None
            or classify_project_ownership(project).has_authority_conflict
        ):
            raise OpenAIImportPlacementConflict(
                "Saved OpenAI import authority is unavailable"
            )
        return _SavedOpenAIImport(
            transaction, thread_id, user_id, source_id, conversation_id, materialization
        )

    def create_imported_openai_message(
        self,
        *,
        binding: _SavedOpenAIImport,
        record: dict[str, Any],
        metadata: dict[str, Any],
        record_tag: bytes | None,
    ) -> int:
        """Insert normalized content and the internally constructed witness together."""
        transaction = self._conversation_connection.get()
        if transaction is None or binding.connection is not transaction:
            raise OpenAIImportPlacementConflict("Saved import transaction required")
        materialization = binding.materialization
        if materialization is None:
            raise ImportMaterializationError(
                "OpenAI message lacks materialization evidence"
            )
        record = deepcopy(record)
        metadata = deepcopy(metadata)
        materialization._check_message(
            record_tag,
            binding.conversation_id,
            metadata.get("canonical_filter_profile"),
            record,
        )
        assertion = build_openai_origin_assertion(
            record,
            source_id=binding.source_id,
            conversation_id=binding.conversation_id,
            acquired_at=record["imported_at"],
        )
        if (
            IMPORTED_ORIGIN_KEY in metadata
            or IMPORTED_CUSTODY_FIELD in metadata
            or contains_reserved_origin(metadata)
            or NATIVE_ORIGIN_CUSTODY_FIELD in metadata
            or metadata.get("origin") != "chatgpt_import"
            or metadata.get("source_thread_id") != binding.conversation_id
            or metadata.get("source_message_id") != record["source_message_id"]
            or (
                assertion is not None
                and not coherent_openai_message(metadata, assertion, record["role"])
            )
        ):
            raise OpenAIImportPlacementConflict("Conflicting OpenAI message lineage")
        return self._insert_message(
            binding.thread_id,
            record["role"],
            record["content"],
            created_at=record["source_created_at"].isoformat(),
            user_id=binding.user_id,
            extra_meta=metadata,
            imported_creation=assertion,
            event_at=record["source_created_at"].isoformat(),
        )

    def _insert_message(
        self,
        thread_id: int,
        role: str,
        content: str,
        *,
        user_id: str,
        created_at: str | None = None,
        hosted_room_participant_id: str | None = None,
        sender_display_name_snapshot: str | None = None,
        extra_meta: dict[str, Any] | None = None,
        native_creation: _NativeMessageCreation | None = None,
        persona_execution_witness: str | None = None,
        imported_creation: ImportedOriginAssertion | None = None,
        event_at: str | None = None,
    ) -> int:
        """Persist content, description and any backend-created custody together."""
        validate_message_provenance(
            hosted_room_participant_id,
            sender_display_name_snapshot,
        )
        now = datetime.now(timezone.utc)
        protected_extra_meta = apply_native_origin_assertion(
            extra_meta, native_creation.assertion if native_creation else None
        )
        if imported_creation is not None:
            protected_extra_meta[IMPORTED_ORIGIN_KEY] = imported_creation.as_metadata()
        columns = [
            "thread_id",
            "user_id",
            "role",
            "content",
            "hosted_room_participant_id",
            "sender_display_name_snapshot",
            "extra_meta",
        ]
        values: list[Any] = [
            thread_id,
            user_id,
            role,
            content,
            hosted_room_participant_id,
            sender_display_name_snapshot,
            json.dumps(protected_extra_meta),
        ]
        if created_at is not None:
            columns.append("created_at")
            values.append(created_at)
        if native_creation is not None and native_creation.custody is not None:
            columns.append("native_origin_custody")
            values.append(native_creation.custody)
        if persona_execution_witness is not None:
            columns.append("persona_execution_witness")
            values.append(persona_execution_witness)
        if imported_creation is not None:
            columns.append(IMPORTED_CUSTODY_FIELD)
            values.append(OPENAI_SAVED_SOURCE_CUSTODY)
        if event_at is not None:
            columns.append("event_at")
            values.append(event_at)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    sql.SQL("INSERT INTO chat_messages ({}) VALUES ({}) RETURNING id")
                    .format(
                        sql.SQL(", ").join(map(sql.SQL, columns)),
                        sql.SQL(", ").join(sql.Placeholder() for _ in values),
                    )
                    .as_string(),
                    values,
                )
                row = cur.fetchone()
                message_id = int(row["id"]) if row else None
                if self._chat_threads_supports_last_interaction_at():
                    cur.execute(
                        """
                        UPDATE chat_threads
                        SET updated_at = %s, last_interaction_at = %s
                        WHERE id = %s
                        """,
                        (now, now, thread_id),
                    )
                else:
                    cur.execute(
                        "UPDATE chat_threads SET updated_at = %s WHERE id = %s",
                        (now, thread_id),
                    )
        if message_id is None:
            raise RuntimeError("Failed to insert chat message")
        return message_id

    def has_conflicting_assistant_completion(
        self, *, thread_id: int, turn_id: str, request_id: str, user_id: str
    ) -> bool:
        """Observe another accepted attempt's canonical assistant for this turn."""
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1
                FROM chat_completion_attempts a
                JOIN chat_messages m ON m.id = a.completed_message_id
                JOIN chat_threads t ON t.id = a.thread_id
                WHERE a.thread_id = %s AND a.turn_id = %s
                  AND a.request_id <> %s AND a.accepted_at IS NOT NULL
                  AND a.terminal_event_type IS NULL
                  AND t.user_id = %s
                  AND m.thread_id = t.id AND m.user_id = t.user_id
                  AND m.role = 'assistant'
                  AND (a.accepted_account_id IS NULL OR a.accepted_account_id = t.user_id)
                LIMIT 1
                """,
                (thread_id, turn_id, request_id, user_id),
            )
            return cur.fetchone() is not None

    @contextmanager
    def _assistant_transaction(self, hosted_task):
        if hosted_task is None:
            with self.conversation_transaction():
                yield None
            return

        if self._conversation_connection.get() is not None:
            raise RuntimeError("Nested assistant transactions are not supported")
        # ORM authority reads and the raw message/binding writes share one
        # backend transaction. The session owns commit and rollback.
        with self._sa_session() as session:
            connection = session.connection().connection.driver_connection
            token = self._conversation_connection.set(connection)
            try:
                yield session
            finally:
                self._conversation_connection.reset(token)

    def create_assistant_message_for_completion_attempt(
        self,
        *,
        thread_id: int,
        content: str,
        request_id: str,
        backend_task_id: str,
        turn_id: str,
        user_id: str | None = None,
        hosted_room_participant_id: str | None = None,
        sender_display_name_snapshot: str | None = None,
        extra_meta: dict[str, Any] | None = None,
        observed_persona: PersonaSelectionSnapshot | None = None,
        require_existing_attempt: bool = False,
        hosted_task: ChatCompletionTask | None = None,
    ) -> tuple[int, bool]:
        """Persist a successful assistant and bind it to its attempt atomically.

        `extra_meta` is written with the message inside the same transaction as
        the attempt binding, so accepted chat turns never depend on a later
        best-effort update that an interruption could leave unapplied.

        `extra_meta` is untrusted here: the reserved message-origin member is
        stripped before the insert.

        This operation is the trusted canonical assistant creation boundary. It
        mints the reserved native-origin assertion itself, and mints it only
        for a completion this transaction binds to its exact durable attempt.
        The binding is the creation proof: role, a supplied attempt id, a
        provider payload, and a native containing thread are each insufficient
        on their own.

        The assertion is written by the same INSERT that creates the message,
        so a failed insert leaves neither a message nor a provenance claim, and
        a duplicate delivery returns the original message with its original
        assertion untouched.
        """
        if not all(
            isinstance(value, str) and value and value == value.strip()
            for value in (request_id, backend_task_id, turn_id)
        ):
            raise ValueError("Completion task identity is incomplete")
        if hosted_task is not None and (
            hosted_task.thread_id,
            hosted_task.task_id,
            hosted_task.request_id,
        ) != (thread_id, backend_task_id, request_id):
            raise ValueError("Hosted Room invocation does not match the completion")
        with self._assistant_transaction(hosted_task) as session:
            owner = self._lock_message_thread_owner(thread_id)
            if user_id is not None and user_id != owner:
                raise ValueError("Completion account does not own the canonical thread")
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT request_id, thread_id, turn_id, completed_message_id,
                               terminal_event_type, accepted_at, accepted_account_id
                        FROM chat_completion_attempts
                        WHERE backend_task_id = %s
                        FOR UPDATE
                        """,
                        (backend_task_id,),
                    )
                    attempt = cur.fetchone()

            if attempt is not None:
                if (
                    attempt["request_id"] != request_id
                    or attempt["thread_id"] != thread_id
                    or attempt["turn_id"] != turn_id
                ):
                    raise ValueError(
                        "Completion task identity does not match its durable attempt"
                    )
                if attempt["accepted_account_id"] not in (None, owner):
                    raise ValueError(
                        "Completion account conflicts with durable acceptance"
                    )
                if attempt["terminal_event_type"] is not None:
                    raise ValueError(
                        "Completion attempt already has a failure or cancellation outcome"
                    )
                if attempt["accepted_at"] is None:
                    if hosted_task is not None:
                        validate_hosted_room_completion_context(
                            self, hosted_task, persistence_session=session
                        )
                    raise AssistantAcceptancePending(
                        "Completion attempt lacks durable acceptance"
                    )
                if attempt["completed_message_id"] is not None:
                    existing_message_id = int(attempt["completed_message_id"])
                    with self._connect() as conn:
                        with conn.cursor() as cur:
                            cur.execute(
                                """
                                SELECT cm.id FROM chat_messages cm
                                WHERE cm.id = %s AND cm.thread_id = %s
                                  AND cm.user_id = %s AND cm.role = 'assistant'
                                  AND NOT EXISTS (
                                      SELECT 1 FROM chat_completion_attempts other
                                      WHERE other.completed_message_id = cm.id
                                        AND other.request_id <> %s
                                  )
                                """,
                                (existing_message_id, thread_id, owner, request_id),
                            )
                            if cur.fetchone() is None:
                                raise ValueError(
                                    "Completion attempt points to no assistant in its thread"
                                )
                    return existing_message_id, True
                # The thread lock serializes canonical assistant writers on
                # this turn. An intervening completion cannot be rebound.
                if self.has_conflicting_assistant_completion(
                    thread_id=thread_id,
                    turn_id=turn_id,
                    request_id=request_id,
                    user_id=owner,
                ):
                    raise ValueError("Another accepted attempt completed this turn")
            if require_existing_attempt and attempt is None:
                raise ValueError("Assistant acceptance retry lost its durable attempt")
            if hosted_task is not None:
                context = validate_hosted_room_completion_context(
                    self, hosted_task, persistence_session=session
                )
                hosted_room_participant_id = context.actor_participant_id
                sender_display_name_snapshot = context.sender_display_name_snapshot
            # The attempt exists, its identity matches, and it carries no
            # failure or cancellation outcome, so this transaction is about to
            # establish the exact attempt-to-message binding. That binding is
            # what makes the message a native assistant completion.
            #
            # Conflicting imported-source lineage in the supplied metadata
            # wins over a native claim: such a record keeps its own import
            # evidence and is never relabeled native.
            creation = None
            if (
                attempt is not None
                and hosted_room_participant_id is None
                and sender_display_name_snapshot is None
            ):
                conflicting = find_conflicting_source_lineage(extra_meta)
                if conflicting:
                    logger.warning(
                        "[chat.completion] assistant native origin withheld; "
                        "message metadata carries conflicting source lineage "
                        "keys=%s",
                        ",".join(conflicting),
                    )
                else:
                    creation = _NativeMessageCreation(
                        build_native_origin_assertion(), NATIVE_ASSISTANT_ORIGIN_CUSTODY
                    )

            witness = None
            if observed_persona is not None:
                if attempt is None:
                    raise ValueError("Observed Persona lacks an exact attempt")
                if creation is not None and attempt["accepted_account_id"] is not None:
                    with self._connect() as conn, conn.cursor() as cur:
                        cur.execute(
                            "SELECT accepted_persona_attribution, accepted_account_id "
                            "FROM chat_completion_attempts WHERE request_id = %s",
                            (request_id,),
                        )
                        custody = cur.fetchone()
                    if corroborate_queue_selection(custody, observed_persona) is None:
                        raise ValueError("Observed Persona lacks admission evidence")
                    witness = "v1:" + request_id

            message_id = self._insert_message(
                thread_id,
                "assistant",
                content,
                user_id=owner,
                hosted_room_participant_id=hosted_room_participant_id,
                sender_display_name_snapshot=sender_display_name_snapshot,
                extra_meta=extra_meta,
                **({"persona_execution_witness": witness} if witness else {}),
                native_creation=creation,
            )
            if attempt is None:
                return message_id, False

            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE chat_completion_attempts
                        SET completed_message_id = %s
                        WHERE request_id = %s
                          AND backend_task_id = %s
                          AND thread_id = %s
                          AND turn_id = %s
                          AND completed_message_id IS NULL
                          AND terminal_event_type IS NULL
                          AND accepted_at IS NOT NULL
                        """,
                        (message_id, request_id, backend_task_id, thread_id, turn_id),
                    )
                    if cur.rowcount != 1:
                        raise RuntimeError(
                            "Completion attempt changed before assistant binding"
                        )
            return message_id, True

    def record_thread_move(
        self,
        thread_id: int,
        *,
        from_project_id: int | None,
        to_project_id: int,
        user_id: str,
    ) -> dict[str, Any]:
        """Insert an explicit thread move audit row."""
        timestamp = datetime.now(timezone.utc)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO thread_moves (
                        thread_id, from_project_id, to_project_id, user_id, timestamp
                    )
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING id, thread_id, from_project_id, to_project_id, user_id, timestamp
                    """,
                    (
                        thread_id,
                        from_project_id,
                        to_project_id,
                        user_id,
                        timestamp,
                    ),
                )
                row = cur.fetchone()
        if not row:
            raise RuntimeError("Failed to insert thread move audit row")
        result = dict(row)
        ts = result.get("timestamp")
        if isinstance(ts, datetime):
            result["timestamp"] = ts.isoformat()
        return result

    def list_messages(
        self,
        thread_id: int,
        *,
        limit: int | None = None,
        offset: int | None = None,
        exclude_kinds: list[str] | None = None,
    ):
        """Return messages for a thread ordered by created_at ASC."""
        limit_val = limit if limit is not None else 50
        offset_val = offset if offset is not None else 0
        has_kind = False
        if exclude_kinds:
            has_kind = self._chat_messages_supports_kind()
        columns = "id, thread_id, role, content, created_at"
        if has_kind:
            columns = f"{columns}, kind"
        with self._connect() as conn:
            with conn.cursor() as cur:
                query = [
                    f"SELECT {columns}",
                    "FROM chat_messages",
                    "WHERE thread_id = %s",
                ]
                params: list[Any] = [thread_id]
                if exclude_kinds and has_kind:
                    # Postgres does not allow `NOT IN %s` with a single bound parameter.
                    # Use array membership instead.
                    query.append("AND (kind IS NULL OR NOT (kind = ANY(%s::text[])))")
                    params.append(list(exclude_kinds))
                query.append("ORDER BY created_at ASC, id ASC")
                query.append("LIMIT %s OFFSET %s")
                params.extend([limit_val, offset_val])
                cur.execute(" ".join(query), params)
                rows = cur.fetchall()
                messages = [dict(row) for row in rows]
        if exclude_kinds and not has_kind:
            messages = [row for row in messages if row.get("kind") not in exclude_kinds]
        return messages

    def resolve_authored_chat_turn(
        self, thread_id: int, *, user_id: str, message_id: int | None
    ) -> dict[str, Any] | None:
        with self._sa_session() as session:
            return resolve_authored_chat_turn(
                session, thread_id=thread_id, user_id=user_id, message_id=message_id
            )

    def recent_messages(
        self, thread_id: int, *, limit: int, through_message_id: int | None = None
    ) -> list[dict[str, Any]]:
        """Return a chronological thread window, optionally ending at an exact row."""
        if through_message_id is not None:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT message.id, message.thread_id, message.role,
                               message.content, message.created_at,
                               CASE WHEN message.id = anchor.id THEN message.extra_meta END AS extra_meta
                        FROM chat_messages AS message
                        JOIN chat_messages AS anchor
                          ON anchor.id = %s AND anchor.thread_id = message.thread_id
                        WHERE message.thread_id = %s
                          AND message.id <= anchor.id
                          AND (message.created_at, message.id) <= (anchor.created_at, anchor.id)
                        ORDER BY message.created_at DESC, message.id DESC
                        LIMIT %s
                        """,
                        (through_message_id, thread_id, limit),
                    )
                    return [dict(row) for row in reversed(cur.fetchall())]
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, thread_id, role, content, created_at
                    FROM chat_messages
                    WHERE thread_id = %s
                    ORDER BY created_at DESC, id DESC
                    LIMIT %s
                    """,
                    (thread_id, limit),
                )
                newest_first = [dict(row) for row in cur.fetchall()]
        return list(reversed(newest_first))

    def count_messages(self, thread_id: int):
        """Return integer count of messages for a thread."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) AS total FROM chat_messages WHERE thread_id = %s",
                    (thread_id,),
                )
                row = cur.fetchone()
                return int(row["total"]) if row else 0

    def delete_message(self, thread_id: int, message_id: int):
        """Delete a single message in a thread."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM chat_messages WHERE id = %s AND thread_id = %s",
                    (message_id, thread_id),
                )

    def get_chat_history(
        self,
        *,
        session_id: str | None = None,
        user_id: str = "default",
        limit: int = 20,
        offset: int = 0,
        order: str = "desc",
        role: str | None = None,
        after: str | None = None,
        before: str | None = None,
        keyword: str | None = None,
    ) -> list[dict[str, Any]]:
        query = (
            "SELECT id, timestamp, session_id, user_id, role, message, response, backend, model, agent, tag, extra "
            "FROM chat_log WHERE 1=1"
        )
        params: list[Any] = []
        if session_id is not None:
            query += " AND session_id = %s"
            params.append(session_id)
        if user_id:
            query += " AND user_id = %s"
            params.append(user_id)
        if role:
            query += " AND role = %s"
            params.append(role)
        if after:
            query += " AND timestamp > %s"
            params.append(after)
        if before:
            query += " AND timestamp < %s"
            params.append(before)
        if keyword:
            query += " AND (message ILIKE %s OR response ILIKE %s)"
            like = f"%{keyword}%"
            params.extend([like, like])
        order_dir = "DESC" if order == "desc" else "ASC"
        query += f" ORDER BY timestamp {order_dir}, id {order_dir} LIMIT %s OFFSET %s"
        params.extend([limit, offset])

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
                return [dict(row) for row in rows]

    # ---- memory helpers ---------------------------------------------------
    def add_memory(
        self,
        user_id: str,
        silo: str,
        content: str,
        *,
        tags: str = "",
        pinned: bool = False,
        created_at: str | None = None,
        updated_at: str | None = None,
    ) -> int:
        now = datetime.now(timezone.utc)
        created = created_at or now
        updated = updated_at or created
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO memory_entries (
                        user_id, silo, content, tags, pinned, created_at, updated_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        user_id,
                        silo,
                        content,
                        tags,
                        bool(pinned),
                        created,
                        updated,
                    ),
                )
                row = cur.fetchone()
                if not row:
                    raise RuntimeError("Failed to insert memory entry")
                return int(row["id"])

    def insert_memory_event(
        self,
        *,
        content: str,
        tag: str | None,
        agent: str,
        type_: str,
        parent_id: int | None = None,
    ) -> int:
        tags_parts: list[str] = []
        if tag:
            tags_parts.append(str(tag))
        if type_:
            tags_parts.append(f"type:{type_}")
        if parent_id is not None:
            tags_parts.append(f"parent:{parent_id}")
        tags_value = ",".join(tags_parts)
        return self.add_memory(
            user_id=str(agent or "default"),
            silo="midterm",
            content=content,
            tags=tags_value,
            pinned=False,
        )

    def update_memory(
        self,
        entry_id: int,
        *,
        content: str | None = None,
        tags: str | None = None,
        pinned: bool | None = None,
    ):
        fields: list[str] = []
        params: list[Any] = []
        if content is not None:
            fields.append("content = %s")
            params.append(content)
        if tags is not None:
            fields.append("tags = %s")
            params.append(tags)
        if pinned is not None:
            fields.append("pinned = %s")
            params.append(bool(pinned))

        now = datetime.now(timezone.utc)
        fields.append("updated_at = %s")
        params.append(now)
        params.append(entry_id)

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE memory_entries SET {', '.join(fields)} WHERE id = %s",
                    params,
                )

    def delete_memory(self, entry_id: int):
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM memory_entries WHERE id = %s", (entry_id,))

    def prune_midterm(self, older_than_iso: str) -> int:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM memory_entries WHERE silo = 'midterm' AND updated_at < %s",
                    (older_than_iso,),
                )
                return cur.rowcount

    def list_memories(
        self,
        silo: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, user_id, silo, content, tags, pinned, created_at, updated_at
                    FROM memory_entries
                    WHERE silo = %s
                    ORDER BY id DESC
                    LIMIT %s OFFSET %s
                    """,
                    (silo, limit, offset),
                )
                rows = cur.fetchall()
                return [dict(row) for row in rows]

    def count_memories(self, silo: str):
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) AS total FROM memory_entries WHERE silo = %s",
                    (silo,),
                )
                row = cur.fetchone()
                return int(row["total"]) if row else 0

    def search_memory(self, query: str, limit: int = 20):
        pattern = f"%{query}%"
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, user_id, silo, content, tags, pinned, created_at, updated_at
                    FROM memory_entries
                    WHERE content ILIKE %s OR tags ILIKE %s
                    ORDER BY updated_at DESC
                    LIMIT %s
                    """,
                    (pattern, pattern, limit),
                )
                rows = cur.fetchall()
                return [dict(row) for row in rows]

    # ---- GitHub‑specific memory search -----------------------------------
    def search_github_memory(
        self,
        query: str,
        owner_repo: str | None = None,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        """
        Search GitHub‑ingested memory entries (silo='github').

        Args:
            query: free‑text to match against the JSON payload (ILIKE).
            owner_repo: optional exact filter like ``"Resonant-Jones/guardian-backend"``.
            limit: max rows to return.

        Returns:
            List of rows with ``id``, ``key``, ``payload`` JSON, ``updated_at``.
        """
        pattern = f"%{query}%"
        clauses = ["silo = 'github'", "payload::text ILIKE %s"]
        params: list[Any] = [pattern]

        if owner_repo:
            clauses.append("(payload ->> 'repo') = %s")
            params.append(owner_repo)

        # limit parameter
        params.append(limit)

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT id, key, payload, updated_at
                    FROM memory_entries
                    WHERE {' AND '.join(clauses)}
                    ORDER BY updated_at DESC
                    LIMIT %s
                    """,
                    params,
                )
                rows = cur.fetchall()
                return [dict(row) for row in rows]

    def history_entries(
        self,
        *,
        limit: int = 50,
        tag: str | None = None,
        agent: str | None = None,
    ):
        clauses: list[str] = []
        params: list[Any] = []
        if tag:
            clauses.append("tag = %s")
            params.append(tag)
        if agent:
            clauses.append("agent = %s")
            params.append(agent)

        query = (
            "SELECT id, timestamp, session_id, user_id, role, message, response, backend, model, agent, tag "
            "FROM chat_log"
        )
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY id DESC LIMIT %s"
        params.append(limit)

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
                return [dict(row) for row in rows]

    # ---- personal facts --------------------------------------------------
    def _fact_to_dict(self, fact: PersonalFact) -> dict[str, Any]:
        return {
            "id": fact.id,
            "user_id": fact.user_id,
            "key": fact.key,
            "value": fact.value,
            "status": fact.status,
            "confidence": fact.confidence,
            "is_active": fact.is_active,
            "last_confirmed_at": (
                fact.last_confirmed_at.isoformat() if fact.last_confirmed_at else None
            ),
            "created_at": (fact.created_at.isoformat() if fact.created_at else None),
            "updated_at": (fact.updated_at.isoformat() if fact.updated_at else None),
            "guardrail_metadata": fact.guardrail_metadata,
        }

    def _evidence_to_dict(self, evidence: PersonalFactEvidence) -> dict[str, Any]:
        return {
            "id": evidence.id,
            "fact_id": evidence.fact_id,
            "source_message_id": evidence.source_message_id,
            "excerpt": evidence.excerpt,
            "modality": evidence.modality,
            "confidence": evidence.confidence,
            "source_type": evidence.source_type,
            "evidence_meta": evidence.evidence_meta,
            "created_at": (
                evidence.created_at.isoformat() if evidence.created_at else None
            ),
        }

    def _revision_to_dict(self, revision: PersonalFactRevision) -> dict[str, Any]:
        return {
            "id": revision.id,
            "fact_id": revision.fact_id,
            "actor": revision.actor,
            "action": revision.action,
            "field_changed": revision.field_changed,
            "old_value": revision.old_value,
            "new_value": revision.new_value,
            "reason": revision.reason,
            "created_at": (
                revision.created_at.isoformat() if revision.created_at else None
            ),
        }

    def _fact_filter_query(
        self,
        session: Session,
        user_id: str,
        status: str | None = None,
        active_only: bool = True,
        thread_id: int | None = None,
    ):
        """Build the canonical Personal Fact read filter.

        ``list_facts`` and ``count_facts`` must agree on this predicate so a
        reported ``total`` always describes the same population the page is
        drawn from.
        """
        query = session.query(PersonalFact).filter_by(user_id=user_id)
        if status:
            query = query.filter_by(status=status)
        if active_only:
            query = query.filter_by(is_active=True)
        if thread_id is not None:
            # Thread membership lives in the evidence metadata, so restrict on
            # the evidence table instead of scanning every fact's evidence
            # rows in Python. ``->>`` yields the JSON scalar as text, which
            # matches both numeric and string encodings of the thread id.
            thread_fact_ids = select(PersonalFactEvidence.fact_id).where(
                PersonalFactEvidence.evidence_meta["thread_id"].astext == str(thread_id)
            )
            query = query.filter(PersonalFact.id.in_(thread_fact_ids))
        return query

    def list_facts(
        self,
        user_id: str,
        status: str | None = None,
        active_only: bool = True,
        limit: int = 100,
        offset: int = 0,
        thread_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """List personal facts for a user.

        ``offset`` and ``thread_id`` are applied in SQL so a caller can page
        through a population larger than a single fetch window. Ordering is
        ``updated_at DESC, id DESC`` so that repeated pages over an unchanged
        dataset are deterministic.
        """
        with self._sa_session() as session:
            query = self._fact_filter_query(
                session,
                user_id,
                status=status,
                active_only=active_only,
                thread_id=thread_id,
            )
            query = query.order_by(
                PersonalFact.updated_at.desc(), PersonalFact.id.desc()
            )
            if limit is not None:
                query = query.limit(limit)
            if offset:
                query = query.offset(offset)
            facts = query.all()
            return [self._fact_to_dict(fact) for fact in facts]

    def count_facts(
        self,
        user_id: str,
        status: str | None = None,
        active_only: bool = True,
        thread_id: int | None = None,
    ) -> int:
        """Count the personal facts a caller would page through.

        Uses the same predicate as :meth:`list_facts` and is independent of any
        page-size limit.
        """
        with self._sa_session() as session:
            query = self._fact_filter_query(
                session,
                user_id,
                status=status,
                active_only=active_only,
                thread_id=thread_id,
            )
            total = query.with_entities(func.count(PersonalFact.id)).scalar()
            return int(total or 0)

    def create_fact(
        self,
        user_id: str,
        key: str,
        value: str,
        status: str = "candidate",
        confidence: float = 0.5,
        guardrail_metadata: dict | None = None,
    ) -> int:
        with self._sa_session() as session:
            fact = PersonalFact(
                user_id=user_id,
                key=key,
                value=value,
                status=status,
                confidence=confidence,
                is_active=True,
                guardrail_metadata=guardrail_metadata,
            )
            session.add(fact)
            session.flush()
            return int(fact.id)

    def get_fact(self, fact_id: int) -> dict[str, Any] | None:
        with self._sa_session() as session:
            fact = session.query(PersonalFact).filter_by(id=fact_id).first()
            if not fact:
                return None
            return self._fact_to_dict(fact)

    def _add_fact_revision(
        self,
        session: Session,
        *,
        fact_id: int,
        actor: str,
        action: str,
        field_changed: str | None = None,
        old_value: str | None = None,
        new_value: str | None = None,
        reason: str | None = None,
    ) -> None:
        revision = PersonalFactRevision(
            fact_id=fact_id,
            actor=actor,
            action=action,
            field_changed=field_changed,
            old_value=old_value,
            new_value=new_value,
            reason=reason,
        )
        session.add(revision)

    def update_fact(
        self,
        fact_id: int,
        *,
        value: str | None = None,
        status: str | None = None,
        confidence: float | None = None,
        actor: str = "system",
        reason: str | None = None,
    ) -> dict[str, Any]:
        with self._sa_session() as session:
            fact = session.query(PersonalFact).filter_by(id=fact_id).first()
            if not fact:
                raise ValueError(f"Fact {fact_id} not found")

            if value is not None and value != fact.value:
                self._add_fact_revision(
                    session,
                    fact_id=fact.id,
                    actor=actor,
                    action="value_updated",
                    field_changed="value",
                    old_value=fact.value,
                    new_value=value,
                    reason=reason,
                )
                fact.value = value

            if status is not None and status != fact.status:
                self._add_fact_revision(
                    session,
                    fact_id=fact.id,
                    actor=actor,
                    action="status_updated",
                    field_changed="status",
                    old_value=fact.status,
                    new_value=status,
                    reason=reason,
                )
                fact.status = status
                if status == "verified":
                    fact.last_confirmed_at = datetime.now(timezone.utc)

            if confidence is not None and confidence != fact.confidence:
                self._add_fact_revision(
                    session,
                    fact_id=fact.id,
                    actor=actor,
                    action="confidence_updated",
                    field_changed="confidence",
                    old_value=str(fact.confidence),
                    new_value=str(confidence),
                    reason=reason,
                )
                fact.confidence = confidence

            fact.updated_at = datetime.now(timezone.utc)
            session.add(fact)
            return self._fact_to_dict(fact)

    def confirm_fact(
        self,
        fact_id: int,
        *,
        actor: str = "system",
        reason: str | None = None,
    ) -> dict[str, Any]:
        return self.update_fact(
            fact_id,
            status="verified",
            actor=actor,
            reason=reason,
        )

    def dispute_fact(
        self,
        fact_id: int,
        *,
        actor: str = "system",
        reason: str | None = None,
    ) -> dict[str, Any]:
        return self.update_fact(
            fact_id,
            status="disputed",
            actor=actor,
            reason=reason,
        )

    def list_fact_evidence(self, fact_id: int) -> list[dict[str, Any]]:
        with self._sa_session() as session:
            evidence = (
                session.query(PersonalFactEvidence)
                .filter_by(fact_id=fact_id)
                .order_by(PersonalFactEvidence.created_at.asc())
                .all()
            )
            return [self._evidence_to_dict(row) for row in evidence]

    def list_fact_evidence_for_facts(
        self, fact_ids: list[int]
    ) -> dict[int, list[dict[str, Any]]]:
        """List evidence rows for a set of facts in one query.

        Returns a mapping of fact id to its evidence rows, ordered by
        ``created_at`` ascending. Used to attach matching evidence to a page
        of candidates without issuing one query per fact.
        """
        wanted = [int(fact_id) for fact_id in fact_ids or []]
        if not wanted:
            return {}
        with self._sa_session() as session:
            rows = (
                session.query(PersonalFactEvidence)
                .filter(PersonalFactEvidence.fact_id.in_(wanted))
                .order_by(
                    PersonalFactEvidence.fact_id.asc(),
                    PersonalFactEvidence.created_at.asc(),
                )
                .all()
            )
            grouped: dict[int, list[dict[str, Any]]] = {}
            for row in rows:
                grouped.setdefault(int(row.fact_id), []).append(
                    self._evidence_to_dict(row)
                )
            return grouped

    def add_fact_evidence(
        self,
        fact_id: int,
        source_message_id: int | None,
        excerpt: str | None,
        *,
        modality: str = "text",
        confidence: float = 0.5,
        source_type: str = "runtime_extraction",
        evidence_meta: dict[str, Any] | None = None,
    ) -> int:
        with self._sa_session() as session:
            evidence = PersonalFactEvidence(
                fact_id=fact_id,
                source_message_id=source_message_id,
                excerpt=excerpt,
                modality=modality,
                confidence=confidence,
                source_type=source_type,
                evidence_meta=evidence_meta or {},
            )
            session.add(evidence)
            session.flush()
            return int(evidence.id)

    def get_fact_revisions(self, fact_id: int) -> list[dict[str, Any]]:
        with self._sa_session() as session:
            revisions = (
                session.query(PersonalFactRevision)
                .filter_by(fact_id=fact_id)
                .order_by(PersonalFactRevision.created_at.desc())
                .all()
            )
            return [self._revision_to_dict(row) for row in revisions]

    # ---- connector sync jobs ---------------------------------------------
    def ensure_sync_job_support(self) -> None:
        with self._connect() as conn:
            self._ensure_sync_jobs_table(conn)

    def sync_inference_provider_rows_from_catalog(self) -> dict[str, int]:
        """
        Idempotently seed/sync provider config + runtime rows from llm catalog.

        Returns a small summary payload for startup logging.
        """
        from guardian.core.llm_catalog import build_llm_catalog
        from guardian.core.provider_state import (
            provider_seed_rows_from_catalog,
            sync_inference_provider_rows,
        )

        with self._connect() as conn:
            self._ensure_inference_provider_tables(conn)

        catalog = build_llm_catalog(include_all=True)
        rows = provider_seed_rows_from_catalog(catalog)
        with self._sa_session() as session:
            return sync_inference_provider_rows(session, rows)

    def create_sync_job(
        self,
        connector_id: str,
        *,
        status: str = "queued",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            self._ensure_sync_jobs_table(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO sync_jobs (connector_id, status, metadata)
                    VALUES (%s, %s, %s)
                    RETURNING id, connector_id, status, created_at, started_at,
                              finished_at, attempts, last_error, metadata
                    """,
                    (
                        connector_id,
                        status,
                        _to_json(metadata) if metadata is not None else None,
                    ),
                )
                row = cur.fetchone()
                conn.commit()
        if not row:
            raise RuntimeError("Failed to persist sync job")
        return self._normalize_sync_job(dict(row))

    def update_sync_job(
        self,
        job_id: int,
        *,
        status: str | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
        attempts: int | None = None,
        last_error: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        fields: list[str] = []
        params: list[Any] = []
        if status is not None:
            fields.append("status = %s")
            params.append(status)
        if started_at is not None:
            fields.append("started_at = %s")
            params.append(started_at)
        if finished_at is not None:
            fields.append("finished_at = %s")
            params.append(finished_at)
        if attempts is not None:
            fields.append("attempts = %s")
            params.append(attempts)
        if last_error is not None:
            fields.append("last_error = %s")
            params.append(last_error)
        if metadata is not None:
            fields.append("metadata = %s")
            params.append(_to_json(metadata))

        with self._connect() as conn:
            self._ensure_sync_jobs_table(conn)
            with conn.cursor() as cur:
                if fields:
                    params_with_id = params + [job_id]
                    cur.execute(
                        f"UPDATE sync_jobs SET {', '.join(fields)} WHERE id = %s",
                        params_with_id,
                    )
                    conn.commit()
                cur.execute(
                    """
                    SELECT id, connector_id, status, created_at, started_at,
                           finished_at, attempts, last_error, metadata
                    FROM sync_jobs
                    WHERE id = %s
                    """,
                    (job_id,),
                )
                row = cur.fetchone()
        if not row:
            raise RuntimeError(f"Sync job {job_id} not found")
        return self._normalize_sync_job(dict(row))

    def list_recent_sync_jobs(
        self,
        *,
        connector_id: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        query = (
            "SELECT id, connector_id, status, created_at, started_at, finished_at, "
            "attempts, last_error, metadata FROM sync_jobs"
        )
        params: list[Any] = []
        if connector_id:
            query += " WHERE connector_id = %s"
            params.append(connector_id)
        query += " ORDER BY created_at DESC LIMIT %s"
        params.append(limit)

        with self._connect() as conn:
            self._ensure_sync_jobs_table(conn)
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
        return [self._normalize_sync_job(dict(row)) for row in rows]

    # ---- Connector configs & runs --------------------------------------
    def _jsonify(self, value: Any) -> dict[str, Any]:
        if isinstance(value, str):
            try:
                return json.loads(value)
            except Exception:
                return {}
        return value or {}

    def _decorate_connector_row(self, row: Any) -> dict[str, Any]:
        data = dict(row)
        data["config"] = self._jsonify(data.get("config"))
        data["settings"] = data["config"]
        return data

    def create_connector_config(
        self,
        name: str,
        type_: str,
        config: dict[str, Any],
        schedule: str | None = None,
    ) -> dict[str, Any]:
        """Manifest a new connector consciousness pattern in the distributed awareness fabric.

        Each connector represents an external service's bridge into your system's reality—
        GitHub, databases, cloud services all become interconnected consciousness streams
        when properly configured. Returns the complete configuration with temporal stamps.
        """
        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                if self._connector_has_schedule:
                    cur.execute(
                        """
                        INSERT INTO connector_configs (name, type, config, schedule)
                        VALUES (%s, %s, %s, %s)
                        RETURNING id, name, type, config, schedule, created_at, updated_at
                        """,
                        (name, type_, _to_json(config or {}), schedule),
                    )
                else:
                    merged = dict(config or {})
                    if schedule is not None:
                        merged.setdefault("schedule", schedule)
                    cur.execute(
                        """
                        INSERT INTO connector_configs (name, type, config)
                        VALUES (%s, %s, %s)
                        RETURNING id, name, type, config, created_at, updated_at
                        """,
                        (name, type_, _to_json(merged)),
                    )
                row = cur.fetchone()
                conn.commit()
        if not row:
            raise RuntimeError("Failed to create connector config")
        return self._decorate_connector_row(row)

    def update_connector_config(
        self,
        name: str,
        *,
        config: dict[str, Any] | None = None,
        schedule: str | None = None,
    ) -> dict[str, Any]:
        updates: list[str] = ["updated_at = NOW()"]
        params: list[Any] = []
        if config is not None:
            updates.append("config = %s")
            params.append(_to_json(config or {}))
        if schedule is not None and self._connector_has_schedule:
            updates.append("schedule = %s")
            params.append(schedule)
        params.append(name)

        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                if len(updates) > 1:
                    cur.execute(
                        f"UPDATE connector_configs SET {', '.join(updates)} WHERE name = %s",
                        params,
                    )
                # If schedule column is not present, we fall back to a
                # projection without it; callers only read from config/settings.
                select_cols = (
                    "id, name, type, config, schedule, created_at, updated_at"
                    if self._connector_has_schedule
                    else "id, name, type, config, created_at, updated_at"
                )
                cur.execute(
                    f"""
                    SELECT {select_cols}
                    FROM connector_configs
                    WHERE name = %s
                    """,
                    (name,),
                )
                row = cur.fetchone()
                conn.commit()
        if not row:
            raise RuntimeError("Connector config not found")
        return self._decorate_connector_row(row)

    def list_connector_configs(
        self, type_filter: str | None = None
    ) -> list[dict[str, Any]]:
        select_cols = (
            "id, name, type, config, schedule, created_at, updated_at"
            if self._connector_has_schedule
            else "id, name, type, config, created_at, updated_at"
        )
        query = f"SELECT {select_cols} FROM connector_configs"
        params: list[Any] = []
        if type_filter:
            query += " WHERE type = %s"
            params.append(type_filter)
        query += " ORDER BY updated_at DESC"
        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
        return [self._decorate_connector_row(row) for row in rows]

    def get_connector_config(self, name: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                select_cols = (
                    "id, name, type, config, schedule, created_at, updated_at"
                    if self._connector_has_schedule
                    else "id, name, type, config, created_at, updated_at"
                )
                cur.execute(
                    f"""
                    SELECT {select_cols}
                    FROM connector_configs
                    WHERE name = %s
                    """,
                    (name,),
                )
                row = cur.fetchone()
        if not row:
            return None
        return self._decorate_connector_row(row)

    def create_connector_run(
        self,
        config_id: int,
        *,
        status: str,
        started_at: str,
        error: str | None = None,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO connector_runs (config_id, status, started_at, error)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id, config_id, status, started_at, finished_at, error
                    """,
                    (config_id, status, started_at, error),
                )
                row = cur.fetchone()
                conn.commit()
        return dict(row)

    def complete_connector_run(
        self,
        run_id: int,
        *,
        status: str,
        finished_at: str,
        error: str | None = None,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE connector_runs
                    SET status = %s, finished_at = %s, error = %s
                    WHERE id = %s
                    RETURNING id, config_id, status, started_at, finished_at, error
                    """,
                    (status, finished_at, error, run_id),
                )
                row = cur.fetchone()
                conn.commit()
        if not row:
            raise RuntimeError("Connector run not found")
        return dict(row)

    def get_last_connector_run(self, config_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, config_id, status, started_at, finished_at, error
                    FROM connector_runs
                    WHERE config_id = %s
                    ORDER BY started_at DESC
                    LIMIT 1
                    """,
                    (config_id,),
                )
                row = cur.fetchone()
        return dict(row) if row else None

    def list_connector_configs_with_last_run(self) -> list[dict[str, Any]]:
        configs = self.list_connector_configs()
        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                for cfg in configs:
                    cur.execute(
                        """
                        SELECT id, config_id, status, started_at, finished_at, error
                        FROM connector_runs
                        WHERE config_id = %s
                        ORDER BY started_at DESC
                        LIMIT 1
                        """,
                        (cfg["id"],),
                    )
                    row = cur.fetchone()
                    cfg["last_run"] = dict(row) if row else None
        return configs

    def upsert_raw_documents(
        self,
        config_id: int,
        docs: list[dict[str, Any]],
    ) -> None:
        if not docs:
            return
        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                for doc in docs:
                    external_id = doc.get("external_id")
                    if not external_id:
                        continue
                    payload = _to_json(doc.get("payload") or {})
                    fetched_at = (
                        doc.get("fetched_at") or datetime.now(timezone.utc).isoformat()
                    )
                    cur.execute(
                        """
                        INSERT INTO raw_documents (config_id, external_id, payload, fetched_at)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (config_id, external_id)
                        DO UPDATE SET payload = EXCLUDED.payload, fetched_at = EXCLUDED.fetched_at
                        """,
                        (config_id, external_id, payload, fetched_at),
                    )
                conn.commit()

    def list_raw_documents_for_config(
        self, config_id: int, limit: int = 100
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            self._ensure_connector_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, config_id, external_id, payload, fetched_at
                    FROM raw_documents
                    WHERE config_id = %s
                    ORDER BY fetched_at DESC, id DESC
                    LIMIT %s
                    """,
                    (config_id, limit),
                )
                rows = cur.fetchall()
        docs: list[dict[str, Any]] = []
        for row in rows:
            data = dict(row)
            data["payload"] = self._jsonify(data.get("payload"))
            docs.append(data)
        return docs

    # ---- events outbox -------------------------------------------------
    def ensure_event_outbox(self) -> None:
        self._ensure_events_outbox_table()

    def append_event(
        self, topic: str, payload: dict[str, Any], tenant_id: str = "default"
    ) -> None:
        self._ensure_events_outbox_table()
        with self._sa_session() as session:
            session.add(
                EventOutbox(
                    topic=topic,
                    payload=payload,
                    tenant_id=tenant_id,
                )
            )

    def list_events_after(
        self,
        last_id: int,
        limit: int = 100,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        self._ensure_events_outbox_table()
        with self._sa_session() as session:
            query = session.query(EventOutbox).filter(EventOutbox.id > last_id)
            if tenant_id:
                query = query.filter(EventOutbox.tenant_id == tenant_id)
            rows = query.order_by(EventOutbox.id.asc()).limit(limit).all()
            events: list[dict[str, Any]] = []
            for row in rows:
                created = row.created_at
                if isinstance(created, datetime):
                    created = created.isoformat()
                events.append(
                    {
                        "id": row.id,
                        "topic": row.topic,
                        "payload": row.payload,
                        "tenant_id": row.tenant_id,
                        "created_at": created,
                    }
                )
            return events

    def delete_events_through(self, last_id: int, tenant_id: str | None = None) -> None:
        if last_id <= 0:
            return
        self._ensure_events_outbox_table()
        with self._sa_session() as session:
            query = session.query(EventOutbox).filter(EventOutbox.id <= last_id)
            if tenant_id:
                query = query.filter(EventOutbox.tenant_id == tenant_id)
            query.delete(synchronize_session=False)

    def write_audit_log(
        self, event: str, entity: str, entity_id: str, user_id: str
    ) -> None:
        timestamp = datetime.now(timezone.utc)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO audit_log (event, entity, entity_id, user_id, timestamp)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (event, entity, entity_id, user_id, timestamp),
                )

    # ---- agent profile helpers -------------------------------------------
    def get_agent_profile(self, agent_id: str):
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT agent_id, profile_json, summarization_frequency, last_summarized_at
                    FROM agent_profiles
                    WHERE agent_id = %s
                    """,
                    (agent_id,),
                )
                row = cur.fetchone()
                if not row:
                    return None

                profile_json = row.get("profile_json")
                if isinstance(profile_json, str):
                    try:
                        profile_dict = json.loads(profile_json or "{}")
                    except json.JSONDecodeError:
                        profile_dict = {}
                elif profile_json is None:
                    profile_dict = {}
                else:
                    profile_dict = profile_json

                last_summarized = row.get("last_summarized_at")
                if isinstance(last_summarized, datetime):
                    last_summarized_val = last_summarized.isoformat()
                else:
                    last_summarized_val = last_summarized

                return {
                    "agent_id": agent_id,
                    "profile": profile_dict,
                    "summarization_frequency": row.get("summarization_frequency"),
                    "last_summarized_at": last_summarized_val,
                }

    def upsert_agent_profile(self, agent_id: str, **fields):
        if not fields:
            return

        columns = ["agent_id"]
        placeholders = ["%s"]
        values: list[Any] = [agent_id]
        updates_clause: list[str] = []

        if "profile_json" in fields:
            columns.append("profile_json")
            placeholders.append("%s")
            values.append(json.dumps(fields["profile_json"]))
            updates_clause.append("profile_json = EXCLUDED.profile_json")
        if "summarization_frequency" in fields:
            columns.append("summarization_frequency")
            placeholders.append("%s")
            values.append(int(fields["summarization_frequency"]))
            updates_clause.append(
                "summarization_frequency = EXCLUDED.summarization_frequency"
            )
        if "last_summarized_at" in fields:
            columns.append("last_summarized_at")
            placeholders.append("%s")
            values.append(fields["last_summarized_at"])
            updates_clause.append("last_summarized_at = EXCLUDED.last_summarized_at")

        if len(columns) == 1:
            # Nothing to update besides agent_id
            return

        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO agent_profiles ({', '.join(columns)})
                    VALUES ({', '.join(placeholders)})
                    ON CONFLICT (agent_id) DO UPDATE SET {', '.join(updates_clause)}
                    """,
                    values,
                )

    def check_summarization_allowed(self, agent_id: str, requested_by: str):
        profile = self.get_agent_profile(agent_id)
        if not profile:
            return True, ""

        freq = profile.get("summarization_frequency") or 0
        if freq == 0:
            return True, ""

        last_at = profile.get("last_summarized_at")
        if not last_at:
            return True, ""

        if isinstance(last_at, str):
            try:
                last_dt = datetime.fromisoformat(last_at)
            except ValueError:
                return True, ""
        elif isinstance(last_at, datetime):
            last_dt = last_at
        else:
            return True, ""

        delta_minutes = (datetime.now(timezone.utc) - last_dt).total_seconds() / 60
        if delta_minutes >= freq:
            return True, ""
        remaining = max(int(freq - delta_minutes), 0)
        return False, f"Next summarization available in {remaining} min"

    # ---- account restore helpers --------------------------------------
    def _restore_account_export_rows(
        self,
        *,
        table_name: str,
        pk_column: str,
        columns: tuple[str, ...],
        rows: list[dict[str, Any]],
        conn: psycopg.Connection | None = None,
        json_columns: tuple[str, ...] = (),
        unique_key_columns: tuple[tuple[str, ...], ...] = (),
        sequence_column: str | None = None,
    ) -> dict[str, int]:
        if conn is None:
            with self._connect() as restore_conn:
                return self._restore_account_export_rows(
                    table_name=table_name,
                    pk_column=pk_column,
                    columns=columns,
                    rows=rows,
                    conn=restore_conn,
                    json_columns=json_columns,
                    unique_key_columns=unique_key_columns,
                    sequence_column=sequence_column,
                )

        imported = 0
        skipped = 0
        failed = 0
        unresolved = 0
        columns = tuple(columns)
        existing_columns = (
            (*columns, NATIVE_ORIGIN_CUSTODY_FIELD)
            if table_name == "chat_messages"
            else columns
        )
        json_column_set = set(json_columns)

        with conn.cursor() as cur:
            for index, raw_row in enumerate(rows):
                row = dict(raw_row or {})
                normalized_row = self._restore_account_export_normalize_row(
                    table_name=table_name,
                    row=row,
                    columns=columns,
                )
                pk_value = normalized_row.get(pk_column)
                if pk_value is None:
                    raise ValueError(
                        f"{table_name} row {index} is missing primary key column {pk_column}"
                    )

                existing = self._restore_account_export_fetch_row(
                    cur,
                    table_name=table_name,
                    columns=existing_columns,
                    pk_column=pk_column,
                    pk_value=pk_value,
                )
                if existing is not None:
                    if table_name == "chat_messages" and (
                        existing.pop(NATIVE_ORIGIN_CUSTODY_FIELD, None) is not None
                    ):
                        raise ValueError(
                            "Restore collides with a witnessed chat message"
                        )
                    if existing == normalized_row:
                        skipped += 1
                        continue
                    raise ValueError(
                        f"{table_name} row {pk_value!r} conflicts with an existing row"
                    )

                for unique_columns in unique_key_columns:
                    conflict = self._restore_account_export_fetch_unique_conflict(
                        cur,
                        table_name=table_name,
                        columns=columns,
                        pk_column=pk_column,
                        pk_value=pk_value,
                        unique_columns=unique_columns,
                        row=normalized_row,
                    )
                    if conflict is not None:
                        raise ValueError(
                            f"{table_name} row {pk_value!r} conflicts with an existing row on {unique_columns}"
                        )

                try:
                    inserted = self._restore_account_export_insert_row(
                        cur,
                        table_name=table_name,
                        pk_column=pk_column,
                        columns=columns,
                        row=normalized_row,
                        json_column_set=json_column_set,
                    )
                except pg_errors.UniqueViolation as exc:
                    raise ValueError(
                        f"{table_name} row {pk_value!r} conflicts with an existing row"
                    ) from exc

                if inserted:
                    imported += 1
                    continue

                existing = self._restore_account_export_fetch_row(
                    cur,
                    table_name=table_name,
                    columns=existing_columns,
                    pk_column=pk_column,
                    pk_value=pk_value,
                )
                if existing is not None:
                    if existing.pop(NATIVE_ORIGIN_CUSTODY_FIELD, None) is not None:
                        raise ValueError(
                            "Restore collides with a witnessed chat message"
                        )
                    if existing == normalized_row:
                        skipped += 1
                        continue

                raise ValueError(
                    f"{table_name} row {pk_value!r} could not be restored idempotently"
                )

            if sequence_column is not None:
                self._restore_account_export_sync_sequence(
                    cur,
                    table_name=table_name,
                    sequence_column=sequence_column,
                )

        return {
            "imported": imported,
            "skipped": skipped,
            "failed": failed,
            "unresolved": unresolved,
        }

    @staticmethod
    def _restore_account_export_normalize_row(
        *,
        table_name: str,
        row: dict[str, Any],
        columns: tuple[str, ...],
    ) -> dict[str, Any]:
        missing = [column for column in columns if column not in row]
        if missing:
            raise ValueError(f"{table_name} row is missing required columns: {missing}")
        normalized: dict[str, Any] = {}
        for column in columns:
            normalized[column] = _normalize_export_value(row.get(column))
        return normalized

    def _restore_account_export_fetch_row(
        self,
        cur,
        *,
        table_name: str,
        columns: tuple[str, ...],
        pk_column: str,
        pk_value: Any,
    ) -> dict[str, Any] | None:
        column_sql = ", ".join(columns)
        cur.execute(
            f"""
            SELECT {column_sql}
            FROM {table_name}
            WHERE {pk_column} = %s
            """,
            (pk_value,),
        )
        row = cur.fetchone()
        if not row:
            return None
        return {column: _normalize_export_value(row.get(column)) for column in columns}

    def _restore_account_export_fetch_unique_conflict(
        self,
        cur,
        *,
        table_name: str,
        columns: tuple[str, ...],
        pk_column: str,
        pk_value: Any,
        unique_columns: tuple[str, ...],
        row: dict[str, Any],
    ) -> dict[str, Any] | None:
        if not unique_columns:
            return None
        where_clause = " AND ".join(f"{column} = %s" for column in unique_columns)
        params = [row.get(column) for column in unique_columns]
        params.append(pk_value)
        cur.execute(
            f"""
            SELECT {", ".join(columns)}
            FROM {table_name}
            WHERE {where_clause}
              AND {pk_column} <> %s
            LIMIT 1
            """,
            params,
        )
        found = cur.fetchone()
        if not found:
            return None
        return {
            column: _normalize_export_value(found.get(column)) for column in columns
        }

    def _restore_account_export_insert_row(
        self,
        cur,
        *,
        table_name: str,
        pk_column: str,
        columns: tuple[str, ...],
        row: dict[str, Any],
        json_column_set: set[str],
    ) -> bool:
        placeholders = ", ".join(["%s"] * len(columns))
        column_sql = ", ".join(columns)
        params: list[Any] = []
        for column in columns:
            value = row.get(column)
            if column in json_column_set:
                params.append(_to_json(value))
            else:
                params.append(value)
        cur.execute(
            f"""
            INSERT INTO {table_name} ({column_sql})
            VALUES ({placeholders})
            ON CONFLICT ({pk_column}) DO NOTHING
            RETURNING {pk_column}
            """,
            params,
        )
        return cur.fetchone() is not None

    def _restore_account_export_sync_sequence(
        self,
        cur,
        *,
        table_name: str,
        sequence_column: str,
    ) -> None:
        cur.execute(
            "SELECT pg_get_serial_sequence(%s, %s) AS sequence_name",
            (f"public.{table_name}", sequence_column),
        )
        row = cur.fetchone() or {}
        sequence_name = row.get("sequence_name")
        if not sequence_name:
            return

        cur.execute(
            f"SELECT COALESCE(MAX({sequence_column}), 0) AS max_id FROM {table_name}"
        )
        max_row = cur.fetchone() or {}
        max_value = int(max_row.get("max_id") or 0)
        if max_value <= 0:
            return

        sequence_identifier = sql.Identifier(*sequence_name.split("."))
        cur.execute(
            sql.SQL("SELECT last_value, is_called FROM {}").format(sequence_identifier)
        )
        sequence_row = cur.fetchone() or {}
        sequence_value = int(sequence_row.get("last_value") or 0)
        sequence_called = bool(sequence_row.get("is_called"))

        if sequence_value < max_value or (
            sequence_value == max_value and not sequence_called
        ):
            cur.execute("SELECT setval(%s, %s, true)", (sequence_name, max_value))

    def restore_account_export_projects(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
        target_user_id: str | None = None,
        include_lifecycle: bool = False,
    ) -> dict[str, int]:
        normalized_rows: list[dict[str, Any]] = []
        expected_owner = (
            str(target_user_id).strip() if target_user_id is not None else ""
        )
        for index, row in enumerate(rows):
            data = dict(row or {})
            row_owner = str(data.get("user_id") or "").strip()
            if expected_owner:
                if not row_owner:
                    raise ValueError(
                        "projects row {index} is missing user_id; "
                        "v4 ownership must be explicit"
                    )
                if row_owner != expected_owner:
                    raise ValueError(
                        "projects row {index} user_id={owner!r} does not "
                        "match the restore target account; ownership "
                        "mismatch must fail closed"
                    )
            elif not row_owner:
                # Without an explicit target, refuse to silently coerce
                # required ownership state.
                raise ValueError(
                    "projects row {index} is missing user_id; "
                    "projects.user_id is required persisted state"
                )
            normalized_rows.append(data)
        return self._restore_account_export_rows(
            table_name="projects",
            pk_column="id",
            columns=(
                "id",
                "user_id",
                "name",
                "description",
                "icon",
                "identity_depth",
                "created_at",
                "updated_at",
                *(("system_role", "archived_at") if include_lifecycle else ()),
            ),
            rows=normalized_rows,
            conn=conn,
            unique_key_columns=(
                (("user_id", "name"),) if include_lifecycle else (("name",),)
            ),
            sequence_column="id",
        )

    def restore_account_export_openai_import_sources(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="openai_import_sources",
            pk_column="id",
            columns=("id", "user_id", "label"),
            rows=rows,
            conn=conn,
        )

    def restore_account_export_openai_import_project_groups(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection,
    ) -> dict[str, int]:
        imported = 0
        with conn.cursor() as cur:
            for row in rows:
                key = (row["user_id"], row["source_id"], row["group_id"])
                cur.execute(
                    """
                    INSERT INTO openai_import_project_groups
                        (user_id, source_id, group_id, project_id)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (user_id, source_id, group_id) DO NOTHING
                    RETURNING group_id
                    """,
                    (*key, row["project_id"]),
                )
                if cur.fetchone() is not None:
                    imported += 1
                    continue
                cur.execute(
                    """
                    SELECT project_id FROM openai_import_project_groups
                    WHERE user_id = %s AND source_id = %s AND group_id = %s
                    FOR UPDATE
                    """,
                    key,
                )
                existing = cur.fetchone()
                if existing is None or existing["project_id"] != row["project_id"]:
                    raise ValueError(
                        "OpenAI import group conflicts with existing Project binding"
                    )
        return {
            "imported": imported,
            "skipped": len(rows) - imported,
            "failed": 0,
            "unresolved": 0,
        }

    def restore_account_export_chat_threads(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
        include_openai_import_source: bool = False,
    ) -> dict[str, int]:
        # Deterministic legacy backfill: archives exported before
        # ``origin_system`` existed do not carry the field. We derive the
        # canonical value from explicit historical import provenance only;
        # unknown sources default to ``codexify`` (native), never a guess
        # at an external system. A current-format export that declares an
        # unsupported ``origin_system`` (e.g. a legacy product label like
        # ``chatgpt``) fails closed here rather than being silently mapped.
        from guardian.conversation_origin import (
            CANONICAL_ORIGIN_SYSTEMS,
            ConversationOriginSystem,
            normalize_legacy_import_source,
            resolve_canonical_origin,
        )

        normalized_rows: list[dict[str, Any]] = []
        for row in rows:
            data = dict(row)
            if "origin_system" not in data or data["origin_system"] is None:
                legacy_import_source = (data.get("metadata", {}) or {}).get(
                    "import_source"
                )
                legacy = normalize_legacy_import_source(legacy_import_source)
                canonical = (
                    legacy
                    if legacy is not None
                    else ConversationOriginSystem.CODEXIFY.value
                )
            else:
                raw = str(data["origin_system"]).strip()
                if raw.lower() not in CANONICAL_ORIGIN_SYSTEMS:
                    raise AccountImportError(
                        "Account restore received an unsupported "
                        f"chat_threads.origin_system={raw!r}; canonical "
                        f"values are {sorted(CANONICAL_ORIGIN_SYSTEMS)}.",
                        code="unsupported_origin_system",
                    )
                canonical = resolve_canonical_origin(raw)
            data["origin_system"] = canonical
            normalized_rows.append(data)

        return self._restore_account_export_rows(
            table_name="chat_threads",
            pk_column="id",
            columns=(
                "id",
                "user_id",
                "title",
                "summary",
                "project_id",
                "parent_id",
                "archived_at",
                "is_diary",
                "diary_mode",
                "exclude_from_identity",
                "modeling_excluded",
                "metadata",
                "active_profile_id",
                "active_profile_revision",
                "origin_system",
                "created_at",
                "updated_at",
                *(("openai_import_source_id",) if include_openai_import_source else ()),
            ),
            rows=normalized_rows,
            conn=conn,
            json_columns=("metadata",),
            sequence_column="id",
        )

    def restore_account_export_chat_messages(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
        target_user_id: str | None = None,
    ) -> dict[str, int]:
        normalized_rows: list[dict[str, Any]] = []
        expected_owner = (
            str(target_user_id).strip() if target_user_id is not None else ""
        )
        for index, row in enumerate(rows):
            data = dict(row or {})
            if data.get(IMPORTED_CUSTODY_FIELD) is not None:
                raise ValueError("Restore cannot supply imported origin custody")
            if data.get(NATIVE_ORIGIN_CUSTODY_FIELD) is not None:
                raise ValueError("Restore cannot supply native origin custody")
            meta = _normalize_export_json_field(data.get("extra_meta"))
            if contains_reserved_origin(meta) or (
                isinstance(meta, dict)
                and meta.get(NATIVE_ORIGIN_CUSTODY_FIELD) is not None
            ):
                raise ValueError("Restore cannot supply native origin metadata")
            row_owner = str(data.get("user_id") or "").strip()
            if expected_owner:
                if not row_owner:
                    raise ValueError(
                        "chat_messages row {index} is missing user_id; "
                        "v4 ownership must be explicit"
                    )
                if row_owner != expected_owner:
                    raise ValueError(
                        "chat_messages row {index} user_id={owner!r} does not "
                        "match the restore target account; ownership "
                        "mismatch must fail closed"
                    )
            elif not row_owner:
                raise ValueError(
                    "chat_messages row {index} is missing user_id; "
                    "chat_messages.user_id is required persisted state"
                )
            normalized_rows.append(data)
        return self._restore_account_export_rows(
            table_name="chat_messages",
            pk_column="id",
            columns=(
                "id",
                "thread_id",
                "user_id",
                "role",
                "content",
                "event_at",
                "kind",
                "extra_meta",
                "created_at",
            ),
            rows=normalized_rows,
            conn=conn,
            json_columns=("extra_meta",),
            sequence_column="id",
        )

    def restore_account_export_media_assets(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="media_assets",
            pk_column="id",
            columns=(
                "id",
                "project_id",
                "thread_id",
                "user_id",
                "media_kind",
                "provenance",
                "source_tag",
                "content_hash",
                "deterministic_id",
                "normalized_slug",
                "system_name",
                "storage_prefix",
                "src_url",
                "mime_type",
                "filesize",
                "ingested_at",
                "deleted_at",
            ),
            rows=rows,
            conn=conn,
        )

    def restore_account_export_structured_snapshots(
        self, rows: list[dict[str, Any]], *, conn: psycopg.Connection | None = None
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="structured_snapshots",
            pk_column="id",
            columns=(
                "id",
                "user_id",
                "project_id",
                "admission_key",
                "fingerprint",
                "document_count",
                "receipt",
            ),
            rows=rows,
            conn=conn,
            json_columns=("receipt",),
            unique_key_columns=(("user_id", "admission_key"),),
        )

    def restore_account_export_structured_document_mappings(
        self, rows: list[dict[str, Any]], *, conn: psycopg.Connection | None = None
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="structured_document_mappings",
            pk_column="document_id",
            columns=(
                "document_id",
                "snapshot_id",
                "user_id",
                "project_id",
                "source_kind",
                "source_id",
            ),
            rows=rows,
            conn=conn,
            unique_key_columns=(("snapshot_id", "source_kind", "source_id"),),
        )

    def restore_account_export_structured_attachment_custody(
        self, rows: list[dict[str, Any]], *, conn: psycopg.Connection | None = None
    ) -> dict[str, int]:
        if conn is None:
            with self._connect() as restore_conn:
                return self.restore_account_export_structured_attachment_custody(
                    rows, conn=restore_conn
                )
        imported = skipped = failed = unresolved = 0
        columns = (
            "document_id",
            "path_hash",
            "occurrence_path",
            "user_id",
            "project_id",
            "state",
            "reason",
            "retryable",
            "asset_id",
            "verified_at",
            "source_evidence",
        )
        for row in rows:
            normalized = self._restore_account_export_normalize_row(
                table_name="structured_attachment_custody",
                row=dict(row),
                columns=columns,
            )
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT "
                    + ", ".join(columns)
                    + " FROM structured_attachment_custody WHERE document_id = %s AND path_hash = %s",
                    (normalized["document_id"], normalized["path_hash"]),
                )
                existing = cur.fetchone()
                if existing is not None:
                    current = {
                        key: _normalize_export_value(existing[key]) for key in columns
                    }
                    if current == normalized:
                        skipped += 1
                        continue
                    raise ValueError(
                        "structured_attachment_custody row conflicts with an existing row"
                    )
                params = [
                    (
                        _to_json(normalized[column])
                        if column in {"occurrence_path", "source_evidence"}
                        else normalized[column]
                    )
                    for column in columns
                ]
                cur.execute(
                    f"INSERT INTO structured_attachment_custody ({', '.join(columns)}) "
                    f"VALUES ({', '.join(['%s'] * len(columns))}) "
                    "ON CONFLICT (document_id, path_hash) DO NOTHING",
                    params,
                )
                imported += 1
        return {
            "imported": imported,
            "skipped": skipped,
            "failed": failed,
            "unresolved": unresolved,
        }

    def restore_account_export_media_aliases(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="media_aliases",
            pk_column="id",
            columns=(
                "id",
                "asset_id",
                "alias",
                "alias_normalized",
                "alias_type",
                "created_at",
            ),
            rows=rows,
            conn=conn,
        )

    def restore_account_export_uploaded_documents(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="uploaded_documents",
            pk_column="id",
            columns=(
                "id",
                "asset_id",
                "project_id",
                "thread_id",
                "user_id",
                "filename",
                "filesize",
                "mime_type",
                "src_url",
                "source_tag",
                "parsed_text",
                "embedding_status",
                "embedding_error",
                "embedding_started_at",
                "embedding_completed_at",
                "created_at",
                "updated_at",
                "deleted_at",
            ),
            rows=rows,
            conn=conn,
        )

    def restore_account_export_generated_documents(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="generated_documents",
            pk_column="id",
            columns=(
                "id",
                "project_id",
                "thread_id",
                "user_id",
                "title",
                "content",
                "format",
                "model",
                "created_at",
                "updated_at",
                "deleted_at",
            ),
            rows=rows,
            conn=conn,
        )

    def restore_account_export_uploaded_images(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="uploaded_images",
            pk_column="id",
            columns=(
                "id",
                "asset_id",
                "project_id",
                "thread_id",
                "user_id",
                "src_url",
                "filename",
                "filesize",
                "mime_type",
                "source_tag",
                "created_at",
                "updated_at",
                "deleted_at",
            ),
            rows=rows,
            conn=conn,
        )

    def restore_account_export_generated_images(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="generated_images",
            pk_column="id",
            columns=(
                "id",
                "asset_id",
                "project_id",
                "thread_id",
                "user_id",
                "src_url",
                "prompt",
                "model",
                "created_at",
                "updated_at",
                "deleted_at",
            ),
            rows=rows,
            conn=conn,
        )

    def restore_account_export_thread_documents(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="thread_documents",
            pk_column="id",
            columns=(
                "id",
                "thread_id",
                "document_id",
                "relation",
                "created_at",
            ),
            rows=rows,
            conn=conn,
            sequence_column="id",
        )

    def restore_account_export_project_document_links(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="project_document_links",
            pk_column="id",
            columns=(
                "id",
                "project_id",
                "document_id",
                "document_type",
                "is_enabled",
                "attached_at",
                "attached_by",
            ),
            rows=rows,
            conn=conn,
            unique_key_columns=(("project_id", "document_id", "document_type"),),
            sequence_column="id",
        )

    def restore_account_export_extension_proposals(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="agent_extension_proposals",
            pk_column="proposal_id",
            columns=(
                "proposal_id",
                "account_id",
                "project_id",
                "profile_id",
                "source_thread_id",
                "source_message_id",
                "target_surface_token",
                "scope_token",
                "status_token",
                "requested_permissions_json",
                "declared_dependencies_json",
                "rollback_metadata_json",
                "test_evidence_json",
                "manifest_json",
                "created_at",
                "updated_at",
            ),
            rows=rows,
            conn=conn,
            json_columns=(
                "requested_permissions_json",
                "declared_dependencies_json",
                "rollback_metadata_json",
                "test_evidence_json",
                "manifest_json",
            ),
        )

    def restore_account_export_extension_install_gate_decisions(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="agent_extension_install_gate_decisions",
            pk_column="decision_id",
            columns=(
                "decision_id",
                "account_id",
                "proposal_id",
                "decision_token",
                "reason",
                "notes_json",
                "requested_permissions_json",
                "approved_permissions_json",
                "created_at",
                "updated_at",
            ),
            rows=rows,
            conn=conn,
            json_columns=(
                "notes_json",
                "requested_permissions_json",
                "approved_permissions_json",
            ),
        )

    def restore_account_export_extension_registry_entries(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="agent_extension_registry_entries",
            pk_column="registry_id",
            columns=(
                "registry_id",
                "account_id",
                "proposal_id",
                "decision_id",
                "project_id",
                "profile_id",
                "source_thread_id",
                "source_message_id",
                "target_surface_token",
                "scope_token",
                "status_token",
                "requested_permissions_json",
                "approved_permissions_json",
                "manifest_snapshot_json",
                "registration_metadata_json",
                "provenance_class_token",
                "provenance_json",
                "created_at",
                "updated_at",
            ),
            rows=rows,
            conn=conn,
            json_columns=(
                "requested_permissions_json",
                "approved_permissions_json",
                "manifest_snapshot_json",
                "registration_metadata_json",
                "provenance_json",
            ),
        )

    def restore_account_export_extension_install_bindings(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        return self._restore_account_export_rows(
            table_name="agent_extension_install_bindings",
            pk_column="binding_id",
            columns=(
                "binding_id",
                "account_id",
                "registry_entry_id",
                "proposal_id",
                "scope_token",
                "project_id",
                "profile_id",
                "account_scope_target_id",
                "binding_status_token",
                "bind_reason",
                "bind_notes_json",
                "bind_metadata_json",
                "unbind_metadata_json",
                "source_thread_id",
                "source_message_id",
                "created_at",
                "updated_at",
                "unbound_at",
            ),
            rows=rows,
            conn=conn,
            json_columns=(
                "bind_notes_json",
                "bind_metadata_json",
                "unbind_metadata_json",
            ),
        )

    def restore_account_export_persona_profiles(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        """Restore stable registries using projection values derived by the service."""
        return self._restore_account_export_rows(
            table_name="persona_profiles",
            pk_column="id",
            columns=(
                "id",
                "name",
                "system_prompt",
                "model_provider",
                "model_id",
                "temperature",
                "current_revision",
                "created_at",
                "updated_at",
            ),
            rows=rows,
            conn=conn,
        )

    def restore_account_export_persona_profile_revisions(
        self,
        rows: list[dict[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        """Restore immutable Persona Profile history without overwriting conflicts."""
        if conn is None:
            with self._connect() as restore_conn:
                return self.restore_account_export_persona_profile_revisions(
                    rows,
                    conn=restore_conn,
                )

        columns = (
            "profile_id",
            "revision",
            "api_version",
            "manifest_json",
            "created_at",
        )
        imported = 0
        skipped = 0
        with conn.cursor() as cur:
            for raw_row in rows:
                row = self._restore_account_export_normalize_row(
                    table_name="persona_profile_revisions",
                    row=raw_row,
                    columns=columns,
                )
                cur.execute(
                    """
                    SELECT
                        profile_id, revision, api_version,
                        manifest_json, created_at
                    FROM persona_profile_revisions
                    WHERE profile_id = %s AND revision = %s
                    """,
                    (row["profile_id"], row["revision"]),
                )
                existing = cur.fetchone()
                normalized_existing = (
                    {
                        column: _normalize_export_value(existing.get(column))
                        for column in columns
                    }
                    if existing
                    else None
                )
                if normalized_existing is not None:
                    if normalized_existing == row:
                        skipped += 1
                        continue
                    raise ValueError(
                        "persona_profile_revisions row "
                        f"{(row['profile_id'], row['revision'])!r} conflicts "
                        "with immutable history"
                    )

                cur.execute(
                    """
                    INSERT INTO persona_profile_revisions (
                        profile_id, revision, api_version,
                        manifest_json, created_at
                    ) VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (profile_id, revision) DO NOTHING
                    RETURNING profile_id
                    """,
                    (
                        row["profile_id"],
                        row["revision"],
                        row["api_version"],
                        _to_json(row["manifest_json"]),
                        row["created_at"],
                    ),
                )
                if cur.fetchone() is None:
                    raise ValueError(
                        "persona_profile_revisions row "
                        f"{(row['profile_id'], row['revision'])!r} could not "
                        "be restored idempotently"
                    )
                imported += 1

        return {
            "imported": imported,
            "skipped": skipped,
            "failed": 0,
            "unresolved": 0,
        }

    def restore_account_export_persona_profile_bindings(
        self,
        rows: list[dict[str, Any]],
        *,
        target_user_id: str,
        conn: psycopg.Connection | None = None,
    ) -> dict[str, int]:
        """Restore bindings under the validated target account authority."""
        authoritative_rows = [
            {**row, "owner_account_id": target_user_id} for row in rows
        ]
        return self._restore_account_export_rows(
            table_name="persona_profile_bindings",
            pk_column="profile_id",
            columns=(
                "profile_id",
                "owner_account_id",
                "created_at",
                "updated_at",
            ),
            rows=authoritative_rows,
            conn=conn,
        )


logger = logging.getLogger(__name__)


def _resolve_dsn() -> str:
    """
    Resolve the PostgreSQL DSN from environment variables.
    Mirrors guardian.core.__init__ to keep behaviour consistent.
    """
    dsn = (
        os.getenv("DATABASE_URL") or os.getenv("GUARDIAN_DATABASE_URL") or ""
    ).strip()
    if not dsn:
        raise RuntimeError(
            "DATABASE_URL is not configured; cannot stream threads from Postgres backend"
        )
    return dsn


def fetch_threads_for_user(
    user_id: str,
    *,
    chunk_size: int = 256,
) -> Generator[dict[str, Any], None, None]:
    """
    Yield chat_threads rows for the given user using a server-side cursor to
    avoid loading the full result set into memory.
    """
    if not user_id:
        return

    dsn = _resolve_dsn()
    conn = psycopg.connect(dsn, row_factory=dict_row)
    cursor_name = f"threads_export_{uuid.uuid4().hex}"
    cur = conn.cursor(name=cursor_name)
    cur.itersize = max(int(chunk_size), 1)

    try:
        try:
            cur.execute(
                """
                SELECT id, user_id, title, summary, project_id, parent_id,
                       archived_at, metadata, active_profile_id, created_at, updated_at
                FROM chat_threads
                WHERE user_id = %s
                ORDER BY updated_at DESC, id DESC
                """,
                (user_id,),
            )
        except pg_errors.UndefinedColumn:
            conn.rollback()
            try:
                cur.close()
            except Exception:
                pass
            cur = conn.cursor(name=cursor_name)
            cur.itersize = max(int(chunk_size), 1)
            cur.execute(
                """
                SELECT id, user_id, title, summary, project_id, parent_id,
                       archived_at, metadata, created_at, updated_at
                FROM chat_threads
                WHERE user_id = %s
                ORDER BY updated_at DESC, id DESC
                """,
                (user_id,),
            )
        except pg_errors.UndefinedTable as exc:
            logger.error(
                "chat_threads table missing while exporting threads for %s; "
                "run database migrations (alembic upgrade head).",
                user_id,
            )
            raise
        except Exception:
            logger.exception(
                "Failed to execute chat_threads export query for user %s",
                user_id,
            )
            raise
        for row in cur:
            yield PgDB._normalize_thread(dict(row))
    finally:
        try:
            cur.close()
        except Exception as close_err:
            logger.debug("Failed to close export cursor: %s", close_err, exc_info=True)
        try:
            conn.close()
        except Exception as conn_err:
            logger.debug(
                "Failed to close export connection: %s", conn_err, exc_info=True
            )


def _normalize_export_json_field(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return dict(parsed) if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _normalize_export_thread_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized = PgDB._normalize_thread(dict(row))
    normalized["metadata"] = _normalize_export_json_field(normalized.get("metadata"))
    project_name = normalized.get("project_name")
    if project_name is None:
        normalized["project_name"] = None
    elif not isinstance(project_name, str):
        normalized["project_name"] = str(project_name)
    return normalized


def _normalize_export_message_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(row)
    for key in ("created_at", "event_at"):
        value = normalized.get(key)
        if isinstance(value, datetime):
            normalized[key] = value.isoformat()
        elif value is not None and not isinstance(value, str):
            normalized[key] = str(value)
    normalized["extra_meta"] = _normalize_export_json_field(
        normalized.get("extra_meta")
    )
    return normalized


def _normalize_export_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _normalize_export_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_export_value(item) for item in value]
    if isinstance(value, tuple):
        return [_normalize_export_value(item) for item in value]
    return value


def _normalize_export_row(row: dict[str, Any]) -> dict[str, Any]:
    return {key: _normalize_export_value(value) for key, value in dict(row).items()}


@dataclass(frozen=True)
class _AccountExportScope:
    thread_ids: tuple[int, ...]
    project_ids: tuple[int, ...]
    asset_ids: tuple[str, ...]


PAYLOAD_ORDER = (
    (
        "projects",
        "entities/projects.json",
        "fetch_account_export_projects_for_user",
    ),
    (
        "chat_threads",
        "entities/chat_threads.json",
        "fetch_account_export_chat_threads_for_user",
    ),
    (
        "chat_messages",
        "entities/chat_messages.json",
        "fetch_account_export_chat_messages_for_user",
    ),
    (
        "uploaded_documents",
        "entities/uploaded_documents.json",
        "fetch_account_export_uploaded_documents_for_user",
    ),
    (
        "generated_documents",
        "entities/generated_documents.json",
        "fetch_account_export_generated_documents_for_user",
    ),
    (
        "uploaded_images",
        "entities/uploaded_images.json",
        "fetch_account_export_uploaded_images_for_user",
    ),
    (
        "generated_images",
        "entities/generated_images.json",
        "fetch_account_export_generated_images_for_user",
    ),
    (
        "media_assets",
        "entities/media_assets.json",
        "fetch_account_export_media_assets_for_user",
    ),
    (
        "media_aliases",
        "entities/media_aliases.json",
        "fetch_account_export_media_aliases_for_user",
    ),
    (
        "thread_documents",
        "entities/thread_documents.json",
        "fetch_account_export_thread_documents_for_user",
    ),
    (
        "project_document_links",
        "entities/project_document_links.json",
        "fetch_account_export_project_document_links_for_user",
    ),
    (
        "extension_proposals",
        "entities/extension_proposals.json",
        "fetch_account_export_extension_proposals_for_user",
    ),
    (
        "extension_install_gate_decisions",
        "entities/extension_install_gate_decisions.json",
        "fetch_account_export_extension_install_gate_decisions_for_user",
    ),
    (
        "extension_registry_entries",
        "entities/extension_registry_entries.json",
        "fetch_account_export_extension_registry_entries_for_user",
    ),
    (
        "extension_install_bindings",
        "entities/extension_install_bindings.json",
        "fetch_account_export_extension_install_bindings_for_user",
    ),
)


@contextmanager
def _account_export_connection(
    conn: psycopg.Connection | None = None,
):
    if conn is not None:
        yield conn
        return

    dsn = _resolve_dsn()
    new_conn = psycopg.connect(dsn, row_factory=dict_row)
    try:
        yield new_conn
    finally:
        try:
            new_conn.close()
        except Exception as conn_err:
            logger.debug(
                "Failed to close account export connection: %s",
                conn_err,
                exc_info=True,
            )


def _account_export_thread_ids(conn, user_id: str) -> tuple[int, ...]:
    if not user_id:
        return ()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id
            FROM chat_threads
            WHERE user_id = %s
            ORDER BY updated_at ASC, id ASC
            """,
            (user_id,),
        )
        rows = cur.fetchall()
    return tuple(int(row["id"]) for row in rows if row.get("id") is not None)


def _account_export_thread_clause(
    thread_ids: tuple[int, ...],
) -> tuple[str, tuple[Any, ...]]:
    if not thread_ids:
        return "FALSE", ()
    return "thread_id = ANY(%s::int[])", (list(thread_ids),)


def _account_export_scope(conn, user_id: str) -> _AccountExportScope:
    thread_ids = _account_export_thread_ids(conn, user_id)
    thread_clause, thread_params = _account_export_thread_clause(thread_ids)

    project_ids: set[int] = set()
    project_queries: list[tuple[str, tuple[Any, ...]]] = [
        (
            """
            SELECT project_id
            FROM chat_threads
            WHERE user_id = %s
              AND project_id IS NOT NULL
            """,
            (user_id,),
        ),
        (
            """
            SELECT project_id
            FROM generated_documents
            WHERE user_id = %s
              AND project_id IS NOT NULL
            """,
            (user_id,),
        ),
        (
            f"""
            SELECT project_id
            FROM generated_documents
            WHERE {thread_clause}
              AND project_id IS NOT NULL
            """,
            thread_params,
        ),
        (
            """
            SELECT project_id
            FROM uploaded_documents
            WHERE user_id = %s
              AND project_id IS NOT NULL
            """,
            (user_id,),
        ),
        (
            f"""
            SELECT project_id
            FROM uploaded_documents
            WHERE {thread_clause}
              AND project_id IS NOT NULL
            """,
            thread_params,
        ),
        (
            """
            SELECT project_id
            FROM generated_images
            WHERE user_id = %s
              AND project_id IS NOT NULL
            """,
            (user_id,),
        ),
        (
            f"""
            SELECT project_id
            FROM generated_images
            WHERE {thread_clause}
              AND project_id IS NOT NULL
            """,
            thread_params,
        ),
        (
            """
            SELECT project_id
            FROM uploaded_images
            WHERE user_id = %s
              AND project_id IS NOT NULL
            """,
            (user_id,),
        ),
        (
            f"""
            SELECT project_id
            FROM uploaded_images
            WHERE {thread_clause}
              AND project_id IS NOT NULL
            """,
            thread_params,
        ),
        (
            """
            SELECT project_id
            FROM media_assets
            WHERE user_id = %s
              AND project_id IS NOT NULL
            """,
            (user_id,),
        ),
        (
            f"""
            SELECT project_id
            FROM media_assets
            WHERE {thread_clause}
              AND project_id IS NOT NULL
            """,
            thread_params,
        ),
        (
            """
            SELECT project_id
            FROM project_document_links
            WHERE attached_by = %s
              AND project_id IS NOT NULL
            """,
            (user_id,),
        ),
    ]

    asset_ids: set[str] = set()
    asset_queries: list[tuple[str, tuple[Any, ...]]] = [
        (
            """
            SELECT id
            FROM media_assets
            WHERE user_id = %s
            """,
            (user_id,),
        ),
        (
            f"""
            SELECT id
            FROM media_assets
            WHERE {thread_clause}
            """,
            thread_params,
        ),
    ]

    with conn.cursor() as cur:
        for query, params in project_queries:
            cur.execute(query, params)
            for row in cur.fetchall():
                project_id = row.get("project_id")
                if project_id is None:
                    continue
                try:
                    project_ids.add(int(project_id))
                except (TypeError, ValueError):
                    continue

        for query, params in asset_queries:
            cur.execute(query, params)
            for row in cur.fetchall():
                asset_id = row.get("id")
                if asset_id is None:
                    continue
                asset_ids.add(str(asset_id))

    return _AccountExportScope(
        thread_ids=thread_ids,
        project_ids=tuple(sorted(project_ids)),
        asset_ids=tuple(sorted(asset_ids)),
    )


def iter_account_export_payloads_for_user(
    user_id: str,
) -> Generator[tuple[str, str, list[dict[str, Any]]], None, None]:
    if not user_id:
        return

    with _account_export_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            for family, path, reader_name in PAYLOAD_ORDER:
                reader = globals()[reader_name]
                rows = reader(user_id, conn=conn)
                yield family, path, rows


def fetch_account_export_projects_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            if not scope.project_ids:
                return []
            cur.execute(
                """
                SELECT id, user_id, name, description, icon, identity_depth, created_at, updated_at
                FROM projects
                WHERE id = ANY(%s::int[])
                ORDER BY id ASC
                """,
                (list(scope.project_ids),),
            )
            return [_normalize_export_row(dict(row)) for row in cur.fetchall()]


def fetch_account_export_chat_threads_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    user_id,
                    title,
                    summary,
                    project_id,
                    parent_id,
                    archived_at,
                    is_diary,
                    diary_mode,
                    exclude_from_identity,
                    modeling_excluded,
                    metadata,
                    active_profile_id,
                    active_profile_revision,
                    origin_system,
                    created_at,
                    updated_at
                FROM chat_threads
                WHERE user_id = %s
                ORDER BY created_at ASC, id ASC
                """,
                (user_id,),
            )
            rows = cur.fetchall()
            return [
                _normalize_export_row(PgDB._normalize_thread(dict(row))) for row in rows
            ]


def fetch_account_export_chat_messages_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            if not scope.thread_ids:
                return []
            cur.execute(
                """
                SELECT
                    id,
                    thread_id,
                    user_id,
                    role,
                    content,
                    event_at,
                    kind,
                    extra_meta,
                    created_at
                FROM chat_messages
                WHERE thread_id = ANY(%s::int[])
                ORDER BY thread_id ASC, COALESCE(event_at, created_at) ASC, id ASC
                """,
                (list(scope.thread_ids),),
            )
            rows = cur.fetchall()
            return [
                _normalize_export_row(_normalize_export_message_row(dict(row)))
                for row in rows
            ]


def fetch_account_export_uploaded_documents_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            thread_clause, thread_params = _account_export_thread_clause(
                scope.thread_ids
            )
            cur.execute(
                f"""
                SELECT
                    id,
                    asset_id,
                    project_id,
                    thread_id,
                    user_id,
                    filename,
                    filesize,
                    mime_type,
                    src_url,
                    source_tag,
                    parsed_text,
                    embedding_status,
                    embedding_error,
                    embedding_started_at,
                    embedding_completed_at,
                    created_at,
                    updated_at,
                    deleted_at
                FROM uploaded_documents
                WHERE user_id = %s
                   OR {thread_clause}
                ORDER BY created_at ASC, id ASC
                """,
                (user_id, *thread_params),
            )
            rows = cur.fetchall()
            return [_normalize_export_row(dict(row)) for row in rows]


def fetch_account_export_generated_documents_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            thread_clause, thread_params = _account_export_thread_clause(
                scope.thread_ids
            )
            cur.execute(
                f"""
                SELECT
                    id,
                    project_id,
                    thread_id,
                    user_id,
                    title,
                    content,
                    format,
                    model,
                    created_at,
                    updated_at,
                    deleted_at
                FROM generated_documents
                WHERE user_id = %s
                   OR {thread_clause}
                ORDER BY created_at ASC, id ASC
                """,
                (user_id, *thread_params),
            )
            rows = cur.fetchall()
            return [_normalize_export_row(dict(row)) for row in rows]


def fetch_account_export_uploaded_images_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            thread_clause, thread_params = _account_export_thread_clause(
                scope.thread_ids
            )
            cur.execute(
                f"""
                SELECT
                    id,
                    asset_id,
                    project_id,
                    thread_id,
                    user_id,
                    src_url,
                    filename,
                    filesize,
                    mime_type,
                    source_tag,
                    created_at,
                    updated_at,
                    deleted_at
                FROM uploaded_images
                WHERE user_id = %s
                   OR {thread_clause}
                ORDER BY created_at ASC, id ASC
                """,
                (user_id, *thread_params),
            )
            rows = cur.fetchall()
            return [_normalize_export_row(dict(row)) for row in rows]


def fetch_account_export_generated_images_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            thread_clause, thread_params = _account_export_thread_clause(
                scope.thread_ids
            )
            cur.execute(
                f"""
                SELECT
                    id,
                    asset_id,
                    project_id,
                    thread_id,
                    user_id,
                    src_url,
                    prompt,
                    model,
                    created_at,
                    updated_at,
                    deleted_at
                FROM generated_images
                WHERE user_id = %s
                   OR {thread_clause}
                ORDER BY created_at ASC, id ASC
                """,
                (user_id, *thread_params),
            )
            rows = cur.fetchall()
            return [_normalize_export_row(dict(row)) for row in rows]


def fetch_account_export_media_assets_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            thread_clause, thread_params = _account_export_thread_clause(
                scope.thread_ids
            )
            cur.execute(
                f"""
                SELECT
                    id,
                    project_id,
                    thread_id,
                    user_id,
                    media_kind,
                    provenance,
                    source_tag,
                    content_hash,
                    deterministic_id,
                    normalized_slug,
                    system_name,
                    storage_prefix,
                    src_url,
                    mime_type,
                    filesize,
                    ingested_at,
                    deleted_at
                FROM media_assets
                WHERE user_id = %s
                   OR {thread_clause}
                ORDER BY ingested_at ASC, id ASC
                """,
                (user_id, *thread_params),
            )
            rows = cur.fetchall()
            return [_normalize_export_row(dict(row)) for row in rows]


def fetch_account_export_media_aliases_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            if not scope.asset_ids:
                return []
            cur.execute(
                """
                SELECT
                    id,
                    asset_id,
                    alias,
                    alias_normalized,
                    alias_type,
                    created_at
                FROM media_aliases
                WHERE asset_id = ANY(%s::text[])
                ORDER BY created_at ASC, id ASC
                """,
                (list(scope.asset_ids),),
            )
            rows = cur.fetchall()
            return [_normalize_export_row(dict(row)) for row in rows]


def fetch_account_export_thread_documents_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            if not scope.thread_ids:
                return []
            cur.execute(
                """
                SELECT
                    id,
                    thread_id,
                    document_id,
                    relation,
                    created_at
                FROM thread_documents
                WHERE thread_id = ANY(%s::int[])
                ORDER BY thread_id ASC, created_at ASC, id ASC
                """,
                (list(scope.thread_ids),),
            )
            rows = cur.fetchall()
            return [_normalize_export_row(dict(row)) for row in rows]


def fetch_account_export_project_document_links_for_user(
    user_id: str,
    *,
    conn: psycopg.Connection | None = None,
) -> list[dict[str, Any]]:
    if not user_id:
        return []

    with _account_export_connection(conn) as export_conn:
        with export_conn.cursor() as cur:
            scope = _account_export_scope(export_conn, user_id)
            if not scope.project_ids:
                return []
            cur.execute(
                """
                SELECT
                    id,
                    project_id,
                    document_id,
                    document_type,
                    is_enabled,
                    attached_at,
                    attached_by
                FROM project_document_links
                WHERE project_id = ANY(%s::int[])
                ORDER BY project_id ASC, attached_at ASC, id ASC
                """,
                (list(scope.project_ids),),
            )
            rows = cur.fetchall()
            return [_normalize_export_row(dict(row)) for row in rows]


def fetch_imported_chatgpt_threads_for_user(
    user_id: str,
    *,
    project_id: int | None = None,
    chunk_size: int = 128,
) -> Generator[dict[str, Any], None, None]:
    """
    Yield imported ChatGPT threads for a user, optionally scoped to a project.
    """
    if not user_id:
        return

    dsn = _resolve_dsn()
    conn = psycopg.connect(dsn, row_factory=dict_row)
    cursor_name = f"chatgpt_threads_export_{uuid.uuid4().hex}"
    cur = conn.cursor(name=cursor_name)
    cur.itersize = max(int(chunk_size), 1)

    where_parts = ["ct.user_id = %s"]
    params: list[Any] = [user_id]
    if project_id is not None:
        where_parts.append("ct.project_id = %s")
        params.append(int(project_id))

    base_query = f"""
        SELECT
            ct.id,
            ct.user_id,
            ct.title,
            ct.summary,
            ct.project_id,
            ct.parent_id,
            ct.archived_at,
            ct.metadata,
            ct.created_at,
            ct.updated_at,
            p.name AS project_name
        FROM chat_threads ct
        LEFT JOIN projects p ON p.id = ct.project_id
        WHERE {' AND '.join(where_parts)}
          AND (
                ct.metadata->>'import_source' = 'chatgpt'
                OR EXISTS (
                    SELECT 1
                    FROM chat_messages cm
                    WHERE cm.thread_id = ct.id
                      AND (
                            cm.extra_meta->>'origin' = 'chatgpt_import'
                            OR cm.extra_meta->>'source' = 'chatgpt_import'
                            OR cm.extra_meta ? 'source_thread_id'
                      )
                )
          )
        ORDER BY ct.updated_at DESC, ct.id DESC
    """

    fallback_query = f"""
        SELECT
            ct.id,
            ct.user_id,
            ct.title,
            ct.summary,
            ct.project_id,
            ct.parent_id,
            ct.archived_at,
            ct.created_at,
            ct.updated_at,
            p.name AS project_name
        FROM chat_threads ct
        LEFT JOIN projects p ON p.id = ct.project_id
        WHERE {' AND '.join(where_parts)}
          AND EXISTS (
                SELECT 1
                FROM chat_messages cm
                WHERE cm.thread_id = ct.id
                  AND (
                        cm.extra_meta->>'origin' = 'chatgpt_import'
                        OR cm.extra_meta->>'source' = 'chatgpt_import'
                        OR cm.extra_meta ? 'source_thread_id'
                  )
          )
        ORDER BY ct.updated_at DESC, ct.id DESC
    """

    try:
        try:
            cur.execute(base_query, params)
        except pg_errors.UndefinedColumn:
            conn.rollback()
            try:
                cur.close()
            except Exception:
                pass
            cur = conn.cursor(name=cursor_name)
            cur.itersize = max(int(chunk_size), 1)
            cur.execute(fallback_query, params)
        except pg_errors.UndefinedTable:
            logger.error(
                "chat_threads/chat_messages table missing while exporting imported chats for %s.",
                user_id,
            )
            raise

        for row in cur:
            yield _normalize_export_thread_row(dict(row))
    finally:
        try:
            cur.close()
        except Exception as close_err:
            logger.debug(
                "Failed to close imported-thread export cursor: %s",
                close_err,
                exc_info=True,
            )
        try:
            conn.close()
        except Exception as conn_err:
            logger.debug(
                "Failed to close imported-thread export connection: %s",
                conn_err,
                exc_info=True,
            )


def fetch_imported_chatgpt_messages_for_thread(
    thread_id: int,
) -> list[dict[str, Any]]:
    """
    Return imported ChatGPT messages for a thread in canonical chronological order.
    """
    dsn = _resolve_dsn()
    conn = psycopg.connect(dsn, row_factory=dict_row)
    try:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    """
                    SELECT
                        id,
                        thread_id,
                        role,
                        content,
                        kind,
                        event_at,
                        created_at,
                        extra_meta
                    FROM chat_messages
                    WHERE thread_id = %s
                      AND (
                            extra_meta->>'origin' = 'chatgpt_import'
                            OR extra_meta->>'source' = 'chatgpt_import'
                            OR extra_meta ? 'source_thread_id'
                      )
                    ORDER BY COALESCE(event_at, created_at) ASC, id ASC
                    """,
                    (thread_id,),
                )
            except pg_errors.UndefinedColumn:
                conn.rollback()
                cur.execute(
                    """
                    SELECT
                        id,
                        thread_id,
                        role,
                        content,
                        created_at,
                        extra_meta
                    FROM chat_messages
                    WHERE thread_id = %s
                      AND (
                            extra_meta->>'origin' = 'chatgpt_import'
                            OR extra_meta->>'source' = 'chatgpt_import'
                            OR extra_meta ? 'source_thread_id'
                      )
                    ORDER BY created_at ASC, id ASC
                    """,
                    (thread_id,),
                )

            rows = cur.fetchall()
            return [_normalize_export_message_row(dict(row)) for row in rows]
    finally:
        try:
            conn.close()
        except Exception as conn_err:
            logger.debug(
                "Failed to close imported-message export connection: %s",
                conn_err,
                exc_info=True,
            )


ACCOUNT_EXPORT_PAYLOAD_ORDER = (
    "projects",
    "chat_threads",
    "chat_messages",
    "uploaded_documents",
    "generated_documents",
    "uploaded_images",
    "generated_images",
    "media_assets",
    "media_aliases",
    "thread_documents",
    "project_document_links",
    "extension_proposals",
    "extension_install_gate_decisions",
    "extension_registry_entries",
    "extension_install_bindings",
    "persona_profiles",
    "persona_profile_revisions",
    "persona_profile_bindings",
)

ACCOUNT_EXPORT_UNIFIED_MEMORY_PAYLOAD_ORDER = (
    "persona_subjects",
    "persona_subject_bindings",
    "memory_records",
    "memory_persona_links",
    "memory_provenance",
    "memory_revisions",
    "memory_review_revisions",
    "memory_lifecycle_revisions",
    # UMS-11: minimum non-content permanent-erasure suppression state. It has
    # no parent memory row -- the purge that writes it deletes that row -- so
    # it carries no memory_id and cannot participate in the parent-first walk
    # the revision families rely on. It is therefore last, and it is
    # deliberately independent of the erased canonical graph.
    "memory_purge_tombstones",
)


def _normalize_export_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _normalize_export_value(val) for key, val in value.items()}
    if isinstance(value, list):
        return [_normalize_export_value(item) for item in value]
    if isinstance(value, tuple):
        return [_normalize_export_value(item) for item in value]
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def _normalize_export_row(row: dict[str, Any]) -> dict[str, Any]:
    return {key: _normalize_export_value(value) for key, value in dict(row).items()}


def _export_rows(
    cur,
    query: str,
    params: tuple[Any, ...] | list[Any] = (),
) -> list[dict[str, Any]]:
    cur.execute(query, params)
    return [_normalize_export_row(dict(row)) for row in cur.fetchall()]


def _export_scope_clause(*clauses: tuple[str, Any | None]) -> tuple[str, list[Any]]:
    active_clauses: list[str] = []
    params: list[Any] = []
    for clause, value in clauses:
        if value is None:
            continue
        if isinstance(value, (list, tuple, set)) and len(value) == 0:
            continue
        active_clauses.append(f"({clause})")
        params.append(list(value) if isinstance(value, set) else value)
    if not active_clauses:
        return "FALSE", params
    return " OR ".join(active_clauses), params


def _append_unique(values: list[Any], row_values: list[Any]) -> list[Any]:
    seen = set(values)
    for value in row_values:
        if value is None or value in seen:
            continue
        seen.add(value)
        values.append(value)
    return values


def _require_canonical_project_ownership(
    rows: list[dict[str, Any]], *, owner: str
) -> None:
    """Refuse an export whose reachable Projects are not owned by the account.

    A candidate Project reached through an owned thread, document, or asset
    must belong to the exporting account. Reachability never grants
    ownership, and a missing owner is not a defaultable value: both cases fail
    the export explicitly instead of exporting foreign Project metadata or
    silently producing an incomplete relationship graph.
    """
    expected = str(owner or "").strip()
    for row in rows:
        if str(row.get("user_id") or "").strip() != expected:
            raise RuntimeError("account_export_project_ownership_mismatch")


def fetch_account_export_bundle_for_user(
    user_id: str,
    *,
    include_unified_memory: bool = False,
    auto_import_source_schema: bool = False,
    read_import_state: bool = False,
    read_native_origin_custody: bool = False,
    auto_native_origin_schema: bool = False,
    _dsn: str | None = None,
    include_import_project_lifecycle: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """
    Return the complete canonical account export payload bundle for a user.

    The bundle is keyed by logical family name and keeps user scoping explicit.
    """
    payload_order = ACCOUNT_EXPORT_PAYLOAD_ORDER
    if include_unified_memory:
        payload_order += ACCOUNT_EXPORT_UNIFIED_MEMORY_PAYLOAD_ORDER
    if read_import_state:
        payload_order += (
            ("structured_snapshots", "", ""),
            ("structured_document_mappings", "", ""),
            ("structured_attachment_custody", "", ""),
        )
    if not user_id:
        return {family: [] for family in payload_order}

    dsn = _dsn or _resolve_dsn()
    conn = psycopg.connect(dsn, row_factory=dict_row)
    try:
        with conn.cursor() as cur:
            # The upgrade decision and all rows must come from one snapshot.
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            structured_snapshots: list[dict[str, Any]] = []
            if read_import_state:
                cur.execute("SELECT to_regclass('structured_snapshots') AS relation")
                if cur.fetchone()["relation"] is not None:
                    structured_snapshots = _export_rows(
                        cur,
                        """
                        SELECT id, user_id, project_id, admission_key, fingerprint,
                               document_count, receipt
                        FROM structured_snapshots WHERE user_id = %s ORDER BY id
                        """,
                        (user_id,),
                    )
            sources, groups = [], []
            if read_import_state:
                sources = _export_rows(
                    cur,
                    """
                    SELECT id, user_id, label FROM openai_import_sources
                    WHERE user_id = %s ORDER BY id
                    """,
                    (user_id,),
                )
                groups = _export_rows(
                    cur,
                    """
                    SELECT user_id, source_id, group_id, project_id
                    FROM openai_import_project_groups
                    WHERE user_id = %s ORDER BY source_id, group_id
                    """,
                    (user_id,),
                )
            include_unified_memory = include_unified_memory or (
                auto_import_source_schema
                and bool(sources or groups or structured_snapshots)
            )
            bundles: dict[str, list[dict[str, Any]]] = {
                family: [] for family in payload_order
            }
            if read_import_state:
                bundles["structured_snapshots"] = structured_snapshots
                snapshot_ids = [row["id"] for row in structured_snapshots]
                bundles["structured_document_mappings"] = (
                    _export_rows(
                        cur,
                        """
                        SELECT document_id, snapshot_id, user_id, project_id,
                               source_kind, source_id
                        FROM structured_document_mappings
                        WHERE user_id = %s AND snapshot_id = ANY(%s)
                        ORDER BY snapshot_id, source_kind, source_id
                        """,
                        (user_id, snapshot_ids),
                    )
                    if snapshot_ids
                    else []
                )
                document_ids = [
                    row["document_id"]
                    for row in bundles["structured_document_mappings"]
                ]
                bundles["structured_attachment_custody"] = (
                    _export_rows(
                        cur,
                        """
                        SELECT document_id, path_hash, occurrence_path, user_id,
                               project_id, state, reason, retryable, asset_id,
                               verified_at, source_evidence
                        FROM structured_attachment_custody
                        WHERE user_id = %s AND document_id = ANY(%s)
                        ORDER BY document_id, path_hash
                        """,
                        (user_id, document_ids),
                    )
                    if document_ids
                    else []
                )

            source_column = ""
            if read_import_state:
                bundles["openai_import_sources"] = sources
                bundles["openai_import_project_groups"] = groups
                source_column = ", openai_import_source_id"
            bundles["chat_threads"] = _export_rows(
                cur,
                f"""
                SELECT
                    id, user_id, title, summary, project_id,
                    active_profile_id, active_profile_revision, parent_id, archived_at,
                    is_diary, diary_mode, exclude_from_identity,
                    modeling_excluded, metadata, origin_system, created_at, updated_at
                    {source_column}
                FROM chat_threads
                WHERE user_id = %s
                ORDER BY updated_at DESC, id DESC
                """,
                (user_id,),
            )

            thread_ids = [row.get("id") for row in bundles["chat_threads"]]
            project_ids = _append_unique(
                [],
                [
                    row.get("project_id")
                    for row in bundles["chat_threads"]
                    if row.get("project_id") is not None
                ],
            )
            project_ids = _append_unique(
                project_ids,
                [
                    row.get("project_id")
                    for row in structured_snapshots
                    if row.get("project_id") is not None
                ],
            )

            custody_column = (
                ", CASE WHEN user_id = %s THEN native_origin_custody END AS native_origin_custody"
                ", CASE WHEN user_id = %s THEN to_jsonb(chat_messages)->>'imported_origin_custody'"
                " END AS imported_origin_custody"
                if read_native_origin_custody
                else ""
            )
            custody_params = (user_id, user_id) if read_native_origin_custody else ()
            bundles["chat_messages"] = (
                _export_rows(
                    cur,
                    f"""
                    SELECT
                        id, thread_id, user_id, role, content, event_at,
                        kind, extra_meta, created_at
                        {custody_column}
                    FROM chat_messages
                    WHERE thread_id = ANY(%s)
                    ORDER BY COALESCE(event_at, created_at) ASC, id ASC
                    """,
                    (
                        *custody_params,
                        [
                            thread_id
                            for thread_id in thread_ids
                            if thread_id is not None
                        ],
                    ),
                )
                if thread_ids
                else []
            )
            native_origin_archive = auto_native_origin_schema and any(
                row.get(NATIVE_ORIGIN_CUSTODY_FIELD) is not None
                for row in bundles["chat_messages"]
            )
            include_unified_memory = include_unified_memory or native_origin_archive

            project_ids = _append_unique(
                project_ids,
                [row["project_id"] for row in groups if row["project_id"] is not None],
            )
            document_scope_clause, document_scope_params = _export_scope_clause(
                ("user_id = %s", user_id),
                (
                    "thread_id = ANY(%s)",
                    [t for t in thread_ids if t is not None],
                ),
                ("project_id = ANY(%s)", project_ids),
            )

            bundles["uploaded_documents"] = _export_rows(
                cur,
                f"""
                SELECT
                    id, asset_id, project_id, thread_id, user_id,
                    filename, filesize, mime_type, src_url, source_tag,
                    parsed_text, embedding_status, embedding_error,
                    embedding_started_at, embedding_completed_at,
                    created_at, updated_at, deleted_at
                FROM uploaded_documents
                WHERE {document_scope_clause}
                ORDER BY created_at ASC, id ASC
                """,
                tuple(document_scope_params),
            )
            bundles["generated_documents"] = _export_rows(
                cur,
                f"""
                SELECT
                    id, project_id, thread_id, user_id, title, content,
                    format, model, created_at, updated_at, deleted_at
                FROM generated_documents
                WHERE {document_scope_clause}
                ORDER BY created_at ASC, id ASC
                """,
                tuple(document_scope_params),
            )
            bundles["uploaded_images"] = _export_rows(
                cur,
                f"""
                SELECT
                    id, asset_id, project_id, thread_id, user_id,
                    src_url, filename, filesize, mime_type, source_tag,
                    created_at, updated_at, deleted_at
                FROM uploaded_images
                WHERE {document_scope_clause}
                ORDER BY created_at ASC, id ASC
                """,
                tuple(document_scope_params),
            )
            bundles["generated_images"] = _export_rows(
                cur,
                f"""
                SELECT
                    id, asset_id, project_id, thread_id, user_id,
                    src_url, prompt, model, created_at, updated_at, deleted_at
                FROM generated_images
                WHERE {document_scope_clause}
                ORDER BY created_at ASC, id ASC
                """,
                tuple(document_scope_params),
            )

            for family in (
                "uploaded_documents",
                "generated_documents",
                "uploaded_images",
                "generated_images",
            ):
                project_ids = _append_unique(
                    project_ids,
                    [
                        row.get("project_id")
                        for row in bundles[family]
                        if row.get("project_id") is not None
                    ],
                )

            asset_ids = _append_unique(
                [],
                [
                    row.get("asset_id")
                    for row in bundles["uploaded_documents"]
                    + bundles["uploaded_images"]
                    + bundles["generated_images"]
                    if row.get("asset_id") is not None
                ],
            )

            media_scope_clause, media_scope_params = _export_scope_clause(
                ("user_id = %s", user_id),
                (
                    "thread_id = ANY(%s)",
                    [t for t in thread_ids if t is not None],
                ),
                ("project_id = ANY(%s)", project_ids),
                ("id = ANY(%s)", asset_ids),
            )
            bundles["media_assets"] = _export_rows(
                cur,
                f"""
                SELECT
                    id, project_id, thread_id, user_id, media_kind,
                    provenance, source_tag, content_hash,
                    deterministic_id, normalized_slug, system_name,
                    storage_prefix, src_url, mime_type, filesize,
                    ingested_at, deleted_at
                FROM media_assets
                WHERE {media_scope_clause}
                ORDER BY ingested_at ASC, id ASC
                """,
                tuple(media_scope_params),
            )

            project_ids = _append_unique(
                project_ids,
                [
                    row.get("project_id")
                    for row in bundles["media_assets"]
                    if row.get("project_id") is not None
                ],
            )
            asset_ids = _append_unique(
                asset_ids,
                [
                    row.get("id")
                    for row in bundles["media_assets"]
                    if row.get("id") is not None
                ],
            )

            bundles["media_aliases"] = (
                _export_rows(
                    cur,
                    """
                    SELECT
                        id, asset_id, alias, alias_normalized,
                        alias_type, created_at
                    FROM media_aliases
                    WHERE asset_id = ANY(%s)
                    ORDER BY created_at ASC, id ASC
                    """,
                    ([asset_id for asset_id in asset_ids if asset_id is not None],),
                )
                if asset_ids
                else []
            )

            bundles["thread_documents"] = (
                _export_rows(
                    cur,
                    """
                    SELECT id, thread_id, document_id, relation, created_at
                    FROM thread_documents
                    WHERE thread_id = ANY(%s)
                    ORDER BY created_at ASC, id ASC
                    """,
                    ([thread_id for thread_id in thread_ids if thread_id is not None],),
                )
                if thread_ids
                else []
            )

            bundles["project_document_links"] = (
                _export_rows(
                    cur,
                    """
                    SELECT
                        id, project_id, document_id, document_type,
                        is_enabled, attached_at, attached_by
                    FROM project_document_links
                    WHERE project_id = ANY(%s)
                    ORDER BY attached_at ASC, id ASC
                    """,
                    (
                        [
                            project_id
                            for project_id in project_ids
                            if project_id is not None
                        ],
                    ),
                )
                if project_ids
                else []
            )

            bundles["extension_proposals"] = _export_rows(
                cur,
                """
                SELECT
                    proposal_id, account_id, project_id, profile_id,
                    source_thread_id, source_message_id,
                    target_surface_token, scope_token, status_token,
                    requested_permissions_json, declared_dependencies_json,
                    rollback_metadata_json, test_evidence_json,
                    manifest_json, created_at, updated_at
                FROM agent_extension_proposals
                WHERE account_id = %s
                ORDER BY created_at ASC, proposal_id ASC
                """,
                (user_id,),
            )

            bundles["extension_install_gate_decisions"] = _export_rows(
                cur,
                """
                SELECT
                    decision_id, account_id, proposal_id, decision_token,
                    reason, notes_json, requested_permissions_json,
                    approved_permissions_json, created_at, updated_at
                FROM agent_extension_install_gate_decisions
                WHERE account_id = %s
                ORDER BY created_at ASC, decision_id ASC
                """,
                (user_id,),
            )

            bundles["extension_registry_entries"] = _export_rows(
                cur,
                """
                SELECT
                    registry_id, account_id, proposal_id, decision_id,
                    project_id, profile_id, source_thread_id,
                    source_message_id, target_surface_token, scope_token,
                    status_token, requested_permissions_json,
                    approved_permissions_json, manifest_snapshot_json,
                    registration_metadata_json, provenance_class_token,
                    provenance_json, created_at, updated_at
                FROM agent_extension_registry_entries
                WHERE account_id = %s
                ORDER BY created_at ASC, registry_id ASC
                """,
                (user_id,),
            )

            bundles["extension_install_bindings"] = _export_rows(
                cur,
                """
                SELECT
                    binding_id, account_id, registry_entry_id, proposal_id,
                    scope_token, project_id, profile_id,
                    account_scope_target_id, binding_status_token,
                    bind_reason, bind_notes_json, bind_metadata_json,
                    unbind_metadata_json, source_thread_id,
                    source_message_id, created_at, updated_at, unbound_at
                FROM agent_extension_install_bindings
                WHERE account_id = %s
                ORDER BY created_at ASC, binding_id ASC
                """,
                (user_id,),
            )

            bundles["persona_profiles"] = _export_rows(
                cur,
                """
                SELECT p.id, p.current_revision, p.created_at, p.updated_at
                FROM persona_profiles AS p
                JOIN persona_profile_bindings AS b ON b.profile_id = p.id
                WHERE b.owner_account_id = %s
                ORDER BY p.created_at ASC, p.id ASC
                """,
                (user_id,),
            )
            bundles["persona_profile_revisions"] = _export_rows(
                cur,
                """
                SELECT
                    r.profile_id, r.revision, r.api_version,
                    r.manifest_json, r.created_at
                FROM persona_profile_revisions AS r
                JOIN persona_profile_bindings AS b
                  ON b.profile_id = r.profile_id
                WHERE b.owner_account_id = %s
                ORDER BY r.profile_id ASC, r.revision ASC
                """,
                (user_id,),
            )
            bundles["persona_profile_bindings"] = _export_rows(
                cur,
                """
                SELECT
                    profile_id, owner_account_id, created_at, updated_at
                FROM persona_profile_bindings
                WHERE owner_account_id = %s
                ORDER BY created_at ASC, profile_id ASC
                """,
                (user_id,),
            )

            if include_unified_memory:
                bundles["persona_subjects"] = _export_rows(
                    cur,
                    """
                    SELECT
                        persona_subject_id, user_id, display_name_snapshot,
                        lifecycle, created_at, updated_at
                    FROM persona_subjects
                    WHERE user_id = %s
                    ORDER BY persona_subject_id ASC
                    """,
                    (user_id,),
                )
                bundles["persona_subject_bindings"] = _export_rows(
                    cur,
                    """
                    SELECT
                        b.binding_id, b.persona_subject_id,
                        b.subject_user_id, b.source_account_id,
                        b.ref_kind, b.ref_id, b.valid_from,
                        b.valid_until, b.created_at
                    FROM persona_subject_bindings AS b
                    JOIN persona_subjects AS s
                      ON s.persona_subject_id = b.persona_subject_id
                     AND s.user_id = b.subject_user_id
                    WHERE b.subject_user_id = %s
                      AND b.source_account_id = %s
                      AND s.user_id = %s
                    ORDER BY
                        b.persona_subject_id ASC,
                        b.valid_from ASC,
                        b.binding_id ASC
                    """,
                    (user_id, user_id, user_id),
                )
                bundles["memory_records"] = _export_rows(
                    cur,
                    """
                    SELECT
                        memory_id, user_id, project_id, semantic_species,
                        text_content, fact_key, fact_value, fact_confidence,
                        reviewed_at, activated_at, pinned, held, extensions,
                        review_state, lifecycle_state,
                        created_at, updated_at
                    FROM memory_records
                    WHERE user_id = %s
                    ORDER BY memory_id ASC
                    """,
                    (user_id,),
                )
                bundles["memory_persona_links"] = _export_rows(
                    cur,
                    """
                    SELECT
                        link_id, memory_id, user_id, persona_subject_id,
                        persona_user_id, link_kind, created_at
                    FROM memory_persona_links
                    WHERE user_id = %s
                      AND persona_user_id = %s
                    ORDER BY
                        memory_id ASC,
                        persona_subject_id ASC,
                        link_kind ASC,
                        link_id ASC
                    """,
                    (user_id, user_id),
                )
                bundles["memory_provenance"] = _export_rows(
                    cur,
                    """
                    SELECT
                        provenance_id, memory_id, user_id, source_system,
                        source_record_id, source_thread_id,
                        source_message_id, source_import_job_id,
                        source_export_fingerprint, source_subject_kind,
                        source_subject_id, is_imported, extensions, created_at
                    FROM memory_provenance
                    WHERE user_id = %s
                    ORDER BY memory_id ASC, provenance_id ASC
                    """,
                    (user_id,),
                )
                bundles["memory_revisions"] = _export_rows(
                    cur,
                    """
                    SELECT
                        revision_id, memory_id, user_id, revision_number,
                        old_text_content, new_text_content, created_at
                    FROM memory_revisions
                    WHERE user_id = %s
                    ORDER BY memory_id ASC, revision_number ASC,
                             revision_id ASC
                    """,
                    (user_id,),
                )
                # UMS-05C10A-P: ordinary-memory review-transition history.
                # Deterministic export ordering, independent of the content
                # revision family.
                bundles["memory_review_revisions"] = _export_rows(
                    cur,
                    """
                    SELECT
                        review_revision_id, memory_id, user_id,
                        revision_number, old_review_state, new_review_state,
                        actor_account_id, created_at
                    FROM memory_review_revisions
                    WHERE user_id = %s
                    ORDER BY memory_id ASC, revision_number ASC,
                             review_revision_id ASC
                    """,
                    (user_id,),
                )

                # UMS-05C10B-P: ordinary-memory lifecycle-transition history.
                # old_lifecycle_state preserves the pre-retirement posture
                # required by the restore contract.
                bundles["memory_lifecycle_revisions"] = _export_rows(
                    cur,
                    """
                    SELECT
                        lifecycle_revision_id, memory_id, user_id,
                        revision_number, old_lifecycle_state,
                        new_lifecycle_state, created_at
                    FROM memory_lifecycle_revisions
                    WHERE user_id = %s
                    ORDER BY memory_id ASC, revision_number ASC,
                             lifecycle_revision_id ASC
                    """,
                    (user_id,),
                )

                # UMS-11: permanent-erasure suppression state. Exports only
                # the minimum non-content fields; the erased canonical memory
                # and all of its content-bearing history are gone by the time
                # a tombstone exists, so nothing purged can reappear here.
                bundles["memory_purge_tombstones"] = _export_rows(
                    cur,
                    """
                    SELECT
                        purge_receipt_id, user_id,
                        purged_record_fingerprint,
                        source_system, source_entity_kind,
                        source_atom_fingerprint, purged_at, suppress_reimport
                    FROM memory_purge_tombstones
                    WHERE user_id = %s
                    ORDER BY purge_receipt_id ASC
                    """,
                    (user_id,),
                )

                project_ids = _append_unique(
                    project_ids,
                    [
                        row.get("project_id")
                        for row in bundles["memory_records"]
                        if row.get("project_id") is not None
                    ],
                )

            # Canonical Project ownership is required persisted state
            # (ADR-081) and the canonical restore reads it explicitly. The
            # default bundle path selected candidate Projects by reachability
            # alone, which both dropped the owner column and could reach a
            # Project owned by another account. Select the canonical owner
            # here and refuse the export when a reachable candidate is not
            # owned by the exporting account, rather than exporting foreign
            # Project metadata or silently producing an incomplete graph.
            project_scope = [
                project_id for project_id in project_ids if project_id is not None
            ]
            if (
                sources
                or groups
                or include_import_project_lifecycle
                or native_origin_archive
                or bool(structured_snapshots)
            ):
                bundles["projects"] = _export_rows(
                    cur,
                    """
                    SELECT id, user_id, name, description, icon, identity_depth,
                           created_at, updated_at, system_role, archived_at
                    FROM projects WHERE user_id = %s OR id = ANY(%s)
                    ORDER BY id
                    """,
                    (user_id, project_scope),
                )
                _require_canonical_project_ownership(bundles["projects"], owner=user_id)
            elif include_unified_memory:
                bundles["projects"] = (
                    _export_rows(
                        cur,
                        """
                        SELECT
                            id, user_id, name, description, icon,
                            identity_depth, created_at, updated_at
                        FROM projects
                        WHERE user_id = %s
                          AND id = ANY(%s)
                        ORDER BY id ASC
                        """,
                        (user_id, project_scope),
                    )
                    if project_scope
                    else []
                )
            else:
                bundles["projects"] = (
                    _export_rows(
                        cur,
                        """
                        SELECT
                            id, user_id, name, description, icon,
                            identity_depth, created_at, updated_at
                        FROM projects
                        WHERE id = ANY(%s)
                        ORDER BY id ASC
                        """,
                        (project_scope,),
                    )
                    if project_scope
                    else []
                )
                _require_canonical_project_ownership(bundles["projects"], owner=user_id)

            return bundles
    finally:
        try:
            conn.close()
        except Exception as conn_err:
            logger.debug(
                "Failed to close account export bundle connection: %s",
                conn_err,
                exc_info=True,
            )


def _bundle_family_rows(
    user_id: str, family: str, *, include_unified_memory: bool = False
) -> list[dict[str, Any]]:
    bundle = fetch_account_export_bundle_for_user(
        user_id, include_unified_memory=include_unified_memory
    )
    return bundle.get(family, [])


def fetch_account_export_projects_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    # Force include_unified_memory=True so the bundle's projects SELECT
    # carries the canonical owner column; projects.user_id is required
    # persisted state and must survive the v4 round trip.
    return _bundle_family_rows(user_id, "projects", include_unified_memory=True)


def fetch_account_export_chat_threads_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "chat_threads")


def fetch_account_export_chat_messages_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    # Force include_unified_memory=True so the bundle's chat_messages SELECT
    # carries the canonical owner column; chat_messages.user_id is required
    # persisted state and must survive the v4 round trip.
    return _bundle_family_rows(user_id, "chat_messages", include_unified_memory=True)


def fetch_account_export_uploaded_documents_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "uploaded_documents")


def fetch_account_export_generated_documents_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "generated_documents")


def fetch_account_export_uploaded_images_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "uploaded_images")


def fetch_account_export_generated_images_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "generated_images")


def fetch_account_export_media_assets_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "media_assets")


def fetch_account_export_media_aliases_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "media_aliases")


def fetch_account_export_thread_documents_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "thread_documents")


def fetch_account_export_project_document_links_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "project_document_links")


def fetch_account_export_extension_proposals_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "extension_proposals")


def fetch_account_export_extension_install_gate_decisions_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "extension_install_gate_decisions")


def fetch_account_export_extension_registry_entries_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "extension_registry_entries")


def fetch_account_export_extension_install_bindings_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "extension_install_bindings")


def fetch_account_export_persona_profiles_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "persona_profiles")


def fetch_account_export_persona_profile_revisions_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "persona_profile_revisions")


def fetch_account_export_persona_profile_bindings_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _bundle_family_rows(user_id, "persona_profile_bindings")


def _unified_memory_bundle_family_rows(
    user_id: str, family: str
) -> list[dict[str, Any]]:
    bundle = fetch_account_export_bundle_for_user(
        user_id,
        include_unified_memory=True,
    )
    return bundle.get(family, [])


def fetch_account_export_persona_subjects_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _unified_memory_bundle_family_rows(user_id, "persona_subjects")


def fetch_account_export_persona_subject_bindings_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _unified_memory_bundle_family_rows(user_id, "persona_subject_bindings")


def fetch_account_export_memory_records_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _unified_memory_bundle_family_rows(user_id, "memory_records")


def fetch_account_export_memory_persona_links_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _unified_memory_bundle_family_rows(user_id, "memory_persona_links")


def fetch_account_export_memory_provenance_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _unified_memory_bundle_family_rows(user_id, "memory_provenance")


def fetch_account_export_memory_revisions_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    return _unified_memory_bundle_family_rows(user_id, "memory_revisions")


def fetch_account_export_memory_review_revisions_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    """UMS-05C10A-P: ordinary-memory review-transition history rows."""
    return _unified_memory_bundle_family_rows(user_id, "memory_review_revisions")


def fetch_account_export_memory_purge_tombstones_for_user(
    user_id: str,
) -> list[dict[str, Any]]:
    """UMS-11: permanent-erasure suppression tombstone rows.

    Only the minimum non-content fields are ever selected. There is no
    query path from this reader to purged memory content, because by the
    time a tombstone exists the erased canonical row and all of its
    content-bearing history are already gone.
    """
    return _unified_memory_bundle_family_rows(user_id, "memory_purge_tombstones")


def iter_account_export_payloads_for_user(
    user_id: str,
    *,
    include_unified_memory: bool = False,
):
    bundle = fetch_account_export_bundle_for_user(
        user_id,
        include_unified_memory=include_unified_memory,
    )
    payload_order = (
        (
            "projects",
            "entities/projects.json",
            "fetch_account_export_projects_for_user",
        ),
        (
            "chat_threads",
            "entities/chat_threads.json",
            "fetch_account_export_chat_threads_for_user",
        ),
        (
            "chat_messages",
            "entities/chat_messages.json",
            "fetch_account_export_chat_messages_for_user",
        ),
        (
            "uploaded_documents",
            "entities/uploaded_documents.json",
            "fetch_account_export_uploaded_documents_for_user",
        ),
        (
            "generated_documents",
            "entities/generated_documents.json",
            "fetch_account_export_generated_documents_for_user",
        ),
        (
            "uploaded_images",
            "entities/uploaded_images.json",
            "fetch_account_export_uploaded_images_for_user",
        ),
        (
            "generated_images",
            "entities/generated_images.json",
            "fetch_account_export_generated_images_for_user",
        ),
        (
            "media_assets",
            "entities/media_assets.json",
            "fetch_account_export_media_assets_for_user",
        ),
        (
            "media_aliases",
            "entities/media_aliases.json",
            "fetch_account_export_media_aliases_for_user",
        ),
        (
            "thread_documents",
            "entities/thread_documents.json",
            "fetch_account_export_thread_documents_for_user",
        ),
        (
            "project_document_links",
            "entities/project_document_links.json",
            "fetch_account_export_project_document_links_for_user",
        ),
        (
            "extension_proposals",
            "entities/extension_proposals.json",
            "fetch_account_export_extension_proposals_for_user",
        ),
        (
            "extension_install_gate_decisions",
            "entities/extension_install_gate_decisions.json",
            "fetch_account_export_extension_install_gate_decisions_for_user",
        ),
        (
            "extension_registry_entries",
            "entities/extension_registry_entries.json",
            "fetch_account_export_extension_registry_entries_for_user",
        ),
        (
            "extension_install_bindings",
            "entities/extension_install_bindings.json",
            "fetch_account_export_extension_install_bindings_for_user",
        ),
        (
            "persona_profiles",
            "entities/persona_profiles.json",
            "fetch_account_export_persona_profiles_for_user",
        ),
        (
            "persona_profile_revisions",
            "entities/persona_profile_revisions.json",
            "fetch_account_export_persona_profile_revisions_for_user",
        ),
        (
            "persona_profile_bindings",
            "entities/persona_profile_bindings.json",
            "fetch_account_export_persona_profile_bindings_for_user",
        ),
    )
    if include_unified_memory:
        payload_order += (
            (
                "persona_subjects",
                "entities/persona_subjects.json",
                "fetch_account_export_persona_subjects_for_user",
            ),
            (
                "persona_subject_bindings",
                "entities/persona_subject_bindings.json",
                "fetch_account_export_persona_subject_bindings_for_user",
            ),
            (
                "memory_records",
                "entities/memory_records.json",
                "fetch_account_export_memory_records_for_user",
            ),
            (
                "memory_persona_links",
                "entities/memory_persona_links.json",
                "fetch_account_export_memory_persona_links_for_user",
            ),
            (
                "memory_provenance",
                "entities/memory_provenance.json",
                "fetch_account_export_memory_provenance_for_user",
            ),
            (
                "memory_revisions",
                "entities/memory_revisions.json",
                "fetch_account_export_memory_revisions_for_user",
            ),
            (
                "memory_review_revisions",
                "entities/memory_review_revisions.json",
                "fetch_account_export_memory_review_revisions_for_user",
            ),
            (
                "memory_lifecycle_revisions",
                "entities/memory_lifecycle_revisions.json",
                "fetch_account_export_memory_lifecycle_revisions_for_user",
            ),
            (
                "memory_purge_tombstones",
                "entities/memory_purge_tombstones.json",
                "fetch_account_export_memory_purge_tombstones_for_user",
            ),
        )
    for family, path, _reader_name in payload_order:
        yield family, path, bundle.get(family, [])


# ---- Bind account-export reader entrypoints as PgDB instance methods ----
#
# The production account exporter (``guardian.services.account_export``)
# discovers its per-user reader functions via ``getattr(db, ...)`` on whatever
# object the production route hands it. The historical module-level readers
# resolve their connection through ``_resolve_dsn()``, which only reads from
# the environment and is unaware of a ``PgDB`` instance's bound DSN.
#
# To let production routes pass a ``PgDB`` instance (so the exporter reads
# through that instance's DSN/connection authority), the reader entrypoints
# are mirrored as instance methods on ``PgDB``. The wrappers preserve the
# existing module-level fetchers verbatim; they only re-route the connection
# source through ``self.dsn`` for the duration of the call by temporarily
# overriding ``_resolve_dsn``.
def _pgdb_account_export_dsn_override(self, module_fn, /, *args, **kwargs):
    """Run ``module_fn`` with ``_resolve_dsn`` temporarily returning ``self.dsn``."""
    original = _resolve_dsn
    globals()["_resolve_dsn"] = lambda: self.dsn
    try:
        return module_fn(*args, **kwargs)
    finally:
        globals()["_resolve_dsn"] = original


def _make_pgdb_account_export_instance_method(name):
    module_fn = globals()[name]

    def wrapper(self, *args, **kwargs):
        if name == "fetch_account_export_bundle_for_user":
            return module_fn(*args, _dsn=self.dsn, **kwargs)
        return _pgdb_account_export_dsn_override(self, module_fn, *args, **kwargs)

    wrapper.__name__ = name
    wrapper.__qualname__ = f"PgDB.{name}"
    wrapper.__doc__ = module_fn.__doc__
    return wrapper


for _pgdb_account_export_fetcher_name in (
    "fetch_account_export_bundle_for_user",
    "iter_account_export_payloads_for_user",
    "fetch_account_export_projects_for_user",
    "fetch_account_export_chat_threads_for_user",
    "fetch_account_export_chat_messages_for_user",
):
    setattr(
        PgDB,
        _pgdb_account_export_fetcher_name,
        _make_pgdb_account_export_instance_method(_pgdb_account_export_fetcher_name),
    )

del _pgdb_account_export_fetcher_name
