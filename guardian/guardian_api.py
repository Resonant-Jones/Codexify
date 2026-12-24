"""
guardian_api module
~~~~~~~~~~~~~~~~~~~

Minimal FastAPI application wiring layer for the Guardian backend.

This module is responsible for:
- Creating the FastAPI app instance
- Loading environment configuration
- Initializing database and shared services
- Configuring middleware (CORS, static files)
- Including routers from guardian/routes/
- Wiring startup/shutdown hooks
- Providing a few unique endpoints that don't belong in specific routers

All route logic has been moved to appropriate router modules in guardian/routes/.
Shared dependencies (auth, DB, AI completion) are in guardian/core/dependencies.py.
"""

import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncGenerator, Callable, Dict, Optional
from uuid import uuid4

from fastapi import (
    Body,
    Depends,
    FastAPI,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi import routing as fastapi_routing
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from redis.exceptions import AuthenticationError as RedisAuthenticationError
from redis.exceptions import AuthorizationError as RedisAuthorizationError
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy import exc as sa_exc

# Configure logging early
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from guardian.browser_host.http_adapter import (
    browser_host_attachment_adapter_enabled,
    browser_host_negotiation_adapter_enabled,
    install_browser_host_attachment_adapter,
    install_browser_host_negotiation_adapter,
    shutdown_browser_host_attachment_adapter,
    shutdown_browser_host_negotiation_adapter,
)
from guardian.config.system_config import ensure_system_dirs
from guardian.connections.google_drive import router as google_drive_connection_routes
from guardian.connections.knowledge_oauth_routes import make_router as make_knowledge_oauth_router  # noqa: E402
from guardian.connections.knowledge_oauth import enabled as knowledge_oauth_enabled  # noqa: E402
from guardian.connections.notion import router as notion_connection_routes
from guardian.connections.github import router as github_knowledge_routes  # noqa: E402
from guardian.connectors.google import router as google_connect_router
from guardian.connectors.minimax import router as minimax_oauth_router

# Import core dependencies module (contains shared helpers)
from guardian.core import dependencies, event_bus, metrics
from guardian.core.config import (
    VECTOR_STORE_BACKEND_CHROMA,
    VECTOR_STORE_PROOF_STATUS_MISMATCH,
    VECTOR_STORE_PROOF_STATUS_READY,
    VECTOR_STORE_PROOF_STATUS_UNPROVEN,
    ConfigCoherenceError,
    assert_config_coherence,
    get_settings,
    resolve_vector_store_runtime,
)
from guardian.core.db import load_guardian_db_from_env
from guardian.core.dependencies import (
    ENABLE_CONNECTOR_WORKER,
    ENABLE_OUTBOX,
    RequestUserScope,
    allowed_origins,
    get_account_user_scope,
    get_document_media_user_scope,
    get_single_user_id,
    get_vector_store,
    init_database,
    init_services,
    require_account_session,
    require_api_key,
    require_operator_auth,
    require_task_event_read_principal,
)
from guardian.core.document_delivery import (
    INLINE_DOCUMENT_TYPES,
    PRIVATE_DOCUMENT_HEADERS,
    resolve_media_file,
)
from guardian.core.media_signing import verify_media_signature
from guardian.core.outbox import (
    normalize_outbox_tenant_id,
    parse_last_event_id,
    parse_outbox_batch_size,
    parse_outbox_poll_interval,
)
from guardian.core.public_exposure import (
    DEFAULT_EXPOSURE_MODE,
    DEFAULT_PROFILE,
    DEFAULT_ROUTES_FILE,
    PublicExposureMiddleware,
)
from guardian.core.request_correlation import normalize_request_id
from guardian.core.scout_account_transport import ScoutAccountTransportMiddleware
from guardian.core.storage import ensure_storage_base_path
from guardian.core.supported_profile import (
    build_supported_profile_runtime_state,
    get_active_supported_profile,
)
from guardian.core.task_event_access import (
    authorize_task_event_read,
    cancel_account_task,
)
from guardian.core.user_manager import get_or_create_default_user
from guardian.db.models import UploadedDocument
from guardian.diagnostics.startup_failure_receipt import (  # noqa: E402
    STARTUP_PHASE_APPLICATION_LIFESPAN,
    startup_failure_receipt_boundary,
)
from guardian.protocol_tokens import ACCOUNT_AUTH_FAILURE_HEADER
from guardian.queue import task_events
from guardian.queue.redis_queue import cancel as cancel_task
from guardian.queue.redis_queue import enqueue
from guardian.services import builtin_help_ingest
from guardian.tasks.types import WarmupTask
from guardian.utils.embed_paths import get_local_embed_model, require_local_embed_model

# Optional Neo4j for graph endpoint
try:
    from neo4j import GraphDatabase

    NEO4J_AVAILABLE = True
except Exception:
    NEO4J_AVAILABLE = False
    logger.warning("[graph] Neo4j driver not available")

try:
    from guardian.graph.connection import connect_neo4j

    _NEO_CONNECT_AVAILABLE = True
except Exception:
    _NEO_CONNECT_AVAILABLE = False

# Optional RAG modules (removed unused imports)


# =========================
# Environment & Config Loading
# =========================

# Load environment files
dependencies._load_env_chain()

# Resolve API key after dotenv load (no silent fallback)
api_key = (os.getenv("GUARDIAN_API_KEY") or "").strip()
dependencies.API_KEY = api_key
if not api_key:
    logger.error(
        "[auth] GUARDIAN_API_KEY is missing. Set it in .env to start the backend."
    )
    raise SystemExit("GUARDIAN_API_KEY is required")

# Log API key (masked)
_mask = (api_key[:4] + "…" + api_key[-4:]) if api_key and len(api_key) > 8 else api_key
logger.info("[auth] Using GUARDIAN_API_KEY=%s", _mask)

# Initialize primary chat database eagerly so router modules
# can safely import `chatlog_db` from core.dependencies.
dependencies.init_database()
chatlog_db = dependencies.chatlog_db

# Feature flags
OUTBOX_POLL_INTERVAL = parse_outbox_poll_interval(
    os.getenv("OUTBOX_POLL_INTERVAL", "1.0")
)
OUTBOX_BATCH_SIZE = parse_outbox_batch_size(os.getenv("OUTBOX_BATCH_SIZE", "100"))
OUTBOX_TENANT_ID = normalize_outbox_tenant_id(os.getenv("OUTBOX_TENANT_ID", "default"))

_RETRYABLE_OUTBOX_SQLSTATE_CODES = {"57P01", "57P02", "57P03"}


def _db_error_sqlstate(exc: BaseException | None) -> Optional[str]:
    if exc is None:
        return None
    for attr in ("sqlstate", "pgcode"):
        sqlstate = getattr(exc, attr, None)
        if isinstance(sqlstate, str) and sqlstate:
            return sqlstate
    orig = getattr(exc, "orig", None)
    if isinstance(orig, BaseException) and orig is not exc:
        return _db_error_sqlstate(orig)
    return None


def _is_retryable_outbox_poll_error(exc: BaseException) -> bool:
    if isinstance(exc, sa_exc.DisconnectionError):
        return True
    if isinstance(exc, sa_exc.DBAPIError) and getattr(
        exc, "connection_invalidated", False
    ):
        return True

    sqlstate = _db_error_sqlstate(exc)
    if sqlstate is None:
        return False
    return sqlstate.startswith("08") or sqlstate in _RETRYABLE_OUTBOX_SQLSTATE_CODES


def _summarize_outbox_poll_error(exc: BaseException) -> str:
    sqlstate = _db_error_sqlstate(exc)
    if sqlstate is not None:
        return f"{type(exc).__name__} sqlstate={sqlstate}"
    return type(exc).__name__


_TRUTHY_VALUES = {"1", "true", "yes", "on"}


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return str(raw).strip().lower() in _TRUTHY_VALUES


def _env_positive_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        logger.warning("[startup] invalid %s=%r; using default=%d", name, raw, default)
        return default
    if value <= 0:
        logger.warning("[startup] invalid %s=%r; using default=%d", name, raw, default)
        return default
    return value


_BETA_CORE_ONLY = _env_bool("CODEXIFY_BETA_CORE_ONLY", default=False)
_CHATGPT_IMPORT_STARTUP_RETRY_CAP = _env_positive_int(
    "CODEXIFY_CHATGPT_IMPORT_STARTUP_RETRY_CAP", 128
)
_SUPPORTED_PROFILE_MANIFEST = get_active_supported_profile()
_STRUCTURED_QUALIFICATION = bool(
    _SUPPORTED_PROFILE_MANIFEST and _SUPPORTED_PROFILE_MANIFEST.structured_qualification
)


def _include_router(
    *,
    label: str,
    flag_name: str,
    include_fn: Callable[[], None],
    default_enabled: bool = True,
    core_surface: bool = False,
) -> None:
    profile_manifest = _SUPPORTED_PROFILE_MANIFEST
    profile_status = (
        profile_manifest.route_status(label)
        if profile_manifest is not None
        else "enabled"
    )
    if profile_status == "quarantined":
        logger.info(
            "[routers] quarantined %s (supported_profile=%s)",
            label,
            profile_manifest.name if profile_manifest is not None else "none",
        )
        return
    if _BETA_CORE_ONLY and not core_surface:
        if not (profile_manifest is not None and profile_status == "internal_only"):
            logger.info(
                "[routers] quarantined %s (CODEXIFY_BETA_CORE_ONLY=true)",
                label,
            )
            return
    if not _env_bool(flag_name, default=default_enabled):
        logger.info("[routers] quarantined %s (%s=false)", label, flag_name)
        return
    route_count_before = len(app.routes)
    include_fn()
    if profile_manifest is not None:
        enabled_labels = getattr(app.state, "supported_profile_enabled_labels", None)
        if enabled_labels is None:
            enabled_labels = set()
            app.state.supported_profile_enabled_labels = enabled_labels
        enabled_labels.add(label)
        if profile_status == "internal_only":
            hidden_paths = getattr(app.state, "supported_profile_hidden_paths", None)
            if hidden_paths is None:
                hidden_paths = set()
                app.state.supported_profile_hidden_paths = hidden_paths
            included_routes = app.routes[route_count_before:]
            iter_contexts = getattr(fastapi_routing, "iter_route_contexts", None)
            if iter_contexts is not None:
                included_routes = iter_contexts(included_routes)
            for route in included_routes:
                path = getattr(route, "path", None)
                if isinstance(path, str) and path:
                    hidden_paths.add(path)
            app.openapi_schema = None
            logger.info(
                "[routers] enabled %s as internal-only via supported profile %s",
                label,
                profile_manifest.name,
            )
            return
    logger.info("[routers] enabled %s", label)


def _include_internal_only_schema(label: str) -> bool:
    profile_manifest = _SUPPORTED_PROFILE_MANIFEST
    if profile_manifest is None:
        return True
    return profile_manifest.route_status(label) != "internal_only"


def _codex_routes_enabled() -> bool:
    if _BETA_CORE_ONLY:
        return False
    return _env_bool("CODEXIFY_ENABLE_CODEX_ROUTES", default=True)


def _run_chatgpt_import_startup_sweep() -> None:
    user_id = get_single_user_id()
    retry_cap = _CHATGPT_IMPORT_STARTUP_RETRY_CAP
    try:
        from backend.rag.chatgpt_migration import (
            retry_chatgpt_import_embeddings as retry_chatgpt_import_embeddings_service,
        )

        stats = retry_chatgpt_import_embeddings_service(
            user_id=user_id,
            limit=retry_cap,
        )
        level = (
            logger.warning if stats.get("embedding_coverage_degraded") else logger.info
        )
        level(
            "[startup] ChatGPT import sweep user_id=%s limit=%d item_count=%d persisted=%d failed=%d degraded=%s",
            user_id,
            retry_cap,
            int(stats.get("embedding_candidates", 0)),
            int(stats.get("embeddings_persisted", 0)),
            int(stats.get("embeddings_failed", 0)),
            bool(stats.get("embedding_coverage_degraded", False)),
        )
    except Exception as exc:
        logger.warning(
            "[startup] ChatGPT import sweep failed user_id=%s limit=%d: %s",
            user_id,
            retry_cap,
            exc,
        )


def _schedule_background_startup_task(app: FastAPI, task: asyncio.Task[Any]) -> None:
    background_tasks = getattr(app.state, "startup_background_tasks", None)
    if background_tasks is None:
        background_tasks = set()
        app.state.startup_background_tasks = background_tasks
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


def _schedule_chatgpt_import_startup_sweep(app: FastAPI) -> asyncio.Task[Any]:
    task = asyncio.create_task(
        asyncio.to_thread(_run_chatgpt_import_startup_sweep),
        name="chatgpt-import-startup-sweep",
    )
    _schedule_background_startup_task(app, task)
    logger.info("[startup] ChatGPT import sweep scheduled in background")
    return task


def _run_builtin_help_startup_ingest(
    guardian_db: Any | None, defer_indexing: bool = False
) -> None:
    if guardian_db is None:
        logger.info("[startup] Built-in help ingest skipped: GuardianDB unavailable")
        return

    try:
        result = builtin_help_ingest.ingest_builtin_help_document(
            guardian_db, defer_indexing=defer_indexing
        )
    except Exception as exc:
        logger.warning("[startup] Built-in help ingest failed: %s", exc, exc_info=True)
        return

    status = str(result.get("status") or "unknown").strip().lower()
    doc_id = str(result.get("document_id") or "").strip()
    source_path = str(result.get("source_path") or "").strip()
    project_id = result.get("project_id")
    vector_written = bool(result.get("vector_written"))
    log_level = logger.warning if status in {"skipped", "unknown"} else logger.info
    log_level(
        "[startup] Built-in help ingest status=%s doc_id=%s path=%s project_id=%s vector_written=%s indexing_deferred=%s",
        status,
        doc_id,
        source_path,
        project_id,
        vector_written,
        bool(result.get("indexing_deferred")),
    )


from guardian.realtime import collaboration


def _resolve_embedding_backend(settings_obj: Any | None = None) -> str:
    """
    Resolve embedding backend selection from settings and environment.

    Returns a normalized backend key (e.g. "local") or an empty string
    when no explicit backend is configured.
    """
    backend = ""
    if settings_obj is not None:
        backend = (
            str(getattr(settings_obj, "EMBEDDING_BACKEND", "") or "").strip().lower()
        )
        if not backend:
            backend = (
                str(getattr(settings_obj, "EMBED_BACKEND", "") or "").strip().lower()
            )

    if not backend:
        backend = (
            (os.getenv("EMBEDDING_BACKEND") or os.getenv("EMBED_BACKEND") or "")
            .strip()
            .lower()
        )

    return backend


def _normalize_optional_namespace(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def _vector_runtime_payload(runtime: Any) -> dict[str, str]:
    if hasattr(runtime, "as_dict"):
        return runtime.as_dict()
    return {
        "backend": str(getattr(runtime, "backend", "") or "").strip(),
        "chroma_path": str(getattr(runtime, "chroma_path", "") or "").strip(),
        "collection": str(getattr(runtime, "collection", "") or "").strip(),
    }


def _backend_vector_runtime_payload(vector_store: Any) -> dict[str, str]:
    runtime = getattr(vector_store, "runtime", None)
    if runtime is not None:
        return _vector_runtime_payload(runtime)
    embedder = getattr(vector_store, "embedder", None)
    return {
        "backend": str(
            getattr(vector_store, "store", None) or getattr(embedder, "store", "") or ""
        ).strip(),
        "chroma_path": str(
            getattr(vector_store, "chroma_path", None)
            or getattr(embedder, "chroma_path", "")
            or ""
        ).strip(),
        "collection": str(
            getattr(vector_store, "collection", None)
            or getattr(embedder, "collection", "")
            or ""
        ).strip(),
    }


def _retrieval_proof_state(
    worker_runtime: dict[str, str],
    backend_runtime: dict[str, str],
) -> tuple[str, str, bool]:
    if worker_runtime != backend_runtime:
        return (
            VECTOR_STORE_PROOF_STATUS_MISMATCH,
            "backend search runtime diverges from canonical worker write runtime",
            False,
        )
    if backend_runtime.get("backend") != VECTOR_STORE_BACKEND_CHROMA:
        return (
            VECTOR_STORE_PROOF_STATUS_UNPROVEN,
            "configured vector store is process-local and cannot prove cross-runtime retrieval",
            False,
        )
    return (
        VECTOR_STORE_PROOF_STATUS_READY,
        "backend search runtime matches canonical worker write runtime",
        True,
    )


# Import all routers (after DB init so dependencies.chatlog_db is ready)
from guardian.routes import account_observability, admin, agent, agent_orchestration
from guardian.routes import auth as auth_routes
from guardian.routes import metering_admin
from guardian.routes import backfill, browser_host, coding_work_orders
from guardian.routes import command_bus as command_bus_routes
from guardian.routes import configuration_inspector
from guardian.routes import connections as connections_routes
from guardian.routes import continuity_operator
from guardian.routes import music_projects
from guardian.routes import cron as cron_routes
from guardian.routes import (
    dashboard,
    delegations,
    devtools,
    documents,
    embeddings,
    federation,
    github_watchdog,
    guardian_delegations,
    health,
)
from guardian.routes import heartbeat as heartbeat_routes
from guardian.routes import (
    hosted_room_guest,
    hosted_rooms,
    llm_overrides,
    memory,
    memory_vault,
    migration,
)
from guardian.routes import neo as neo_routes
from guardian.routes import obsidian, research, share, threads
from guardian.routes import tts as tts_routes
from guardian.routes import ui_session
from guardian.routes import websocket as websocket_routes
from guardian.routes.api_exports import router as exports_router
from guardian.routes.chat import api_chat_router
from guardian.routes.chat import router as chat_router
from guardian.routes.chat import simple_chat_router
from guardian.routes.codex import router as codex_router
from guardian.routes.connections import router as connections_router
from guardian.routes.connectors import _connector_worker
from guardian.routes.connectors import router as connectors_router
from guardian.routes.core_loop_proof import router as core_loop_proof_router
from guardian.routes.direct_messages import router as direct_messages_router
from guardian.routes.flows import router as flows_router
from guardian.routes.iddb import router as iddb_router
from guardian.routes.imprint import router as imprint_router
from guardian.routes.imprint import system_docs_router, system_prompt_router
from guardian.routes.intents import router as intents_router
from guardian.routes.media import access_router, router as media_router
from guardian.routes.memory import EPHEMERAL_MEMORY  # re-export for tests
from guardian.routes.obsidian import router as obsidian_router
from guardian.routes.onboarding import router as onboarding_router
from guardian.routes.persona_profiles import router as persona_profiles_router
from guardian.routes.personal_facts import router as personal_facts_router
from guardian.routes.projects import api_router as api_projects_router
from guardian.routes.projects import ensure_default_project
from guardian.routes.projects import router as projects_router
from guardian.routes.sandbox import router as sandbox_router
from guardian.routes.saved_widgets import router as saved_widgets_router
from guardian.routes.scout_auth import router as scout_auth_router
from guardian.routes.user_profile import router as user_profile_router
from guardian.routes.voice import router as voice_router
from guardian.routes.worktrees import router as worktrees_router
from guardian.voice.config import get_voice_runtime_config
from guardian.voice.runtime import SUPPORTED_INPUT_MIME
from guardian.voice.service import validate_voice_runtime_dependencies

# =========================
# Application Lifespan Management
# =========================

# Global connector worker state
_CONNECTOR_WORKER_STOP: Optional[asyncio.Event] = None
_CONNECTOR_WORKER_TASK: Optional[asyncio.Task] = None


@asynccontextmanager
async def _app_lifespan_body(app: FastAPI):
    """
    Application lifespan context manager.
    Handles startup and shutdown logic.
    """
    global _CONNECTOR_WORKER_STOP, _CONNECTOR_WORKER_TASK
    skip_seeding = os.getenv("CODEXIFY_SKIP_STARTUP_SEEDING", "0") == "1"

    # === STARTUP ===
    logger.info("[startup] Guardian API starting...")
    ensure_system_dirs()

    settings = get_settings()
    _refresh_supported_profile_state(app, settings)
    if getattr(app.state, "browser_host_attachment_adapter_enabled", False):
        logger.info(
            "[browser-host] development attachment adapter enabled prefix=/dev/browser-host/v1"
        )
    if getattr(app.state, "browser_host_negotiation_adapter_enabled", False):
        logger.info(
            "[browser-host] development negotiation adapter enabled prefix=/dev/browser-host/v1 no credentials required"
        )
    try:
        assert_config_coherence(settings)
    except ConfigCoherenceError as exc:
        logger.error("[startup] Config coherence check failed: %s", exc)
        raise

    # Publish the route inventory before health endpoints are first served.
    # The frontend uses this mounted-route truth to avoid probing optional
    # surfaces that the active supported profile intentionally quarantines.
    _refresh_supported_profile_state(app, settings)

    if getattr(settings, "GUARDIAN_ENABLE_GRAPH_CONTEXT", False):
        logger.info("[graph] Knowledge graph context: ENABLED (Neo4j)")
    else:
        logger.info("[graph] Knowledge graph context: disabled")

    try:
        voice_cfg = get_voice_runtime_config()
        validate_voice_runtime_dependencies(
            routes_enabled=voice_cfg.routes_enabled,
            accepted_mime=SUPPORTED_INPUT_MIME,
        )
    except Exception as exc:
        logger.warning("[startup] voice dependency validation failed: %s", exc)

    # Initialize database via shared initializer (idempotent)
    db = dependencies.init_database()

    # Initialize shared services (vector store, sensors)
    init_services(db)

    # Keep canonical ingestion independent of startup model work in either IZ profile.
    defer_indexing = getattr(settings, "CODEXIFY_INFERENCE_ZERO_PROFILE", "off") != "off"
    if not skip_seeding:
        try:
            from guardian.runtime.ingest.seed_pipeline import seed_global_system_docs

            seed_summary = seed_global_system_docs(
                None if defer_indexing else get_vector_store(), defer_indexing=defer_indexing
            )
            logger.info(
                "[startup] global system docs seeded count=%s candidates=%s namespace=%s indexing_deferred=%s",
                seed_summary.get("seeded", 0),
                seed_summary.get("candidate_count", 0),
                seed_summary.get("namespace"),
                bool(seed_summary.get("indexing_deferred")),
            )
        except Exception as exc:
            logger.warning(
                "[startup] global system doc seeding failed: %s",
                exc,
            )

    # Initialize Prometheus metrics
    metrics.set_db_backend(dependencies.DB_BACKEND)
    logger.info(
        "[metrics] Prometheus metrics initialized (db_backend=%s)",
        dependencies.DB_BACKEND,
    )

    # Bind memory route dependencies
    memory.bind_dependencies(
        chatlog_db_instance=db, require_api_key_func=require_api_key
    )

    guardian_db = None
    try:
        guardian_db = load_guardian_db_from_env()
    except Exception as exc:
        logger.warning("[startup] GuardianDB init failed: %s", exc)
    if guardian_db:
        cron_routes.configure_db(guardian_db)
        account_observability.configure_db(guardian_db)
        documents.configure_db(guardian_db)
        share.configure_db(guardian_db)
        websocket_routes.configure_db(guardian_db)
        agent_orchestration.configure_db(guardian_db)
        coding_work_orders.configure_db(guardian_db)
        command_bus_routes.configure_db(guardian_db)
        connections_routes.configure_db(guardian_db)
        notion_connection_routes.configure_db(guardian_db)
        github_knowledge_routes.configure_db(guardian_db)
        google_drive_connection_routes.configure_db(guardian_db)
        delegations.configure_db(guardian_db)
        guardian_delegations.configure_db(guardian_db)
        tts_routes.configure_db(guardian_db)
        logger.info(
            "[startup] GuardianDB configured for cron/documents/share/websocket/agent_orchestration/coding_work_orders/command_bus/delegations/guardian_delegations/tts routes"
        )
        collaboration.configure_db(guardian_db)
        logger.info(
            "[startup] GuardianDB configured for cron/documents/share/collaboration/websocket routes"
        )

        try:
            if not skip_seeding:
                get_or_create_default_user(guardian_db)
        except Exception as exc:
            logger.warning("[startup] Failed to ensure default user exists: %s", exc)

    try:
        if not skip_seeding:
            _run_builtin_help_startup_ingest(guardian_db, defer_indexing)
    except Exception as exc:
        logger.warning("[startup] Built-in help ingest hook failed soft: %s", exc)

    # Configure durable outbox storage
    if ENABLE_OUTBOX:
        try:
            event_bus.configure_event_store(db)
            logger.info("[outbox] Durable event outbox enabled")
        except Exception:
            logger.exception(
                "[outbox] Failed to configure durable event outbox; falling back to in-memory hub"
            )

    # Ensure canonical default "General" project exists
    try:
        if not skip_seeding:
            ensure_default_project()
    except Exception as exc:
        logger.error("[startup] Failed to initialize default project: %s", exc)

    # Ensure sync_jobs table exists
    try:
        if not skip_seeding:
            db.ensure_sync_job_support()
    except Exception as e:
        logger.warning("[sync] Failed to ensure sync_jobs table: %s", e)

    if not skip_seeding and not defer_indexing:
        # Catalog sync can discover local models. Leave provider rows untouched in IZ.
        try:
            sync_stats = db.sync_inference_provider_rows_from_catalog()
            logger.info(
                "[startup] inference providers synced rows=%s created=%s updated=%s runtime_created=%s",
                sync_stats.get("provider_rows", 0),
                sync_stats.get("providers_created", 0),
                sync_stats.get("providers_updated", 0),
                sync_stats.get("runtime_created", 0),
            )
        except Exception as exc:
            logger.warning("[startup] Failed to sync inference provider rows: %s", exc)

    app.state.startup_import_embedding_deferred = defer_indexing and not skip_seeding
    if skip_seeding:
        logger.info("scout_startup_provisioning_disabled")
    elif defer_indexing:
        logger.info("[startup] Inference Zero deferred model discovery and import embedding retries")
    else:
        _schedule_chatgpt_import_startup_sweep(app)

    # Initialize Neo4j connection if graph logging is enabled
    if (
        getattr(settings, "GUARDIAN_ENABLE_GRAPH_LOGGING", False)
        and _NEO_CONNECT_AVAILABLE
    ):
        try:
            connect_neo4j()
            logger.info("[graph] Neo4j connection initialized")
        except Exception as exc:
            logger.warning("[graph] Neo4j connection failed: %s", exc)

    # Optionally launch connector worker
    if ENABLE_CONNECTOR_WORKER:
        try:
            # Validate DB tables exist before launching worker
            db.list_connector_configs()
            stop_event = asyncio.Event()
            _CONNECTOR_WORKER_STOP = stop_event
            _CONNECTOR_WORKER_TASK = asyncio.create_task(_connector_worker(stop_event))
            logger.info("[connectors] Background worker started")
        except Exception as exc:
            logger.error("[connectors] Unable to initialize connector tables: %s", exc)

    # Enqueue warm-up task for local models (fire-and-forget)
    try:
        embedding_backend = _resolve_embedding_backend(settings)
        local_llm_model = os.getenv("LOCAL_LLM_MODEL") or getattr(
            settings, "LOCAL_LLM_MODEL", None
        )
        local_embed_model = os.getenv("LOCAL_EMBED_MODEL")

        def _norm_model(name: Optional[str]) -> str:
            return str(name or "").strip().lower()

        embed_models = {_norm_model(local_embed_model)}
        embed_models.discard("")

        models = []
        seen = set()
        for candidate in (local_llm_model, local_embed_model):
            norm = _norm_model(candidate)
            if not norm:
                continue
            if norm in embed_models:
                logger.info(
                    "[startup] skipping embedding-only warmup model=%s",
                    candidate,
                )
                continue
            if norm in seen:
                continue
            seen.add(norm)
            models.append(candidate)
        if models and not settings.generation_warmup_allowed:
            logger.info("[startup] generative warmup disabled by inference policy")
        elif models:
            task = WarmupTask(models=list(dict.fromkeys(models)), origin="startup")
            enqueue(task, "codexify:queue:system")
            try:
                task_events.publish(
                    task.task_id,
                    "task.created",
                    {"type": task.type, "origin": task.origin},
                )
            except Exception:
                logger.debug("[startup] warmup task.created emit failed")
            logger.info(
                "[task] created type=%s id=%s origin=%s",
                task.type,
                task.task_id,
                task.origin,
            )
    except Exception as exc:
        logger.warning("[startup] warmup enqueue failed: %s", exc)

    from guardian.core import scout_push

    push_sender = scout_push.APNs.configured()
    app.state.scout_push_ready = push_sender is not None
    if push_sender is not None:
        _schedule_background_startup_task(
            app, asyncio.create_task(scout_push.run(push_sender, chatlog_db))
        )

    logger.info("[startup] Guardian API ready")

    yield

    # === SHUTDOWN ===
    logger.info("[shutdown] Guardian API shutting down...")

    # Stop connector worker if running
    if _CONNECTOR_WORKER_STOP is not None:
        _CONNECTOR_WORKER_STOP.set()
    if _CONNECTOR_WORKER_TASK is not None:
        _CONNECTOR_WORKER_TASK.cancel()
        try:
            await _CONNECTOR_WORKER_TASK
        except asyncio.CancelledError:
            pass

    startup_background_tasks = getattr(app.state, "startup_background_tasks", None)
    if startup_background_tasks:
        for task in list(startup_background_tasks):
            task.cancel()
        await asyncio.gather(*startup_background_tasks, return_exceptions=True)

    shutdown_browser_host_attachment_adapter(app)
    shutdown_browser_host_negotiation_adapter(app)

    logger.info("[shutdown] Guardian API stopped")


@asynccontextmanager
async def app_lifespan(app: FastAPI):
    """Emit one receipt for an unhandled application-startup failure only."""
    async with startup_failure_receipt_boundary(
        _app_lifespan_body(app),
        startup_phase=STARTUP_PHASE_APPLICATION_LIFESPAN,
    ):
        yield


# =========================
# FastAPI App Creation
# =========================

app = FastAPI(
    title="Guardian Codex API",
    description="Unified API for chat, memory, connectors, and tools",
    version="1.0.0",
    lifespan=app_lifespan,
)
app.state.supported_profile_manifest = _SUPPORTED_PROFILE_MANIFEST
app.state.supported_profile = None
app.state.supported_profile_hidden_paths = set()
app.state.supported_profile_enabled_labels = set()

exposure_mode = os.getenv("GUARDIAN_EXPOSURE_MODE", DEFAULT_EXPOSURE_MODE)
public_routes_file = os.getenv("GUARDIAN_PUBLIC_ROUTES_FILE", DEFAULT_ROUTES_FILE)
public_profile = os.getenv("GUARDIAN_PUBLIC_PROFILE", DEFAULT_PROFILE)

app.add_middleware(
    PublicExposureMiddleware,
    exposure_mode=exposure_mode,
    routes_file=public_routes_file,
    profile=public_profile,
    internal_only_paths=app.state.supported_profile_hidden_paths,
)
logger.info(
    "[public_exposure] mode=%s profile=%s routes_file=%s",
    exposure_mode,
    public_profile,
    public_routes_file,
)


def _refresh_supported_profile_state(
    app: FastAPI, settings: Any
) -> dict[str, Any] | None:
    manifest = getattr(app.state, "supported_profile_manifest", None)
    if manifest is None:
        app.state.supported_profile = None
        return None

    enabled_routes = set(getattr(app.state, "supported_profile_enabled_labels", set()))
    state = build_supported_profile_runtime_state(
        manifest,
        settings=settings,
        enabled_routes=enabled_routes,
    )
    app.state.supported_profile = state
    if not state["valid"]:
        detail = "; ".join(state["mismatches"])
        raise RuntimeError(f"supported profile drift: {detail}")
    return state


def _custom_openapi() -> dict[str, Any]:
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    hidden_paths = set(getattr(app.state, "supported_profile_hidden_paths", set()))
    paths = schema.get("paths", {})
    for path in hidden_paths:
        paths.pop(path, None)
    app.openapi_schema = schema
    return schema


app.openapi = _custom_openapi


def _get_request_id(request: Request) -> str:
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        normalized, valid = normalize_request_id(request_id)
        request.state.request_id = normalized
        if not valid:
            request.state.request_id_invalid = True
        return normalized
    header_id = request.headers.get("X-Request-ID")
    normalized, valid = normalize_request_id(header_id)
    request.state.request_id = normalized
    if not valid and header_id:
        request.state.request_id_invalid = True
    return normalized


# =========================
# Middleware Configuration
# =========================


# Request-id middleware
@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = _get_request_id(request)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


def _request_timing_enabled() -> bool:
    return os.getenv("CODEXIFY_REQUEST_TIMING_LOG", "0").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _request_remote_class(request: Request) -> str:
    host = (request.headers.get("host") or "").split(":", 1)[0].lower()
    public_base = (os.getenv("CODEXIFY_PUBLIC_BASE_URL") or "").lower()
    return "tailscale" if host.endswith(".ts.net") or host in public_base else "local"


@app.middleware("http")
async def request_timing_middleware(request: Request, call_next):
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        if _request_timing_enabled():
            logger.info(
                "[request-timing] method=%s path=%s status=500 duration_ms=%d request_id=%s remote_class=%s",
                request.method,
                request.url.path,
                int((time.perf_counter() - started) * 1000),
                _get_request_id(request),
                _request_remote_class(request),
            )
        raise

    if _request_timing_enabled():
        logger.info(
            "[request-timing] method=%s path=%s status=%d duration_ms=%d request_id=%s remote_class=%s",
            request.method,
            request.url.path,
            response.status_code,
            int((time.perf_counter() - started) * 1000),
            _get_request_id(request),
            _request_remote_class(request),
        )
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    request_id = _get_request_id(request)
    response = JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "request_id": request_id},
        headers=getattr(exc, "headers", None),
    )
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    request_id = _get_request_id(request)
    logger.exception(
        "[error] Unhandled exception request_id=%s method=%s path=%s query_params=%s",
        request_id,
        request.method,
        request.url.path,
        dict(request.query_params),
    )
    response = JSONResponse(
        status_code=500,
        content={"detail": "Internal Server Error", "request_id": request_id},
    )
    response.headers["X-Request-ID"] = request_id
    return response


# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[ACCOUNT_AUTH_FAILURE_HEADER],
)
logger.info("[CORS] Allowed origins: %s", allowed_origins)

# Only the independently qualified hosted Scout composition gets this alternate
# transport. Mainline validators retain credential purpose and route authority.
app.add_middleware(ScoutAccountTransportMiddleware)

# Signed media serving base path
media_storage_path = ensure_storage_base_path().resolve()
logger.info("[media] Signed media delivery enabled from %s", media_storage_path)


def _include_personal_facts_router() -> None:
    app.include_router(personal_facts_router)
    app.include_router(personal_facts_router, prefix="/api")


def _include_knowledge_setup(
    provider: str,
    routes: Any,
    label: str,
    flag_name: str,
    *,
    default_enabled: bool = True,
) -> None:
    """Admit Preview OAuth setup without legacy credentials or read operations."""
    preview_profile = (
        _SUPPORTED_PROFILE_MANIFEST is not None
        and _SUPPORTED_PROFILE_MANIFEST.name == "v1-whooshd-deepseek-web"
    )
    if preview_profile and (
        exposure_mode != "private_preview" or not knowledge_oauth_enabled()
    ):
        return

    def include() -> None:
        include_schema = _include_internal_only_schema(label)
        if not preview_profile:
            app.include_router(routes.setup_router, include_in_schema=include_schema)
        if knowledge_oauth_enabled():
            app.include_router(
                make_knowledge_oauth_router(provider, routes._get_db),
                include_in_schema=include_schema,
            )

    _include_router(
        label=label,
        flag_name=flag_name,
        include_fn=include,
        default_enabled=default_enabled,
    )


def _include_music_projects_router() -> None:
    """Mount the Music Project routes.

    Codexify derives its model-callable tools from the app's OpenAPI
    schema (``guardian/command_bus/manifest.py`` ->
    ``guardian/tools/derive.py``), so a route that exists here is a tool
    the model can call. That is why the Producer's operations live in
    this process even though the engine that renders the audio does not:
    the route owns the contract, and forwards to the Agent-DAW service
    over the canonical service-plugin protocol.

    The engine runs elsewhere on purpose. A compose takes about 107
    seconds of wall clock, and the DSP is numpy work that can fail in
    ways a shared backend should not have to absorb.
    """
    app.include_router(music_projects.router)


def _include_browser_host_attachment_router() -> None:
    # Keep this development seam out of the supported profile and beta-core
    # route inventory.  The remaining three gates are evaluated before a
    # store or route is created.
    if _BETA_CORE_ONLY or _SUPPORTED_PROFILE_MANIFEST is not None:
        logger.info("[routers] quarantined browser_host (supported release surface)")
        return
    if not browser_host_attachment_adapter_enabled():
        logger.info("[routers] quarantined browser_host (development adapter disabled)")
        return
    install_browser_host_attachment_adapter(app, browser_host.router)


def _include_browser_host_negotiation_router() -> None:
    # Negotiation is a separate compatibility operation.  It has its own
    # explicit flag and never inherits attachment enablement or credentials.
    if _BETA_CORE_ONLY or _SUPPORTED_PROFILE_MANIFEST is not None:
        logger.info(
            "[routers] quarantined browser_host_negotiation (supported release surface)"
        )
        return
    if not browser_host_negotiation_adapter_enabled():
        logger.info(
            "[routers] quarantined browser_host_negotiation (development adapter disabled)"
        )
        return
    install_browser_host_negotiation_adapter(app, browser_host.negotiation_router)


# =========================
# Router Inclusion
# =========================


def _include_admin_surface() -> None:
    app.include_router(admin.router)
    app.include_router(metering_admin.router)
    app.include_router(configuration_inspector.router)


_include_browser_host_attachment_router()
_include_browser_host_negotiation_router()

_include_router(
    label="health",
    flag_name="CODEXIFY_ENABLE_HEALTH_ROUTES",
    include_fn=lambda: app.include_router(health.router),
    core_surface=True,
)
_include_router(
    label="dashboard",
    flag_name="CODEXIFY_ENABLE_HEALTH_ROUTES",
    include_fn=lambda: app.include_router(dashboard.router),
    core_surface=True,
)
_include_router(
    label="llm_overrides",
    flag_name="CODEXIFY_ENABLE_CHAT_ROUTES",
    include_fn=lambda: app.include_router(llm_overrides.router),
    core_surface=True,
)
_include_router(
    label="admin",
    flag_name="CODEXIFY_ENABLE_ADMIN_ROUTES",
    include_fn=_include_admin_surface,
    core_surface=True,
)
_include_router(
    label="account_observability",
    flag_name="CODEXIFY_ENABLE_ACCOUNT_OBSERVABILITY_ROUTES",
    include_fn=lambda: app.include_router(account_observability.router),
    core_surface=True,
)
_include_router(
    label="auth",
    flag_name="CODEXIFY_ENABLE_AUTH_ROUTES",
    include_fn=lambda: (
        app.include_router(auth_routes.router),
        app.include_router(auth_routes.api_router),
        app.include_router(scout_auth_router),
    ),
    core_surface=True,
)
_include_router(
    label="user_profile",
    flag_name="CODEXIFY_ENABLE_USER_PROFILE_ROUTES",
    include_fn=lambda: app.include_router(user_profile_router),
    core_surface=True,
)
_include_router(
    label="neo",
    flag_name="CODEXIFY_ENABLE_NEO_ROUTES",
    include_fn=lambda: app.include_router(neo_routes.router, prefix="/api"),
)
_include_router(
    label="chat",
    flag_name="CODEXIFY_ENABLE_CHAT_ROUTES",
    include_fn=lambda: app.include_router(chat_router),
    core_surface=True,
)
_include_router(
    label="simple_chat",
    flag_name="CODEXIFY_ENABLE_CHAT_ROUTES",
    include_fn=lambda: app.include_router(simple_chat_router),
    core_surface=True,
)
_include_router(
    label="api_chat",
    flag_name="CODEXIFY_ENABLE_CHAT_ROUTES",
    include_fn=lambda: app.include_router(api_chat_router),
    core_surface=True,
)
app.include_router(core_loop_proof_router)
app.include_router(github_watchdog.router)
_include_router(
    label="imprint",
    flag_name="CODEXIFY_ENABLE_IMPRINT_ROUTES",
    include_fn=lambda: app.include_router(imprint_router),
)
_include_router(
    label="system_prompt",
    flag_name="CODEXIFY_ENABLE_SYSTEM_PROMPT_ROUTES",
    include_fn=lambda: app.include_router(system_prompt_router),
)
_include_router(
    label="system_docs",
    flag_name="CODEXIFY_ENABLE_SYSTEM_DOCS_ROUTES",
    include_fn=lambda: app.include_router(system_docs_router),
)
_include_router(
    label="iddb",
    flag_name="CODEXIFY_ENABLE_IDDB_ROUTES",
    include_fn=lambda: app.include_router(iddb_router),
)
_include_router(
    label="backfill",
    flag_name="CODEXIFY_ENABLE_BACKFILL_ROUTES",
    include_fn=lambda: app.include_router(backfill.router),
)
_include_router(
    label="embeddings",
    flag_name="CODEXIFY_ENABLE_EMBEDDINGS_ROUTES",
    include_fn=lambda: app.include_router(embeddings.router),
    core_surface=True,
)
_include_router(
    label="threads",
    flag_name="CODEXIFY_ENABLE_THREADS_ROUTES",
    include_fn=lambda: app.include_router(threads.router),
    core_surface=True,
)
_include_router(
    label="projects",
    flag_name="CODEXIFY_ENABLE_PROJECT_ROUTES",
    include_fn=lambda: app.include_router(projects_router),
    core_surface=True,
)
_include_router(
    label="api_projects",
    flag_name="CODEXIFY_ENABLE_PROJECT_ROUTES",
    include_fn=lambda: app.include_router(api_projects_router),
    core_surface=True,
)
_include_router(
    label="memory",
    flag_name="CODEXIFY_ENABLE_MEMORY_ROUTES",
    include_fn=lambda: app.include_router(memory.router),
)
_include_router(
    label="memory_vault",
    flag_name="CODEXIFY_ENABLE_MEMORY_VAULT_ROUTES",
    include_fn=lambda: app.include_router(memory_vault.router),
    default_enabled=True,
    core_surface=False,
)
_include_router(
    label="personal_facts",
    flag_name="CODEXIFY_ENABLE_PERSONAL_FACTS_ROUTES",
    include_fn=_include_personal_facts_router,
)
_include_router(
    label="persona_profiles",
    flag_name="CODEXIFY_ENABLE_PERSONA_PROFILE_ROUTES",
    include_fn=lambda: app.include_router(persona_profiles_router),
)
_include_router(
    label="saved_widgets",
    flag_name="CODEXIFY_ENABLE_SAVED_WIDGET_ROUTES",
    include_fn=lambda: (
        app.include_router(saved_widgets_router),
        app.include_router(saved_widgets_router, prefix="/api"),
    ),
)
_include_router(
    label="agent",
    flag_name="CODEXIFY_ENABLE_AGENT_ROUTES",
    include_fn=lambda: app.include_router(agent.router, prefix="/agent"),
)
_include_router(
    label="research",
    flag_name="CODEXIFY_ENABLE_RESEARCH_ROUTES",
    include_fn=lambda: app.include_router(research.router, prefix="/research"),
)
_include_router(
    label="documents",
    flag_name="CODEXIFY_ENABLE_DOCUMENT_ROUTES",
    include_fn=lambda: app.include_router(documents.router),
)
_include_router(
    label="share",
    flag_name="CODEXIFY_ENABLE_SHARE_ROUTES",
    include_fn=lambda: app.include_router(share.router),
)
_include_router(
    label="federation",
    flag_name="CODEXIFY_ENABLE_FEDERATION_ROUTES",
    include_fn=lambda: app.include_router(federation.router),
)
_include_router(
    label="collaboration",
    flag_name="CODEXIFY_ENABLE_COLLABORATION_ROUTES",
    include_fn=lambda: app.include_router(collaboration.router),
)
_include_router(
    label="obsidian",
    flag_name="CODEXIFY_ENABLE_OBSIDIAN_ROUTES",
    include_fn=lambda: app.include_router(obsidian_router),
    core_surface=True,
)
_include_router(
    label="connectors",
    flag_name="CODEXIFY_ENABLE_CONNECTOR_ROUTES",
    include_fn=lambda: app.include_router(connectors_router),
)
_include_router(
    label="connections",
    flag_name="CODEXIFY_ENABLE_CONNECTIONS_ROUTES",
    include_fn=lambda: app.include_router(connections_router),
)
_include_router(
    label="google_connect",
    flag_name="CODEXIFY_ENABLE_GOOGLE_CONNECT_ROUTES",
    include_fn=lambda: app.include_router(google_connect_router),
)
_include_router(
    label="minimax_oauth",
    flag_name="CODEXIFY_ENABLE_MINIMAX_OAUTH_ROUTES",
    include_fn=lambda: app.include_router(
        minimax_oauth_router,
        include_in_schema=_include_internal_only_schema("minimax_oauth"),
    ),
)
_include_router(
    label="github_knowledge",
    flag_name="CODEXIFY_ENABLE_GITHUB_KNOWLEDGE_ROUTES",
    default_enabled=False,
    include_fn=lambda: app.include_router(github_knowledge_routes.operations_router),
)
_include_knowledge_setup(
    "github",
    github_knowledge_routes,
    label="github_knowledge_setup",
    flag_name="CODEXIFY_ENABLE_GITHUB_KNOWLEDGE_ROUTES",
    default_enabled=False,
)
_include_router(
    label="notion_knowledge",
    flag_name="CODEXIFY_ENABLE_NOTION_KNOWLEDGE_ROUTES",
    include_fn=lambda: app.include_router(notion_connection_routes.operations_router),
)
_include_knowledge_setup(
    "notion",
    notion_connection_routes,
    label="notion_setup",
    flag_name="CODEXIFY_ENABLE_NOTION_KNOWLEDGE_ROUTES",
)
_include_router(
    label="google_drive_knowledge",
    flag_name="CODEXIFY_ENABLE_GOOGLE_DRIVE_KNOWLEDGE_ROUTES",
    include_fn=lambda: app.include_router(
        google_drive_connection_routes.operations_router
    ),
)
_include_router(
    label="google_drive_setup",
    flag_name="CODEXIFY_ENABLE_GOOGLE_DRIVE_KNOWLEDGE_ROUTES",
    include_fn=lambda: app.include_router(
        google_drive_connection_routes.setup_router,
        include_in_schema=_include_internal_only_schema("google_drive_setup"),
    ),
)


def _include_media_routes():
    app.include_router(media_router, prefix="/api/media")
    if _STRUCTURED_QUALIFICATION and _SUPPORTED_PROFILE_MANIFEST.version >= 2:
        app.include_router(access_router, prefix="/api/media", include_in_schema=False)
        app.state.structured_access = True


_include_router(
    label="media",
    flag_name="CODEXIFY_ENABLE_MEDIA_ROUTES",
    include_fn=_include_media_routes,
    core_surface=True,
)
_include_router(
    label="music_projects",
    flag_name="CODEXIFY_ENABLE_MUSIC_ROUTES",
    include_fn=_include_music_projects_router,
    core_surface=True,
)
_include_router(
    label="voice",
    flag_name="CODEXIFY_VOICE_ROUTES_ENABLED",
    include_fn=lambda: app.include_router(voice_router),
    core_surface=True,
)
_include_router(
    label="tts",
    flag_name="CODEXIFY_ENABLE_MEDIA_TTS_ROUTES",
    include_fn=lambda: app.include_router(tts_routes.router),
    core_surface=True,
)
_include_router(
    label="flows",
    flag_name="CODEXIFY_ENABLE_FLOW_ROUTES",
    include_fn=lambda: app.include_router(flows_router),
)
_include_router(
    label="exports",
    flag_name="CODEXIFY_ENABLE_EXPORT_ROUTES",
    include_fn=lambda: app.include_router(exports_router),
)
_include_router(
    label="codex",
    flag_name="CODEXIFY_ENABLE_CODEX_ROUTES",
    include_fn=lambda: app.include_router(codex_router),
)


def _include_codexify_router() -> None:
    # Import lazily so startup does not eagerly initialize embedding stack.
    from guardian.routes.codexify_router import router as codexify_router

    app.include_router(codexify_router)


_embedding_backend = _resolve_embedding_backend(get_settings())
if _embedding_backend == "local":
    _include_router(
        label="codexify",
        flag_name="CODEXIFY_ENABLE_CODEXIFY_ROUTES",
        include_fn=_include_codexify_router,
    )
else:
    # Skip codexify routes when local embeddings are not explicitly selected.
    get_local_embed_model(strict=False)
    logger.info(
        "[routers] Skipping codexify router (embedding_backend=%s)",
        _embedding_backend or "<unset>",
    )
_include_router(
    label="migration",
    flag_name="CODEXIFY_ENABLE_MIGRATION_ROUTES",
    include_fn=lambda: app.include_router(
        migration.notion_import_router
        if _STRUCTURED_QUALIFICATION
        else migration.router
    ),
    core_surface=True,
)
_include_router(
    label="devtools",
    flag_name="CODEXIFY_ENABLE_DEVTOOLS_ROUTES",
    include_fn=lambda: app.include_router(devtools.router),
)
_include_router(
    label="websocket",
    flag_name="CODEXIFY_ENABLE_WEBSOCKET_ROUTES",
    include_fn=lambda: app.include_router(websocket_routes.router),
)
_include_router(
    label="cron",
    flag_name="CODEXIFY_ENABLE_CRON_ROUTES",
    include_fn=lambda: app.include_router(cron_routes.router),
)
_include_router(
    label="ui_session",
    flag_name="CODEXIFY_ENABLE_UI_SESSION_ROUTES",
    include_fn=lambda: app.include_router(ui_session.router),
)
_include_router(
    label="agent_orchestration",
    flag_name="CODEXIFY_ENABLE_AGENT_ORCHESTRATION_ROUTES",
    include_fn=lambda: app.include_router(agent_orchestration.router),
)
_include_router(
    label="agent_orchestration_chat",
    flag_name="CODEXIFY_ENABLE_AGENT_ORCHESTRATION_ROUTES",
    include_fn=lambda: app.include_router(agent_orchestration.chat_router),
)
_include_router(
    label="coding_work_orders",
    flag_name="CODEXIFY_ENABLE_CODING_WORK_ORDERS_ROUTES",
    include_fn=lambda: (
        app.include_router(coding_work_orders.router),
        app.include_router(coding_work_orders.orchestrator_router),
        app.include_router(coding_work_orders.campaign_runner_router),
    ),
)
_include_router(
    label="heartbeat",
    flag_name="CODEXIFY_ENABLE_HEARTBEAT_ROUTES",
    include_fn=lambda: app.include_router(heartbeat_routes.router),
)
_include_router(
    label="command_bus",
    flag_name="CODEXIFY_ENABLE_COMMAND_BUS_ROUTES",
    include_fn=lambda: app.include_router(
        command_bus_routes.router,
        include_in_schema=_include_internal_only_schema("command_bus"),
    ),
)
_include_router(
    label="intent_spine",
    flag_name="CODEXIFY_ENABLE_INTENT_ROUTES",
    include_fn=lambda: app.include_router(intents_router),
    core_surface=True,
)
_include_router(
    label="delegations",
    flag_name="CODEXIFY_ENABLE_DELEGATION_ROUTES",
    include_fn=lambda: app.include_router(delegations.router),
    core_surface=True,
)
_include_router(
    label="guardian_delegations",
    flag_name="CODEXIFY_ENABLE_GUARDIAN_DELEGATIONS_ROUTES",
    # Keep the Phase 2A proof route explicitly gated so it does not widen the
    # supported release surface before the hybrid delegation loop is proven.
    include_fn=lambda: app.include_router(guardian_delegations.router),
    default_enabled=False,
    core_surface=True,
)
_include_router(
    label="continuity_operator",
    flag_name="CODEXIFY_ENABLE_CONTINUITY_OPERATOR_ROUTES",
    include_fn=lambda: app.include_router(continuity_operator.router),
    default_enabled=False,
    core_surface=False,
)
_include_router(
    label="worktrees",
    flag_name="CODEXIFY_ENABLE_WORKTREE_ROUTES",
    include_fn=lambda: app.include_router(worktrees_router),
    default_enabled=False,
)
_include_router(
    label="sandbox",
    flag_name="CODEXIFY_ENABLE_SANDBOX_ROUTES",
    include_fn=lambda: app.include_router(sandbox_router),
    default_enabled=False,
)
_include_router(
    label="hosted_rooms",
    flag_name="CODEXIFY_ENABLE_HOSTED_ROOMS_ROUTES",
    include_fn=lambda: app.include_router(hosted_rooms.router),
    default_enabled=True,
)
_include_router(
    label="hosted_room_guest",
    flag_name="CODEXIFY_ENABLE_HOSTED_ROOM_GUEST_ROUTES",
    include_fn=lambda: app.include_router(hosted_room_guest.router),
    default_enabled=True,
)
_include_router(
    label="onboarding",
    flag_name="CODEXIFY_ENABLE_ONBOARDING_ROUTES",
    core_surface=True,
    include_fn=lambda: app.include_router(onboarding_router),
)

_include_router(
    label="direct_messages",
    flag_name="CODEXIFY_ENABLE_DIRECT_MESSAGES_ROUTES",
    # Enabled Private Preview and hosted/private tester human messaging
    # (v1-whooshd-deepseek-web and v1-friends-family-web, ADR-097).
    # Default/public Beta leaves the label unavailable. Federation and
    # Guardian execution stay disconnected.
    include_fn=lambda: app.include_router(direct_messages_router),
    default_enabled=True,
)

logger.info(
    "[routers] Router registration complete (beta_core_only=%s)",
    _BETA_CORE_ONLY,
)


# =========================
# Unique Endpoints (Not in Routers)
# =========================


# Compatibility aliases for legacy codex routes
@app.get("/codex/entries", include_in_schema=False)
def codex_entries_compat():
    """Compatibility alias for legacy clients; redirect to the canonical /api route."""
    if not _codex_routes_enabled():
        raise HTTPException(status_code=404, detail="Not Found")
    return RedirectResponse(url="/api/codex/entries")


@app.get("/codex/entries/{entry_id}", include_in_schema=False)
def codex_entry_compat(entry_id: str):
    """Compatibility alias for legacy clients; redirect to the canonical /api route."""
    if not _codex_routes_enabled():
        raise HTTPException(status_code=404, detail="Not Found")
    return RedirectResponse(url=f"/api/codex/entries/{entry_id}")


@app.get("/codex/entries/{entry_id}/export", include_in_schema=False)
def codex_entry_export_compat(entry_id: str):
    """Compatibility alias for legacy clients; redirect to the canonical /api route."""
    if not _codex_routes_enabled():
        raise HTTPException(status_code=404, detail="Not Found")
    return RedirectResponse(url=f"/api/codex/entries/{entry_id}/export")


@app.get("/codex/{entry_id}/source", include_in_schema=False)
def codex_entry_source_compat(entry_id: str):
    """Compatibility alias for codex source provenance route."""
    if not _codex_routes_enabled():
        raise HTTPException(status_code=404, detail="Not Found")
    return RedirectResponse(url=f"/api/codex/{entry_id}/source")


@app.get("/api/events", tags=["Events"])
async def stream_events(
    request: Request,
    last_id_query: int = Query(0, alias="last_id"),
    last_event_id_header: Optional[str] = Header(None, alias="Last-Event-ID"),
    api_key: str = Depends(require_operator_auth),
):
    """
    Stream domain events from the durable events_outbox as Server-Sent Events.

    - Resumes from `last_id` query param or `Last-Event-ID` header.
    - Emits a `retry: 3000` hint on connect.
    - Periodically polls the outbox and sends `ping` events when idle.
    - Deletes events up to the last delivered id so the outbox does not grow unbounded.
    """
    from starlette.responses import StreamingResponse

    async def event_stream() -> AsyncGenerator[str, None]:
        # Prefer explicit header over query, fall back to zero.
        last_id = parse_last_event_id(last_event_id_header, last_id_query)

        # Initial retry hint expected by many SSE clients.
        yield "retry: 3000\n\n"

        heartbeat_elapsed = 0.0
        heartbeat_interval = 15.0  # seconds

        while True:
            if await request.is_disconnected():
                break

            try:
                events = event_bus.fetch_events_after(
                    last_id,
                    limit=OUTBOX_BATCH_SIZE,
                    tenant_id=OUTBOX_TENANT_ID,
                )
            except Exception as exc:
                if _is_retryable_outbox_poll_error(exc):
                    logger.warning(
                        "[outbox] poll retry after id=%s (%s)",
                        last_id,
                        _summarize_outbox_poll_error(exc),
                    )
                    await asyncio.sleep(OUTBOX_POLL_INTERVAL)
                    continue
                raise

            max_id_seen = last_id

            if events:
                for ev in events:
                    ev_id_raw = ev.get("id")
                    topic = ev.get("topic") or "message"
                    payload = ev.get("payload") or {}
                    raw_tenant = ev.get("tenant_id")
                    event_tenant = normalize_outbox_tenant_id(
                        raw_tenant if isinstance(raw_tenant, str) else None
                    )
                    if event_tenant != OUTBOX_TENANT_ID:
                        continue

                    try:
                        ev_id = int(ev_id_raw)
                    except (TypeError, ValueError):
                        logger.debug(
                            "[outbox] skipping event with invalid id=%r",
                            ev_id_raw,
                        )
                        continue

                    try:
                        data_str = json.dumps(payload, default=str)
                    except Exception:
                        data_str = "{}"

                    # Emit SSE event
                    yield f"id: {ev_id}\n"
                    yield f"event: {topic}\n"
                    yield f"data: {data_str}\n\n"

                    if ev_id and ev_id > max_id_seen:
                        max_id_seen = ev_id

                # Update last_id for next poll
                last_id = max_id_seen

                # Keep outbox events intact so concurrent clients can resume
                # independently without losing events due to destructive cleanup.

                # Reset heartbeat timer
                heartbeat_elapsed = 0.0
            else:
                # No events, check heartbeat
                heartbeat_elapsed += OUTBOX_POLL_INTERVAL
                if heartbeat_elapsed >= heartbeat_interval:
                    yield f": ping\n\n"
                    heartbeat_elapsed = 0.0

            # Poll interval
            await asyncio.sleep(OUTBOX_POLL_INTERVAL)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get(
    "/api/tasks/{task_id}/events",
    tags=["Tasks"],
    include_in_schema=not _STRUCTURED_QUALIFICATION,
)
async def stream_task_events(
    request: Request,
    task_id: str,
    last_id_query: str = Query("0-0", alias="last_id"),
    last_event_id_header: Optional[str] = Header(None, alias="Last-Event-ID"),
    principal: Any = Depends(require_task_event_read_principal),
):
    """
    Stream task events from Redis by task_id as Server-Sent Events.

    - Resumes from `last_id` query param or `Last-Event-ID` header.
    - Emits a `retry: 3000` hint on connect.
    - Stops streaming on task completion, failure, or cancellation.

    Authorization (ADR-091 + ADR-092) completes before any transport side
    effect: the caller must authenticate as exactly one principal lane, the
    task must resolve through its durable `ChatCompletionAttempt` to a
    canonical thread, and that thread must pass the shared thread-read policy.
    `task_id` is an identifier, never authority. A denied request performs
    zero Redis event reads.
    """
    from starlette.responses import StreamingResponse

    # Authenticate, resolve the durable backend-task mapping, and authorize
    # its canonical thread before constructing a response or reaching Redis.
    await asyncio.to_thread(
        authorize_task_event_read, task_id, principal, chatlog_db=chatlog_db
    )

    async def event_stream() -> AsyncGenerator[str, None]:
        last_id = str(last_event_id_header or last_id_query or "0-0")
        if "-" not in last_id:
            last_id = "0-0"
        yield "retry: 3000\n\n"

        heartbeat_elapsed = 0.0
        heartbeat_interval = 15.0
        read_failures = 0
        try:
            block_ms = max(1, min(1000, int(os.getenv("TASK_EVENT_BLOCK_MS", "1000"))))
        except ValueError:
            logger.warning("[task-events] invalid transport block configuration")
            return

        while True:
            if await request.is_disconnected():
                break

            try:
                events = await asyncio.to_thread(
                    task_events.read_events_bounded,
                    task_id,
                    last_id,
                    block_ms=block_ms,
                    count=100,
                )
            except (RedisAuthenticationError, RedisAuthorizationError):
                logger.warning("[task-events] Redis access denied")
                return
            except (RedisConnectionError, RedisTimeoutError) as exc:
                read_failures += 1
                reason = (
                    "timeout" if isinstance(exc, RedisTimeoutError) else "connection"
                )
                if read_failures > 2:
                    logger.warning(
                        "[task-events] Redis read retries exhausted",
                        extra={"failure_class": reason},
                    )
                    return
                logger.warning(
                    "[task-events] Retrying Redis read", extra={"failure_class": reason}
                )
                await asyncio.sleep(0.25 * read_failures)
                continue
            except Exception as exc:
                logger.warning("[task-events] read failed: %s", exc)
                # Transport uncertainty grants no request terminal outcome.
                # Close this subscription; existing client recovery may rejoin.
                return

            read_failures = 0
            if events:
                for ev_id, ev in events:
                    data_str = json.dumps(ev.get("data") or {}, default=str)
                    yield f"id: {ev_id}\n"
                    yield f"event: {ev.get('type') or 'task.event'}\n"
                    yield f"data: {data_str}\n\n"
                    last_id = ev_id

                    if (
                        task_events.classify_event_visibility(ev.get("type") or "")
                        == "terminal"
                    ):
                        return

                heartbeat_elapsed = 0.0
            else:
                heartbeat_elapsed += block_ms / 1000.0
                if heartbeat_elapsed >= heartbeat_interval:
                    yield ": ping\n\n"
                    heartbeat_elapsed = 0.0

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/api/tasks/{task_id}/cancel", tags=["Tasks"])
async def request_task_cancel(
    task_id: str,
    api_key: str = Depends(require_account_session),
    principal: RequestUserScope = Depends(get_account_user_scope),
):
    """Mark an account-owned queued or running task as cancelled."""
    _ = api_key
    cancel_account_task(
        task_id, principal, chatlog_db=chatlog_db, cancel_task=cancel_task
    )
    return {
        "ok": True,
        "task_id": task_id,
        "cancel_requested": True,
    }


@app.get("/graph", summary="Return graph data from Neo4j", tags=["Graph"])
def get_graph(
    scope: str = "codexify",
    api_key: str = Depends(require_operator_auth),
):
    """
    Fetch graph data from Neo4j for visualization.
    Returns nodes and links for the specified scope.
    """
    _ = api_key
    if not NEO4J_AVAILABLE:
        raise HTTPException(status_code=503, detail="Neo4j driver not available")

    uri = os.getenv("NEO4J_URI", "bolt://neo4j:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = (os.getenv("NEO4J_PASSWORD") or os.getenv("NEO4J_PASS") or "").strip()
    if not password:
        raise HTTPException(
            status_code=503,
            detail="NEO4J_PASSWORD is not configured",
        )

    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to connect to Neo4j: {e}")

    nodes, links = [], []
    try:
        with driver.session() as session:
            result = session.run("MATCH (a)-[r]->(b) RETURN a, r, b LIMIT 250")
            for record in result:
                a, r, b = record["a"], record["r"], record["b"]
                nodes.extend(
                    [
                        {
                            "id": a.element_id,
                            "label": a.get(
                                "name",
                                list(a.labels)[0] if a.labels else "Node",
                            ),
                            "type": list(a.labels)[0] if a.labels else "node",
                        },
                        {
                            "id": b.element_id,
                            "label": b.get(
                                "name",
                                list(b.labels)[0] if b.labels else "Node",
                            ),
                            "type": list(b.labels)[0] if b.labels else "node",
                        },
                    ]
                )
                links.append(
                    {
                        "source": a.element_id,
                        "target": b.element_id,
                        "label": r.type,
                    }
                )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {e}")
    finally:
        driver.close()

    # Deduplicate nodes by id
    unique_nodes = {n["id"]: n for n in nodes}.values()
    return {"nodes": list(unique_nodes), "links": links}


# (Removed redundant /upload-chat endpoint; use guardian/routes/migration.py instead)


@app.get("/media/{file_path:path}", include_in_schema=False)
def serve_signed_media(
    request: Request,
    file_path: str,
    sig: Optional[str] = Query(None),
    exp: Optional[str] = Query(None),
):
    requested_path = "/" + str(Path("media") / file_path).replace("\\", "/")
    if not verify_media_signature(requested_path, sig, exp):
        raise HTTPException(status_code=401, detail="Invalid media signature")

    candidate = resolve_media_file(media_storage_path, file_path)
    relative = candidate.relative_to(media_storage_path)
    if Path(file_path).parts[:1] == ("documents",) or relative.parts[:1] == (
        "documents",
    ):
        scope = get_document_media_user_scope(request)
        guardian_db = load_guardian_db_from_env()
        if guardian_db is None:
            raise HTTPException(status_code=503, detail="Document database unavailable")
        with guardian_db.get_session() as session:
            document = session.query(UploadedDocument.mime_type).filter(
                UploadedDocument.src_url == f"/media/{relative.as_posix()}",
                UploadedDocument.deleted_at.is_(None),
            )
            if scope.multi_user_enabled:
                document = document.filter(UploadedDocument.user_id == scope.account_id)
            match = document.first()
            if match is None:
                raise HTTPException(status_code=404, detail="Document not found")
        mime_type = match[0]
        return FileResponse(
            candidate,
            media_type=(
                mime_type
                if mime_type in INLINE_DOCUMENT_TYPES
                else "application/octet-stream"
            ),
            headers=PRIVATE_DOCUMENT_HEADERS,
        )

    return FileResponse(candidate)


@app.get("/api/health/embedder", tags=["Health"])
def health_embedder():
    """Expose lightweight embedder preflight status."""
    embedder_status = dependencies.get_embedder_preflight_status()
    return {
        "status": "ok",
        "embedder": embedder_status,
    }


@app.get(
    "/api/health/retrieval",
    tags=["Health"],
    dependencies=[Depends(require_operator_auth)],
)
def health_retrieval(
    response: Response,
    q: str = Query("", description="Optional retrieval probe query."),
    k: int = Query(5, ge=1, le=50),
    namespace: Optional[str] = Query(
        None, description="Optional namespace filter for retrieval probe."
    ),
):
    """Expose content-bearing retrieval proofs only to an explicit operator."""
    response.headers["Cache-Control"] = "no-store"
    query = str(q or "").strip()
    normalized_namespace = _normalize_optional_namespace(namespace)
    worker_runtime = _vector_runtime_payload(resolve_vector_store_runtime())

    vector_store = dependencies._vector_store or get_vector_store()
    backend_store_source = "shared"
    if dependencies._vector_store is None:
        backend_store_source = "local"
    backend_runtime = _backend_vector_runtime_payload(vector_store)

    status, reason, proof_capable = _retrieval_proof_state(
        worker_runtime,
        backend_runtime,
    )
    matches: list[dict[str, Any]] = []
    search_error: str | None = None
    if query:
        try:
            matches = vector_store.search(
                query,
                k=k,
                namespace=normalized_namespace,
            )
        except Exception as exc:
            search_error = str(exc)
            if status == VECTOR_STORE_PROOF_STATUS_READY:
                status = VECTOR_STORE_PROOF_STATUS_UNPROVEN
                proof_capable = False
                reason = f"backend retrieval probe failed: {exc}"

    return {
        "status": status,
        "ok": status == VECTOR_STORE_PROOF_STATUS_READY,
        "reason": reason,
        "worker_write_runtime": worker_runtime,
        "backend_search_runtime": backend_runtime,
        "backend_store_source": backend_store_source,
        "same_runtime_as_worker": worker_runtime == backend_runtime,
        "proof_capable": proof_capable,
        "search": {
            "executed": bool(query),
            "query": query or None,
            "k": k,
            "namespace": normalized_namespace,
            "match_count": len(matches),
            "matches": matches,
            "error": search_error,
        },
    }


# =========================
# Basic Web UI (webui-basic)
# =========================

_WEBUI_BASIC_DIR = Path(__file__).resolve().parent.parent / "webui-basic"
if _WEBUI_BASIC_DIR.is_dir():

    @app.get("/ui", response_class=HTMLResponse, include_in_schema=False)
    def webui_basic_index():
        return (_WEBUI_BASIC_DIR / "index.html").read_text()

    app.mount(
        "/ui/static",
        StaticFiles(directory=str(_WEBUI_BASIC_DIR)),
        name="webui-basic",
    )
    logger.info("[webui-basic] Serving from %s at /ui", _WEBUI_BASIC_DIR)
else:
    logger.info("[webui-basic] %s not found, skipping UI mount", _WEBUI_BASIC_DIR)


# =========================
# Root Endpoint
# =========================


@app.get("/", tags=["Root"])
def root():
    """API root endpoint with basic information."""
    return {
        "service": "Guardian Codex API",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
    }


# =========================
# Module Exports
# =========================

# ADR-069 internal proof only. Shared routers also carry unrelated mutations.
# Narrow already mounted routes, preserving their dependencies and handlers.
# This cannot mount anything excluded by the manifest or a launch flag.
if _STRUCTURED_QUALIFICATION:
    _qualification_paths = {
        "GET": {
            "/openapi.json",
            "/health",
            "/api/onboarding",
            "/api/projects",
            "/projects",
            "/api/connections",
            "/api/connections/{connection_id}",
            "/api/connect/notion/status",
            "/api/knowledge/notion/search",
            "/api/knowledge/notion/read/{object_id}",
            "/api/imports/notion",
            "/api/documents/{document_id}",
            "/api/media/document-artifacts",
            "/api/media/document-artifacts/{artifact_id}",
            "/api/media/documents",
            "/api/media/documents/{document_id}",
            "/api/media/documents/{document_id}/structured",
            "/api/media/documents/{document_id}/structured/attachments/{key}",
            "/media/{file_path:path}",
        },
        "POST": {
            "/api/auth/register",
            "/api/auth/login",
            "/api/auth/logout",
            "/api/connect/notion/configure",
            "/api/connect/notion/validate",
            "/api/connect/notion/disconnect",
            "/api/imports/notion",
            "/api/imports/notion/{job_id}/cancel",
        },
        "PATCH": {"/api/onboarding"},
    }
    if _SUPPORTED_PROFILE_MANIFEST.version >= 2:
        access_path = "/api/media/documents/{document_id}/guardian-access"
        _qualification_paths["GET"].update(
            {
                access_path,
                "/api/chat/threads",
                "/api/chat/threads/{thread_id}",
                "/api/chat/threads/{thread_id}/tasks",
                "/api/chat/{thread_id}/messages",
            }
        )
        # This SSE handler lives on the app rather than the chat router.
        if "api_chat" in app.state.supported_profile_enabled_labels:
            _qualification_paths["GET"].add("/api/tasks/{task_id}/events")
        _qualification_paths["PUT"] = {access_path}
        _qualification_paths["POST"].update(
            {
                "/api/chat/threads",
                "/api/chat/{thread_id}/messages",
                "/api/chat/{thread_id}/complete",
            }
        )
    app.router.routes[:] = [
        route
        for route in app.routes
        if getattr(route, "methods", None)
        and all(
            route.path in _qualification_paths.get("GET" if m == "HEAD" else m, ())
            for m in route.methods
        )
    ]


# Export app and selected globals for tests and ASGI servers
__all__ = ["app", "chatlog_db", "EPHEMERAL_MEMORY"]

logger.info("[guardian_api] Module loaded successfully")


# Regression guard: ensure core exports remain present (fail loudly if truncated).
if __name__ == "guardian.guardian_api":
    assert app is not None, "guardian_api.app missing"
