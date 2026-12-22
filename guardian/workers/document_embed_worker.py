"""Document embedding worker for queued document embed tasks."""

from __future__ import annotations

import hashlib
import json
import logging
import multiprocessing
import os
import signal
import select
import socket
import struct
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy import and_, case, create_engine, or_, select as sql_select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from guardian.config.db_defaults import DEFAULT_PG_DSN
from guardian.core.db import GuardianDB
from guardian.core.config import get_settings, resolve_vector_store_runtime
from guardian.core.chat_postgres_deadline import (
    connect_with_query_bounds,
    postgres_operation_scope,
)
from guardian.db.models import UploadedDocument
from guardian.queue.document_embed_queue import (
    QUEUE_NAME,
    dequeue_document_embed_bounded as dequeue_document_embed,
)
from guardian.protocol_tokens import EmbeddingLifecycleStatus
from guardian.services.document_chunking import DocumentChunk, chunk_document_text
from guardian.services.structured_content_store import MIME as STRUCTURED_MIME
from guardian.vector.store import VectorStore

logger = logging.getLogger(__name__)
_shutdown_requested = False
# Preparation and terminal transactions each get one physical ten-second budget.
# Child reap gets five seconds; idle transport gets two. Compose reserves 40s
# around the maximum 600s execution interval and an additional strict 5s slack.
DOCUMENT_EMBED_FINALIZATION_MARGIN_SECONDS = 40
_DATABASE_OPERATION_SECONDS = 10
_CHILD_REAP_SECONDS = 5

# Sweeper defaults. The worker owns recovery for documents abandoned in
# 'processing' by a killed embed process; no separate service is required.
DEFAULT_STALE_PROCESSING_SECONDS = 900.0
DEFAULT_SWEEP_INTERVAL_SECONDS = 60.0
DEFAULT_SWEEP_BATCH_LIMIT = 50

# Terminal reasons recorded on documents abandoned in 'processing'.
# Recovery is intentionally NOT a re-embed: the document embed path writes
# vector chunks under freshly generated identifiers, so a repeated embed of
# the same document duplicates chunks instead of replacing them.
ABANDONED_PROCESSING_REASON = "document_embed_abandoned_processing"
ABANDONED_PROCESSING_NO_TEXT_REASON = "document_embed_abandoned_parsed_text_missing"


class _WriterNotReaped(RuntimeError):
    """Terminal persistence is forbidden while the document writer survives."""


class _DocumentChannel:
    """Private JSON channel with physical socket deadlines, including writes."""

    def __init__(self, transport: socket.socket) -> None:
        self.transport = transport
        self.deadline: float | None = None

    def _apply_deadline(self) -> None:
        if self.deadline is not None:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("document_embed_execution_bound_exceeded")
            self.transport.settimeout(remaining)

    def send(self, value) -> None:
        self._apply_deadline()
        raw = json.dumps(value).encode()
        self._apply_deadline()
        self.transport.sendall(struct.pack("!I", len(raw)) + raw)

    def _read(self, count: int) -> bytes:
        data = bytearray()
        while len(data) < count:
            self._apply_deadline()
            chunk = self.transport.recv(count - len(data))
            if not chunk:
                raise EOFError
            data.extend(chunk)
        return bytes(data)

    def recv(self):
        size = struct.unpack("!I", self._read(4))[0]
        return json.loads(self._read(size))

    def poll(self, timeout: float) -> bool:
        return bool(select.select([self.transport], [], [], timeout)[0])

    def close(self) -> None:
        self.transport.close()


class _DocumentDB:
    """Worker-local ORM sessions using the existing physically bounded driver."""

    def __init__(self, db_url: str) -> None:
        dsn = "postgresql://" + db_url.split("://", 1)[1]
        self.engine = create_engine(
            "postgresql+psycopg://",
            creator=lambda: connect_with_query_bounds(dsn),
            poolclass=NullPool,
        )
        self.get_session = sessionmaker(
            bind=self.engine, autoflush=False, autocommit=False,
        )


def _chunks(doc):
    if "passages" in doc:
        return [DocumentChunk(i, text) for i, text in enumerate(doc["passages"])]
    return chunk_document_text(doc["parsed_text"])


def _embed_document(doc: dict[str, Any], factory: Callable[[], Any]) -> None:
    vector_writer = factory()
    chunks = _chunks(doc)
    if not chunks:
        raise ValueError("no_chunks")
    _write_document_chunks(
        vector_writer, [chunk.text for chunk in chunks],
        _build_chunk_metadata(doc, chunks),
    )


def _embedding_child(connection, factory) -> None:
    # Container stop signals belong to the parent. Child termination is explicit
    # SIGKILL followed by reap, never a cooperative Python/native cancellation.
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    store = None
    try:
        while True:
            doc = connection.recv()
            if doc is None:
                return
            try:
                if store is None:
                    store = factory()
                if doc != "initialize":
                    _embed_document(doc, lambda: store)
                connection.send((True, None))
            except BaseException as exc:
                connection.send((False, (str(exc) or type(exc).__name__)[:1024]))
    except (EOFError, BrokenPipeError):
        return
    finally:
        connection.close()


class _BoundedEmbedding:
    """One private document writer; preserves the existing in-memory FAISS store."""

    def __init__(self, timeout: float, factory=VectorStore) -> None:
        self.timeout = timeout
        self.factory = factory
        self.backend = resolve_vector_store_runtime().backend
        self.process = None
        self.connection = None

    def close(self) -> None:
        process = self.process
        if process is None:
            return
        if process.is_alive():
            try:
                process.kill()
            except ProcessLookupError:
                pass  # Already exited; join still confirms kernel reap.
        process.join(_CHILD_REAP_SECONDS)
        if process.is_alive():
            # Do not acknowledge a terminal document while its writer exists.
            raise _WriterNotReaped("document_embed_writer_not_reaped")
        logger.info(
            "document_embed_writer_reaped pid=%s exitcode=%s",
            process.pid, process.exitcode,
        )
        process.close()
        self.connection.close()
        self.process = self.connection = None

    def initialize(self) -> None:
        self("initialize")

    def __call__(self, doc: dict[str, Any] | str) -> None:
        try:
            self._run(doc)
        except TimeoutError:
            self.close()
            raise TimeoutError("document_embed_execution_bound_exceeded") from None
        except BaseException:
            self.close()
            raise

    def _run(self, doc: dict[str, Any] | str) -> None:
        deadline = time.monotonic() + self.timeout
        if self.process is None:
            context = multiprocessing.get_context("spawn")
            parent_socket, child_socket = socket.socketpair()
            self.connection = _DocumentChannel(parent_socket)
            child_connection = _DocumentChannel(child_socket)
            self.process = context.Process(
                target=_embedding_child, args=(child_connection, self.factory),
                daemon=True,
            )
            self.process.start()
            child_connection.close()
        self.connection.deadline = deadline
        try:
            self.connection.send(doc)
        except TimeoutError:
            raise TimeoutError("document_embed_execution_bound_exceeded") from None
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.close()
                raise TimeoutError("document_embed_execution_bound_exceeded")
            if self.connection.poll(min(remaining, 0.05)):
                try:
                    ok, error = self.connection.recv()
                except EOFError:
                    self.close()
                    raise RuntimeError("document_embed_writer_exited") from None
                # Reap on shutdown, success or failure before terminal commit.
                # Otherwise a completed child waits only for the NEXT document;
                # no model/vector call for this document remains on its stack.
                if self.backend == "chroma" or _shutdown_requested or not ok:
                    self.close()
                if not ok:
                    raise RuntimeError(error)
                return
            if not self.process.is_alive():
                self.close()
                raise RuntimeError("document_embed_writer_exited")


def _request_shutdown(signum: int, _frame: Any) -> None:
    global _shutdown_requested
    # Repeated signals leave the active job owned by this worker.
    _shutdown_requested = True


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _get_db() -> GuardianDB:
    db_url = os.getenv("DATABASE_URL") or DEFAULT_PG_DSN
    return _DocumentDB(db_url)


def _load_document(db: GuardianDB, doc_id: str) -> dict[str, Any] | None:
    with db.get_session() as session:
        doc = session.query(UploadedDocument).filter_by(id=doc_id).first()
        if not doc:
            return None
        derived = {}
        if getattr(doc, "mime_type", None) == STRUCTURED_MIME:
            from guardian.services.structured_content_retrieval import Scope

            try:
                projection = Scope(
                    session, doc.user_id, doc.project_id, indexing=True
                ).project(doc.id)
            except (OSError, ValueError):
                return None
            derived = {
                "snapshot_id": projection.snapshot_id,
                "passages": projection.texts(),
                "paths": list(projection.passages),
                "thread_id": None,
            }
        return {
            "id": doc.id,
            "asset_id": doc.asset_id,
            "parsed_text": doc.parsed_text,
            "filename": doc.filename,
            "user_id": doc.user_id,
            "project_id": doc.project_id,
            "thread_id": doc.thread_id,
            "embedding_status": doc.embedding_status,
            **derived,
        }


def _update_status(
    db: GuardianDB,
    doc_id: str,
    *,
    status: str,
    error: str | None,
    started_at: datetime | None,
    completed_at: datetime | None,
) -> None:
    with postgres_operation_scope(_DATABASE_OPERATION_SECONDS), db.get_session() as session:
        changed = session.query(UploadedDocument).filter_by(id=doc_id).update(
            {
                UploadedDocument.embedding_status: status,
                UploadedDocument.embedding_error: error,
                UploadedDocument.embedding_started_at: started_at,
                UploadedDocument.embedding_completed_at: completed_at,
            }
        )
        if changed != 1:
            raise RuntimeError("document_embed_terminal_row_missing")
        session.commit()


def _sweep_settings(settings: Any) -> tuple[float, float, int]:
    """Read sweeper settings defensively so partial settings stubs stay valid."""
    stale = float(
        getattr(settings, "DOCUMENT_EMBED_STALE_SECONDS", DEFAULT_STALE_PROCESSING_SECONDS)
    )
    interval = float(
        getattr(settings, "DOCUMENT_EMBED_SWEEP_INTERVAL_SECONDS", DEFAULT_SWEEP_INTERVAL_SECONDS)
    )
    limit = int(
        getattr(settings, "DOCUMENT_EMBED_SWEEP_BATCH_LIMIT", DEFAULT_SWEEP_BATCH_LIMIT)
    )
    return stale, interval, limit


def _abandoned_processing_statement(
    claims: list[tuple[str, datetime]],
    *,
    completed_at: datetime,
):
    """Build the atomic compare-and-set UPDATE for abandoned claims.

    The claim timestamp is part of the predicate, so a document that a live
    worker re-claimed after the candidate read is never clobbered.
    """
    predicate = or_(
        *[
            and_(
                UploadedDocument.id == doc_id,
                UploadedDocument.embedding_started_at == started_at,
            )
            for doc_id, started_at in claims
        ]
    )
    return (
        update(UploadedDocument)
        .where(
            UploadedDocument.embedding_status
            == EmbeddingLifecycleStatus.PROCESSING.value,
            predicate,
        )
        .values(
            embedding_status=EmbeddingLifecycleStatus.FAILED.value,
            embedding_error=case(
                (
                    or_(
                        UploadedDocument.parsed_text.is_(None),
                        UploadedDocument.parsed_text == "",
                    ),
                    ABANDONED_PROCESSING_NO_TEXT_REASON,
                ),
                else_=ABANDONED_PROCESSING_REASON,
            ),
            embedding_completed_at=completed_at,
        )
        .returning(UploadedDocument.id)
        .execution_options(synchronize_session=False)
    )


def sweep_abandoned_processing_documents(
    db: GuardianDB,
    *,
    stale_after_seconds: float,
    batch_limit: int = DEFAULT_SWEEP_BATCH_LIMIT,
    now: datetime | None = None,
) -> list[str]:
    """Terminally fail documents abandoned in 'processing' by a killed worker.

    The sweeper is bounded by ``batch_limit`` and idempotent: a document that
    is no longer claimed (re-claimed, already terminal) is never touched.
    """
    if batch_limit <= 0:
        return []
    moment = now or _utc_now()
    cutoff = moment - timedelta(seconds=stale_after_seconds)
    with postgres_operation_scope(_DATABASE_OPERATION_SECONDS), db.get_session() as session:
        candidates = session.execute(
            sql_select(
                UploadedDocument.id,
                UploadedDocument.embedding_started_at,
            )
            .where(
                UploadedDocument.embedding_status
                == EmbeddingLifecycleStatus.PROCESSING.value,
                UploadedDocument.embedding_started_at.isnot(None),
                UploadedDocument.embedding_started_at < cutoff,
            )
            .order_by(UploadedDocument.embedding_started_at.asc())
            .limit(batch_limit)
        ).all()
        if not candidates:
            return []
        claims = [(row[0], row[1]) for row in candidates]
        result = session.execute(
            _abandoned_processing_statement(claims, completed_at=moment)
        )
        failed_ids = [row[0] for row in result.fetchall()]
        session.commit()
    if failed_ids:
        logger.warning(
            "[document-embed] abandoned processing documents failed ids=%s "
            "stale_after_seconds=%s",
            ",".join(str(doc_id) for doc_id in failed_ids),
            stale_after_seconds,
        )
    return failed_ids


def _run_abandoned_processing_sweep(
    db: GuardianDB,
    *,
    stale_after_seconds: float,
    batch_limit: int,
) -> list[str]:
    """Run one sweep pass; a sweep failure must never stop the worker."""
    try:
        return sweep_abandoned_processing_documents(
            db,
            stale_after_seconds=stale_after_seconds,
            batch_limit=batch_limit,
        )
    except Exception as exc:  # pragma: no cover - defensive worker guard
        logger.warning(
            "[document-embed] abandoned processing sweep failed: %s",
            type(exc).__name__,
        )
        return []


def _build_chunk_metadata(
    doc: dict[str, Any],
    chunks: list,
) -> list[dict[str, Any]]:
    # Build base metadata with original values, then filter out None keys
    # ChromaDB doesn't accept null values in metadata
    base = {
        "source": "document",
        "filename": doc.get("filename"),
        "doc_id": doc.get("id"),
        "media_asset_id": doc.get("asset_id"),
        "user_id": doc.get("user_id"),
        "project_id": doc.get("project_id"),
        "thread_id": doc.get("thread_id"),
        "timestamp": _utc_now().isoformat(),
    }
    # Filter out None-valued keys - ChromaDB requires non-null primitives
    base = {k: v for k, v in base.items() if v is not None}

    # Ensure numeric fields are proper types when present
    if "project_id" in base and base["project_id"] is not None:
        base["project_id"] = int(base["project_id"])
    if "thread_id" in base and base["thread_id"] is not None:
        base["thread_id"] = int(base["thread_id"])

    metas = [
        {
            **base,
            "chunk_index": getattr(chunk, "index", index),
            "chunk_count": len(chunks),
        }
        for index, chunk in enumerate(chunks)
    ]
    if "paths" in doc:
        for meta, path in zip(metas, doc["paths"], strict=True):
            meta.update(structured_path=path, snapshot_id=doc["snapshot_id"])
    return metas


def _index_item(text, meta):
    item = {"text": text, "meta": meta}
    if "structured_path" in meta:
        # Chroma upserts the same snapshot-local passage on regeneration.
        identity = [
            meta[k] for k in ("user_id", "snapshot_id", "doc_id", "structured_path")
        ]
        item["id"] = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    return item


def _write_document_chunks(
    vector_writer: Any,
    chunk_texts: list[str],
    chunk_metas: list[dict[str, Any]],
) -> None:
    if hasattr(vector_writer, "add_texts"):
        vector_writer.add_texts(
            [_index_item(text, meta) for text, meta in zip(chunk_texts, chunk_metas)]
        )
        return
    vector_writer.embed_and_index(chunk_texts, metadatas=chunk_metas)


def process_document_embed_task(
    payload: dict[str, Any] | None,
    *,
    db: GuardianDB | None = None,
    embedder_factory: Callable[[], Any] | None = None,
    execution: Callable[[dict[str, Any]], None] | None = None,
) -> bool:
    if not payload or not isinstance(payload, dict):
        logger.warning("[document-embed] invalid payload=%r", payload)
        return False
    doc_id = str(payload.get("doc_id") or "").strip()
    if not doc_id:
        logger.warning("[document-embed] missing doc_id payload=%r", payload)
        return False

    db = db or _get_db()
    with postgres_operation_scope(_DATABASE_OPERATION_SECONDS):
        doc = _load_document(db, doc_id)
    if not doc:
        logger.warning("[document-embed] doc not found doc_id=%s", doc_id)
        return False
    if doc.get("embedding_status") == EmbeddingLifecycleStatus.READY.value:
        logger.info("[document-embed] already ready doc_id=%s", doc_id)
        return True

    parsed_text = doc.get("parsed_text")
    if "passages" not in doc and (
        not isinstance(parsed_text, str) or not parsed_text.strip()
    ):
        completed_at = _utc_now()
        _update_status(
            db,
            doc_id,
            status=EmbeddingLifecycleStatus.FAILED.value,
            error="parsed_text_missing",
            started_at=None,
            completed_at=completed_at,
        )
        logger.warning("[document-embed] missing parsed text doc_id=%s", doc_id)
        return False

    started_at = _utc_now()
    _update_status(
        db,
        doc_id,
        status=EmbeddingLifecycleStatus.PROCESSING.value,
        error=None,
        started_at=started_at,
        completed_at=None,
    )

    status = EmbeddingLifecycleStatus.FAILED.value
    error: str | None = None
    try:
        if execution is not None:
            execution(doc)
        elif embedder_factory is None:
            vector_writer = VectorStore()
        else:
            vector_writer = embedder_factory()

        if execution is None:
            chunks = _chunks(doc)
            chunk_texts = [chunk.text for chunk in chunks]
            if not chunk_texts:
                raise ValueError("no_chunks")
            chunk_metas = _build_chunk_metadata(doc, chunks)
            _write_document_chunks(vector_writer, chunk_texts, chunk_metas)
        status = EmbeddingLifecycleStatus.READY.value
        error = None
        logger.info(
            "[document-embed] embedded doc_id=%s chunks=%s",
            doc_id,
            "bounded" if execution is not None else len(chunks),
        )
    except _WriterNotReaped:
        raise
    except BaseException as exc:
        error = str(exc) or exc.__class__.__name__
        logger.warning(
            "[document-embed] embedding failed doc_id=%s err=%s",
            doc_id,
            exc,
        )
    completed_at = _utc_now()
    _update_status(
        db, doc_id, status=status, error=error,
        started_at=started_at, completed_at=completed_at,
    )
    logger.info("document_embed_terminal_ack doc_id=%s status=%s", doc_id, status)
    return status == EmbeddingLifecycleStatus.READY.value


def run_forever() -> None:
    global _shutdown_requested
    _shutdown_requested = False
    signal.signal(signal.SIGTERM, _request_shutdown)
    signal.signal(signal.SIGINT, _request_shutdown)
    settings = get_settings()
    timeout = settings.DOCUMENT_EMBED_EXECUTION_TIMEOUT_SECONDS
    stale_seconds, sweep_interval, sweep_batch_limit = _sweep_settings(settings)
    execution = _BoundedEmbedding(timeout)
    logger.info(
        "[document-embed] worker started queue=%s execution_bound_seconds=%s "
        "finalization_margin_seconds=%s",
        QUEUE_NAME, timeout, DOCUMENT_EMBED_FINALIZATION_MARGIN_SECONDS,
    )
    try:
        required = os.getenv("LOCAL_EMBEDDINGS_REQUIRED", "0").strip().lower() in {
            "1", "true", "yes", "on",
        }
        if required:
            try:
                execution.initialize()
            except Exception as exc:
                logger.error(
                    "[document-embed] %s",
                    json.dumps({
                        "event": "document_embed_worker_boot_failure",
                        "queue": QUEUE_NAME,
                        "error": str(exc),
                    }, sort_keys=True),
                )
                raise SystemExit(1) from exc
        # The worker owns recovery for documents abandoned in 'processing'.
        # Sweeping here keeps the Compose topology unchanged: no extra service.
        sweep_db = None
        try:
            sweep_db = _get_db()
        except Exception as exc:
            logger.warning(
                "[document-embed] abandoned processing sweep unavailable: %s",
                type(exc).__name__,
            )
        next_sweep_at = 0.0
        while not _shutdown_requested:
            if sweep_db is not None and time.monotonic() >= next_sweep_at:
                _run_abandoned_processing_sweep(
                    sweep_db,
                    stale_after_seconds=stale_seconds,
                    batch_limit=sweep_batch_limit,
                )
                next_sweep_at = time.monotonic() + sweep_interval
            try:
                payload = dequeue_document_embed(timeout=1)
            except RedisTimeoutError:
                continue
            except Exception as exc:
                logger.warning("[document-embed] dequeue error: %s", type(exc).__name__)
                time.sleep(1.0)
                continue
            if not payload:
                continue
            # A dequeue already in flight when the signal arrives is still
            # owned. Drain this job; never dequeue another after the signal.
            process_document_embed_task(payload, execution=execution)
    finally:
        execution.close()
    logger.info("document_embed_worker_drained")


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    run_forever()
