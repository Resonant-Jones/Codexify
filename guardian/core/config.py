# guardian/core/config.py
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Module-level logger for config coherence reporting
logger = logging.getLogger(__name__)

_DEFAULT_ALIBABA_API_BASE = (
    "https://dashscope-us.aliyuncs.com/compatible-mode/v1"
)
_DEFAULT_DEEPSEEK_BASE = "https://api.deepseek.com"
_DEFAULT_MINIMAX_ANTHROPIC_API_BASE = "https://api.minimax.io/anthropic"
SUPPORTED_ROUTED_LLM_PROVIDERS: tuple[str, ...] = (
    "local",
    "openai",
    "groq",
    "deepseek",
    "alibaba",
    "minimax",
)
SUPPORTED_ROUTED_CLOUD_LLM_PROVIDERS: tuple[str, ...] = tuple(
    provider
    for provider in SUPPORTED_ROUTED_LLM_PROVIDERS
    if provider != "local"
)
ROUTER_SUPPORTED_LLM_PROVIDERS: tuple[str, ...] = (
    "local",
    "groq",
    "openai",
    "deepseek",
    "alibaba",
    "minimax",
)
_ROUTER_SUPPORTED_LLM_PROVIDER_TEXT = ", ".join(ROUTER_SUPPORTED_LLM_PROVIDERS)
CLOUD_LLM_PROVIDERS = frozenset(
    provider
    for provider in ROUTER_SUPPORTED_LLM_PROVIDERS
    if provider != "local"
)
VECTOR_STORE_BACKEND_CHROMA = "chroma"
VECTOR_STORE_BACKEND_FAISS = "faiss"
SUPPORTED_VECTOR_STORE_BACKENDS: tuple[str, ...] = (
    VECTOR_STORE_BACKEND_CHROMA,
    VECTOR_STORE_BACKEND_FAISS,
)
DEFAULT_VECTOR_STORE_BACKEND = VECTOR_STORE_BACKEND_CHROMA
DEFAULT_VECTOR_STORE_CHROMA_PATH = "./.chroma"
DEFAULT_VECTOR_STORE_COLLECTION = "codexify_vault_supported"
VECTOR_STORE_PROOF_STATUS_READY = "ready"
VECTOR_STORE_PROOF_STATUS_UNPROVEN = "unproven"
VECTOR_STORE_PROOF_STATUS_MISMATCH = "mismatch"

GRAPH_BACKEND_NOOP = "noop"
GRAPH_BACKEND_NEO4J = "neo4j"
VALID_GRAPH_BACKENDS: tuple[str, ...] = (
    GRAPH_BACKEND_NOOP,
    GRAPH_BACKEND_NEO4J,
)
DEFAULT_GRAPH_BACKEND = GRAPH_BACKEND_NOOP


def _normalize_model_setting(value: str | None) -> str:
    normalized = str(value or "").strip()
    if normalized.lower() in {"", "auto"}:
        return ""
    return normalized


class Settings(BaseSettings):
    """
    Manages application settings using Pydantic.
    Settings are loaded from environment variables or a .env file.
    """

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    CODEXIFY_INFERENCE_ZERO_PROFILE: Literal["off", "IZ-A", "IZ-B"] = Field(
        default="off",
        description=(
            "Inference policy for participating capabilities. Both IZ profiles "
            "forbid generative warmup. Selection alone does not prove coverage."
        ),
    )

    @property
    def generation_warmup_allowed(self) -> bool:
        return self.CODEXIFY_INFERENCE_ZERO_PROFILE == "off"

    LLM_PROVIDER: str = Field(
        default="local",
        description=(
            "The LLM provider to use. Runtime-supported values: "
            f"{_ROUTER_SUPPORTED_LLM_PROVIDER_TEXT}."
        ),
    )
    CODEXIFY_CONFIG_SOURCE: str = Field(
        default="strict",
        description=(
            "Select which settings system coherence checks should trust: "
            "'strict' (default, fail closed on mismatch), 'core' (trust guardian.core.config), "
            "or 'legacy' (trust guardian.config.core)."
        ),
    )
    ALLOW_CLOUD_PROVIDERS: bool = Field(
        default=False,
        description=(
            "Safety switch: when false, cloud providers (openai/groq/deepseek/alibaba/minimax) are disallowed and local must be used. "
            "Set to true only if you intentionally want cloud fallback."
        ),
    )
    CODEXIFY_LOCAL_ONLY_MODE: bool = Field(
        default=True,
        description=(
            "Fail-closed egress guard. When true, all outbound non-local egress is blocked."
        ),
    )
    CODEXIFY_MULTI_USER_ENABLED: bool = Field(
        default=False,
        description=(
            "Backend auth gate for multi-user deployments. When false, Guardian keeps the single-user fallback path."
        ),
    )
    CODEXIFY_EGRESS_ALLOWLIST: str = Field(
        default="",
        description=(
            "Comma-separated outbound capability allowlist used when CODEXIFY_LOCAL_ONLY_MODE=false. "
            "Supported entries include: openai, groq, deepseek, alibaba, minimax, github, elevenlabs, deepgram, federation, webhook."
        ),
    )
    LLM_MODEL: str = Field(
        default="local-chat",
        description=(
            "Logical model route to pass to the selected local LLM provider. "
            "Set an exact model explicitly when exact-model execution is required."
        ),
    )
    DEFAULT_LOCAL_MODEL: str = Field(
        default="local-chat",
        description="Provider-owned logical route for local chat completions.",
    )
    DEFAULT_OPENAI_MODEL: str = Field(
        default="gpt-4o",
        description="Default chat model for OpenAI completions.",
    )
    OPENAI_MODEL: str | None = Field(
        default=None,
        description="Optional explicit chat model for OpenAI completions.",
    )
    OPENAI_GPT6_MODELS: str = Field(
        default="",
        description="Comma-separated GPT-6 Sol, Terra, and Luna chat models enabled for this deployment.",
    )
    DEFAULT_GROQ_MODEL: str = Field(
        default="moonshotai/kimi-k2-instruct-0905",
        description="Default chat model for Groq completions.",
    )
    GROQ_MODEL: str | None = Field(
        default=None,
        description="Optional explicit chat model for Groq completions.",
    )
    DEEPSEEK_API_KEY: str | None = Field(
        default=None,
        description="API key for DeepSeek.",
    )
    DEEPSEEK_BASE_URL: str | None = Field(
        default=_DEFAULT_DEEPSEEK_BASE,
        description="Base URL for DeepSeek's OpenAI-compatible API endpoint.",
    )
    DEEPSEEK_MODEL_DISCOVERY_URL: str | None = Field(
        default=None,
        description=(
            "Optional override for DeepSeek's live model index endpoint. "
            "Defaults to deriving /models from DEEPSEEK_BASE_URL."
        ),
    )
    DEEPSEEK_MODEL_DISCOVERY_TIMEOUT_SECONDS: float = Field(
        default=3.0,
        description=(
            "Timeout for DeepSeek live model index discovery requests (seconds)."
        ),
    )
    DEEPSEEK_CHAT_MODEL: str | None = Field(
        default="deepseek-v4-flash",
        description="Default chat model for DeepSeek completions.",
    )
    DOCUMENT_EMBED_EXECUTION_TIMEOUT_SECONDS: float = Field(
        default=120.0,
        gt=0,
        le=600,
        allow_inf_nan=False,
        description="Maximum active document embedding execution, including model startup.",
    )
    DOCUMENT_EMBED_STALE_SECONDS: float = Field(
        default=900.0,
        gt=0,
        le=86400,
        allow_inf_nan=False,
        description=(
            "Age after which a document left in 'processing' by a killed embed "
            "worker is treated as abandoned and terminally failed by the "
            "document embed worker's sweeper."
        ),
    )
    DOCUMENT_EMBED_SWEEP_INTERVAL_SECONDS: float = Field(
        default=60.0,
        gt=0,
        le=3600,
        allow_inf_nan=False,
        description=(
            "Interval between abandoned-processing sweeps inside the existing "
            "document embed worker process."
        ),
    )
    DOCUMENT_EMBED_SWEEP_BATCH_LIMIT: int = Field(
        default=50,
        ge=1,
        le=1000,
        description=(
            "Maximum number of abandoned documents claimed per sweep pass."
        ),
    )

    EMBEDDER_PROVIDER: str = Field(
        default="local_api",
        description=(
            "Embedding provider for MemoryOS and vector flows. "
            "Supported values include local aliases ('local', 'local_api') and cloud providers (for example 'openai')."
        ),
    )
    EMBEDDING_MODEL: str | None = Field(
        default=None,
        description=(
            "Embedding model identifier passed to the selected EMBEDDER_PROVIDER. "
            "Set via environment variables; no default model is assumed."
        ),
    )
    CODEXIFY_VECTOR_STORE: str = Field(
        default=DEFAULT_VECTOR_STORE_BACKEND,
        description=(
            "Canonical vector-store backend shared by backend retrieval and "
            "document embedding workers. Supported values: chroma, faiss."
        ),
    )
    CODEXIFY_CHROMA_PATH: str = Field(
        default=DEFAULT_VECTOR_STORE_CHROMA_PATH,
        description=(
            "Persistent Chroma path for the canonical vector-store runtime."
        ),
    )
    CODEXIFY_COLLECTION: str = Field(
        default=DEFAULT_VECTOR_STORE_COLLECTION,
        description=(
            "Collection name for the canonical Chroma vector-store runtime."
        ),
    )
    LLM_FALLBACK_ORDER: list[str] = Field(
        default_factory=lambda: ["local", "openai", "groq"],
        description=(
            "Provider failover order for chat completions. Used by retry/fallback logic to attempt local first, then cloud providers."
        ),
    )
    # NOTE: We keep only *defaults* here. A UI model selector should usually query the
    # local provider (e.g., Ollama) for installed models rather than hard-coding a full
    # catalog in config.
    # --- Local (Ollama OpenAI-compatible) routing ---
    LOCAL_BASE_URL: str = Field(
        default="http://127.0.0.1:8000/v1",
        description="Base URL for the local OpenAI-compatible API (e.g., Whoosh'd MLX-VLM bridge).",
    )
    LOCAL_DOCKER_FALLBACK_BASE_URL: str = Field(
        default="http://host.docker.internal:8000",
        description=(
            "Optional Docker-host bridge fallback for local gateway when "
            "LOCAL_BASE_URL points to localhost/loopback inside containers."
        ),
    )
    CODEXIFY_LOCAL_DOCKER_FALLBACK_ENABLED: bool = Field(
        default=False,
        description=(
            "Opt-in local Docker host bridge fallback when LOCAL_BASE_URL "
            "points at localhost/loopback from inside a container."
        ),
    )
    CODEXIFY_LOCAL_ENDPOINT_CHAIN: str | None = Field(
        default=None,
        description=(
            "Optional comma-separated ordered local endpoint chain used for "
            "local discovery and execution. When unset, the documented local "
            "Docker Compose path remains the supported default posture."
        ),
    )
    CODEXIFY_CODEX_BIN: str = Field(
        default="codex",
        description=(
            "Path or command name for the Codex CLI used by delegation worker execution."
        ),
    )
    CODEXIFY_CODEX_TIMEOUT_SECONDS: int = Field(
        default=900,
        description=("Timeout budget for a Codex delegation run in seconds."),
    )
    LOCAL_COMPAT_FIRST: bool = Field(
        default=False,
        description=(
            "When true, prefer the OpenAI-compatible /v1 surface before "
            "Ollama-native endpoints for local execution."
        ),
    )
    LOCAL_PREFER_OPENAI_COMPAT: bool = Field(
        default=False,
        description=("Backward-compatible alias for LOCAL_COMPAT_FIRST."),
    )
    LOCAL_ENABLE_OLLAMA_GENERATE_FALLBACK: bool = Field(
        default=False,
        description=(
            "Allow /api/generate as a last-resort local execution fallback."
        ),
    )
    LOCAL_API_KEY: str = Field(
        default="local",
        description="API key placeholder for the local OpenAI-compatible API (often ignored by Ollama).",
    )
    LOCAL_PROVIDER_DISPLAY_NAME: str | None = Field(
        default=None,
        description=(
            "Optional display name for the local OpenAI-compatible provider in "
            "catalog/UI surfaces, e.g. Whoosh'd."
        ),
    )
    LOCAL_PROVIDER_VENDOR: str | None = Field(
        default=None,
        description=(
            "Optional vendor/runtime label for the local OpenAI-compatible "
            "provider source metadata, e.g. whooshd."
        ),
    )
    LOCAL_RUNTIME_PRESET: str = Field(
        default="",
        description=(
            "Named local-runtime preset key, e.g. whooshd-mlx, ollama, "
            "lmstudio, or custom-openai-compatible."
        ),
    )
    WHOOSHD_MANAGED: bool = Field(
        default=False,
        description="When true, Codexify may auto-start Whoosh'd as a managed sidecar process.",
    )
    WHOOSHD_HOST: str = Field(
        default="127.0.0.1",
        description="Host for the Whoosh'd sidecar process.",
    )
    WHOOSHD_PORT: int = Field(
        default=8000,
        ge=1,
        le=65535,
        description="Port for the Whoosh'd sidecar process.",
    )
    WHOOSHD_COMMAND: str = Field(
        default="python -m uvicorn whooshd.app:app",
        description="Launch command for the Whoosh'd sidecar (development). Use 'whooshd serve' when CLI is available.",
    )
    WHOOSHD_WORKING_DIR: str | None = Field(
        default=None,
        description="Working directory for the Whoosh'd sidecar process. Defaults to the Whoosh'd project root.",
    )
    WHOOSHD_MODEL_REGISTRY_PATH: str | None = Field(
        default=None,
        description="Path to Whoosh'd model registry YAML for clean model aliases.",
    )
    WHOOSHD_STARTUP_TIMEOUT_SECONDS: float = Field(
        default=90.0,
        ge=5.0,
        description="Maximum seconds to wait for Whoosh'd to become ready after launch.",
    )
    WHOOSHD_HEALTH_POLL_INTERVAL_SECONDS: float = Field(
        default=1.0,
        ge=0.25,
        description="Polling interval for Whoosh'd readiness checks.",
    )
    WHOOSHD_STOP_ON_EXIT: bool = Field(
        default=True,
        description="When true, stop the Whoosh'd sidecar process when Codexify exits.",
    )
    LOCAL_LLM_MODEL: str = Field(
        default="local-chat",
        description="Provider-owned logical route for local chat completions.",
    )
    LOCAL_CHAT_MODEL: str = Field(
        default="local-chat",
        description=(
            "Logical local-chat route used by supported profile validation. "
            "An operator may override it with an exact provider-advertised model."
        ),
    )
    LOCAL_VISION_MODEL: str | None = Field(
        default=None,
        description="Optional local vision model identifier for image turns.",
    )
    LOCAL_GGUF_MODEL: str | None = Field(
        default=None,
        description="Optional local GGUF model identifier for smoke/runtime diagnostics.",
    )
    CODEXIFY_WHOOSHD_THREADWAKE_SEGMENTS_ENABLED: bool = Field(
        default=False,
        description=(
            "When true, emit threadwake segment metadata to Whoosh'd local provider "
            "so Whoosh'd can identify cacheable prompt layers. "
            "Only takes effect when LOCAL_PROVIDER_VENDOR is 'whooshd'."
        ),
    )
    CODEXIFY_WHOOSHD_THREADWAKE_MODE: str = Field(
        default="observe",
        description="Default ThreadWake mode when segments are enabled (observe | ephemeral | session).",
    )
    CODEXIFY_WHOOSHD_THREADWAKE_SCOPE: str = Field(
        default="thread",
        description="Default ThreadWake scope when segments are enabled (thread | project | user).",
    )
    LOCAL_EMBEDDING_MODEL: str | None = Field(
        default=None,
        description=(
            "Deprecated in favor of LOCAL_EMBED_MODEL. Set LOCAL_EMBED_MODEL in the environment."
        ),
    )
    GROQ_API_KEY: str | None = Field(
        default=None, description="API key for Groq."
    )
    GROQ_BASE_URL: str | None = Field(
        default=None,
        description="Optional override for the Groq-compatible OpenAI base URL.",
    )
    GROQ_MODEL_DISCOVERY_URL: str | None = Field(
        default=None,
        description=(
            "Optional override for Groq's live model index endpoint. "
            "Defaults to deriving /models from GROQ_BASE_URL."
        ),
    )
    GROQ_MODEL_DISCOVERY_TIMEOUT_SECONDS: float = Field(
        default=3.0,
        description=(
            "Timeout for Groq live model index discovery requests (seconds)."
        ),
    )
    OPENAI_API_KEY: str | None = Field(
        default=None, description="API key for OpenAI."
    )
    OPENAI_BASE_URL: str | None = Field(
        default=None,
        description="Optional override for the OpenAI API base URL.",
    )
    ALIBABA_API_KEY: str | None = Field(
        default=None,
        description="API key for Alibaba Cloud DashScope / Model Studio.",
    )
    ALIBABA_API_BASE: str | None = Field(
        default=_DEFAULT_ALIBABA_API_BASE,
        description=(
            "Base URL for Alibaba Cloud DashScope's OpenAI-compatible API endpoint."
        ),
    )
    ALIBABA_MODEL: str | None = Field(
        default=None,
        description="Optional default chat model for Alibaba Cloud DashScope.",
    )
    ALIBABA_TIMEOUT_SECONDS: float = Field(
        default=60.0,
        description=(
            "Timeout for Alibaba Cloud DashScope chat completion requests (seconds)."
        ),
    )
    ALIBABA_MODEL_DISCOVERY_URL: str | None = Field(
        default=None,
        description=(
            "Optional override for Alibaba's live model index endpoint. "
            "Defaults to deriving /models from ALIBABA_API_BASE."
        ),
    )
    ALIBABA_MODEL_DISCOVERY_TIMEOUT_SECONDS: float = Field(
        default=3.0,
        description=(
            "Timeout for Alibaba live model index discovery requests (seconds)."
        ),
    )
    MINIMAX_API_KEY: str | None = Field(
        default=None, description="API key for MiniMax."
    )
    MINIMAX_API_BASE: str | None = Field(
        default=_DEFAULT_MINIMAX_ANTHROPIC_API_BASE,
        description=(
            "Base URL for MiniMax's direct API endpoint. Defaults to the "
            "Anthropic-compatible MiniMax surface."
        ),
    )
    MINIMAX_API_FLAVOR: str = Field(
        default="anthropic",
        description=(
            "MiniMax API surface to use: 'openai' for /chat/completions or "
            "'anthropic' for /v1/messages."
        ),
    )
    MINIMAX_ANTHROPIC_VERSION: str = Field(
        default="2023-06-01",
        description=(
            "Anthropic API version header used when MINIMAX_API_FLAVOR=anthropic."
        ),
    )
    MINIMAX_MODEL: str | None = Field(
        default="MiniMax-M2.7",
        description=(
            "Optional default chat model for MiniMax. Defaults to the "
            "Anthropic-compatible M2.7 model."
        ),
    )
    MINIMAX_TIMEOUT_SECONDS: float = Field(
        default=60.0,
        description="Timeout for MiniMax chat completion requests (seconds).",
    )
    MINIMAX_MODEL_DISCOVERY_URL: str | None = Field(
        default=None,
        description=(
            "Optional override for MiniMax's live model index endpoint. "
            "Defaults to deriving /models from MINIMAX_API_BASE."
        ),
    )
    MINIMAX_MODEL_DISCOVERY_TIMEOUT_SECONDS: float = Field(
        default=3.0,
        description=(
            "Timeout for MiniMax live model index discovery requests (seconds)."
        ),
    )
    GUARDIAN_API_KEY: str | None = Field(
        default=None,
        description="Primary API key for Guardian HTTP auth.",
    )
    GUARDIAN_API_KEYS: str | None = Field(
        default=None,
        description="Comma-separated additional API keys for Guardian HTTP auth.",
    )
    CODEXIFY_GITHUB_WATCHDOG_WEBHOOK_SECRET: str | None = Field(
        default=None,
        description=(
            "Server-side GitHub App webhook secret for authenticated "
            "Watchdog delivery intake."
        ),
    )
    CODEXIFY_GITHUB_WATCHDOG_APP_ID: str | None = Field(
        default=None,
        description=(
            "Server-side GitHub App ID used only for Watchdog installation "
            "authentication. No default is permitted."
        ),
    )
    CODEXIFY_GITHUB_WATCHDOG_APP_PRIVATE_KEY: str | None = Field(
        default=None,
        description=(
            "Server-side GitHub App private key used only to mint short-lived "
            "Watchdog App JWTs. No default is permitted."
        ),
    )
    CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_PROVIDER: str | None = Field(
        default=None,
        description=(
            "Operator-selected provider for inert GitHub Watchdog automated "
            "review policy snapshots. No default provider is selected."
        ),
    )
    CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_MODEL: str | None = Field(
        default=None,
        description=(
            "Operator-selected model for inert GitHub Watchdog automated "
            "review policy snapshots. No default model is selected."
        ),
    )
    CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_INFERENCE_MODE: str | None = (
        Field(
            default=None,
            description=(
                "Optional existing reasoning-mode value snapshotted for a "
                "future GitHub Watchdog automated review execution."
            ),
        )
    )
    CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_ESCALATION_MODE: str = Field(
        default="disabled",
        description=(
            "GitHub Watchdog automatic-review escalation posture: disabled "
            "or explicit_only. This setting never triggers escalation."
        ),
    )
    CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_ESCALATION_PROVIDER: (
        str | None
    ) = Field(
        default=None,
        description=(
            "Explicit-only GitHub Watchdog escalation provider snapshot; "
            "inert until a separately authorized execution slice."
        ),
    )
    CODEXIFY_GITHUB_WATCHDOG_AUTOMATED_REVIEW_ESCALATION_MODEL: str | None = (
        Field(
            default=None,
            description=(
                "Explicit-only GitHub Watchdog escalation model snapshot; "
                "inert until a separately authorized execution slice."
            ),
        )
    )
    GUARDIAN_DATABASE_URL: str | None = Field(
        default=None,
        description="Primary Postgres connection URL for Guardian chatlog DB.",
    )
    CODEXIFY_GUARDIAN_PROJECTS_DIR: str | None = Field(
        default=None,
        description=(
            "Stage 2K.1 (ADR-065): explicit operator/instance setting for the "
            "Guardian Projects Directory that hosts guardian_managed "
            "RepositoryBindings. When unset, repository-backed Project "
            "creation is unavailable with needs_configuration; no cwd, source "
            "checkout, home, or container fallback is permitted. Canonical "
            "filesystem resolution occurs in repository_authority.py and does "
            "not create directories at Settings import time."
        ),
    )
    DATA_STORAGE_PATH: str = Field(
        default="./data", description="Path for MemoryOS data storage."
    )
    AGENT_TIMEOUT_SECONDS: int = Field(
        default=30, description="Timeout in seconds for agent execution."
    )
    AGENT_MAX_ATTEMPTS: int = Field(
        default=5,
        description="Maximum retry attempts for mutating delegated steps.",
    )
    AGENT_MIN_ATTEMPTS_BEFORE_ABORT: int = Field(
        default=2,
        description=(
            "Minimum attempts before early-abort retry heuristics may escalate."
        ),
    )
    AGENT_NO_PROGRESS_WINDOW: int = Field(
        default=2,
        description=(
            "Consecutive no-progress attempts required before early escalation."
        ),
    )
    AGENT_MAX_SAME_SIGNATURE_REPEATS: int = Field(
        default=2,
        description=(
            "Maximum repeated identical failure signatures before escalation."
        ),
    )
    AGENT_REGRESSION_LIMIT: int = Field(
        default=2,
        description=(
            "Maximum allowed regression in failing tests versus best-so-far attempt."
        ),
    )
    AGENT_AUTO_ROLLBACK_ON_FAIL: bool = Field(
        default=True,
        description=(
            "When true, failed runs auto-clean their worktree/branch unless escalated."
        ),
    )
    AGENT_VALIDATOR_MODEL_ENABLED: bool = Field(
        default=False,
        description=(
            "Enable optional validator pre-step for writing/improving tests."
        ),
    )
    AGENT_REQUIRE_TWO_COMMITS: bool = Field(
        default=True,
        description=(
            "Require exactly two commits for each successful mutating step."
        ),
    )
    AGENT_VALIDATION_COMMIT_ALLOW_EMPTY: bool = Field(
        default=True,
        description=(
            "Allow empty validation-boundary commit to avoid repository metadata churn."
        ),
    )
    PROVIDER_MAX_RETRIES: int = Field(
        default=3,
        description="Max retry attempts for provider requests (applies to local/openai/groq/deepseek).",
    )
    PROVIDER_RETRY_BASE_SECONDS: float = Field(
        default=0.5,
        description="Base delay for exponential backoff retries (seconds).",
    )
    PROVIDER_RETRY_MAX_SECONDS: float = Field(
        default=8.0,
        description="Maximum delay between retries (seconds).",
    )
    PROVIDER_RETRY_JITTER_SECONDS: float = Field(
        default=0.2,
        description="Random jitter added to retry sleep to avoid thundering herd (seconds).",
    )
    LLM_REQUEST_TIMEOUT_SECONDS: int = Field(
        default=60,
        description="Timeout for individual LLM completion requests (seconds).",
    )
    LOCAL_REQUEST_CONNECT_TIMEOUT_SECONDS: float = Field(
        default=10.0,
        description=(
            "Connect timeout for local model requests in seconds. Kept short so "
            "unreachable local runtimes fail quickly even when read timeouts are extended."
        ),
    )
    LOCAL_EXTENDED_THINKING_TIMEOUT_SECONDS: float = Field(
        default=300.0,
        description=(
            "Read timeout for local long-thinking models such as Qwen 3.x/QwQ, in seconds."
        ),
    )
    LOCAL_EXTENDED_THINKING_MODEL_PATTERNS: str = Field(
        default="qwen3.5,qwen-3.5,qwen 3.5,qwen3,qwen-3,qwen 3,qwq",
        description=(
            "Comma-separated substrings used to classify local models that may spend "
            "multiple minutes reasoning before emitting tokens."
        ),
    )
    LOCAL_DEFAULT_NO_THINK_ENABLED: bool = Field(
        default=True,
        description=(
            "When true, eligible local reasoning-capable Qwen 3 models receive a "
            "runtime '/no_think' instruction so they respond in fast mode by default."
        ),
    )
    LOCAL_NO_THINK_MODEL_PATTERNS: str = Field(
        default="qwen3.5,qwen-3.5,qwen 3.5,qwen3,qwen-3,qwen 3",
        description=(
            "Comma-separated substrings used to identify local models that should "
            "default to Qwen's non-thinking mode via prompt instruction."
        ),
    )
    LOCAL_NO_THINK_SKIP_MODEL_PATTERNS: str = Field(
        default="thinking-2507,qwen3.5-thinking,qwen-3.5-thinking,qwen 3.5 thinking,qwen3-thinking,qwen-3-thinking,qwen 3 thinking,instruct-2507",
        description=(
            "Comma-separated substrings that opt local models out of automatic "
            "'/no_think' injection, such as fixed-mode Qwen releases."
        ),
    )
    LOCAL_NO_THINK_INSTRUCTION: str = Field(
        default="/no_think",
        description=(
            "Prompt instruction appended for local Qwen-style models when "
            "LOCAL_DEFAULT_NO_THINK_ENABLED is true."
        ),
    )
    EMBEDDING_REQUEST_TIMEOUT_SECONDS: int = Field(
        default=30,
        description="Timeout for individual embedding requests (seconds).",
    )
    PROMPT_DIR_PATH: str | None = Field(
        default=None,
        description="Optional absolute path to the prompts directory.",
    )
    GUARDIAN_ENABLE_GRAPH_LOGGING: bool = Field(
        default=False,
        description="Enable graph logging of messages (Neo4j integration).",
    )
    GUARDIAN_GRAPH_LOGGING_MODE: str = Field(
        default="noop",
        description="Graph logging mode (e.g., 'noop', 'neo4j', 'stub').",
    )
    GUARDIAN_ENABLE_GRAPH_CONTEXT: bool = Field(
        default=False,
        description="Enable using graph-derived context during completions.",
    )
    CODEXIFY_ENABLE_GRAPH_WRITES: bool = Field(
        default=False,
        description=(
            "Master runtime gate for graph-write persistence. When false, "
            "the graph backend factory always returns NoopGraphBackendAdapter "
            "regardless of CODEXIFY_GRAPH_BACKEND or Neo4j availability."
        ),
    )
    CODEXIFY_GRAPH_BACKEND: str = Field(
        default="noop",
        description=(
            "Graph backend adapter selection. Valid values: 'noop' (default), 'neo4j'. "
            "Only effective when CODEXIFY_ENABLE_GRAPH_WRITES=true. "
            "Neo4j container presence alone does not enable graph writes."
        ),
    )
    NEO4J_URI: str = Field(
        default="bolt://neo4j:7687",
        description="Neo4j Bolt URI used by graph-write backend adapter.",
    )
    NEO4J_USER: str = Field(
        default="neo4j",
        description="Neo4j username used by graph-write backend adapter.",
    )
    NEO4J_PASSWORD: str = Field(
        default="",
        description="Neo4j password used by graph-write backend adapter.",
    )
    NEO4J_DATABASE: str = Field(
        default="neo4j",
        description="Neo4j database used by graph-write backend adapter.",
    )
    GUARDIAN_DEV_MODE: bool = Field(
        default=False,
        description="Enable dev-only routes such as /dev/*.",
    )
    GUARDIAN_BROWSER_HOST_ATTACHMENT_DEV_ENABLED: bool = Field(
        default=False,
        description=(
            "Enable the development-only Browser Host attachment-grant HTTP adapter."
        ),
    )
    GUARDIAN_BROWSER_HOST_NEGOTIATION_DEV_ENABLED: bool = Field(
        default=False,
        description=(
            "Enable the credential-free development-only Browser Host negotiation HTTP adapter."
        ),
    )
    GUARDIAN_FEDERATION_ENABLED: bool = Field(
        default=False,
        description="Master gate for all federation endpoints.",
    )
    GUARDIAN_FEDERATION_REQUIRE_SIGNED_POLICY: bool = Field(
        default=True,
        description="Require a valid signed trust policy before federation requests are accepted.",
    )
    GUARDIAN_FEDERATION_TRUST_POLICY_JSON: str | None = Field(
        default=None,
        description="JSON trust policy controlling allowed federation peers/origins.",
    )
    GUARDIAN_FEDERATION_TRUST_POLICY_SIGNATURE: str | None = Field(
        default=None,
        description="Base64url HMAC signature for GUARDIAN_FEDERATION_TRUST_POLICY_JSON.",
    )
    GUARDIAN_FEDERATION_POLICY_SIGNING_KEY: str | None = Field(
        default=None,
        description="Optional signing key used to verify federation trust policy signatures.",
    )
    WS_RPC_RATE_LIMIT_CAPACITY: int = Field(
        default=30,
        description="Max websocket RPC requests available per token bucket window.",
    )
    WS_RPC_RATE_LIMIT_REFILL_PER_SECOND: float = Field(
        default=10.0,
        description="Tokens replenished per second for websocket RPC rate limiting.",
    )
    WS_RPC_RATE_LIMIT_NAMESPACE: str = Field(
        default="guardian:ws:rate_limit",
        description="Redis/in-memory namespace prefix for websocket rate limit keys.",
    )
    WS_RPC_IDLE_TIMEOUT_SECONDS: float = Field(
        default=60.0,
        description="Max idle seconds for websocket RPC connections before disconnect.",
    )
    WS_RPC_MAX_CONNECTIONS: int = Field(
        default=200,
        description="Maximum concurrent websocket RPC connections allowed.",
    )
    REMOTE_RECALL_ENABLED: bool = Field(
        default=False,
        description=(
            "Master gate for the Remote Recall Search-as-RAG web-evidence lane. "
            "When false (default), no external web search is invoked even when the "
            "retrieval posture resolves to explicit global search. Remote Recall "
            "remains off by default to preserve the local-only beta posture."
        ),
    )
    REMOTE_RECALL_PROVIDER: str = Field(
        default="groq",
        description=(
            "Provider-neutral Search-as-RAG adapter target. 'groq' is the first "
            "implemented adapter. Only takes effect when REMOTE_RECALL_ENABLED=true."
        ),
    )
    REMOTE_RECALL_MAX_RESULTS: int = Field(
        default=5,
        ge=1,
        le=20,
        description=(
            "Client-side cap on the number of Remote Recall evidence items "
            "returned for synthesis after the intake gate."
        ),
    )
    REMOTE_RECALL_TIMEOUT_SECONDS: float = Field(
        default=20.0,
        ge=1.0,
        description=(
            "Bounded timeout for a single Remote Recall provider adapter call."
        ),
    )
    GROQ_WEB_SEARCH_ENABLED: bool = Field(
        default=False,
        description=(
            "Feature flag for the Groq web-search adapter. Must be true in "
            "addition to REMOTE_RECALL_ENABLED=true, ALLOW_CLOUD_PROVIDERS=true, "
            "CODEXIFY_LOCAL_ONLY_MODE=false, a present GROQ_API_KEY, and an "
            "egress-allowed 'groq' target before any Groq web search executes."
        ),
    )
    GROQ_WEB_SEARCH_MODEL: str = Field(
        default="groq/compound-mini",
        description=(
            "Groq Compound system model id used for built-in web search. "
            "Official Groq web search is supported on the 'groq/compound' and "
            "'groq/compound-mini' Compound systems."
        ),
    )

    def model_post_init(self, __context) -> None:
        legacy_openai_model = _normalize_model_setting(
            os.getenv("OPENAI_MODEL_CHAT")
        )
        if legacy_openai_model and not _normalize_model_setting(
            self.OPENAI_MODEL
        ):
            self.OPENAI_MODEL = legacy_openai_model
            logger.warning(
                "[config] OPENAI_MODEL_CHAT is deprecated; use OPENAI_MODEL."
            )

        legacy_cloud_model = _normalize_model_setting(
            os.getenv("DEFAULT_CLOUD_MODEL")
        )
        if (
            legacy_cloud_model
            and not _normalize_model_setting(self.GROQ_MODEL)
            and str(self.LLM_PROVIDER or "").strip().lower() == "groq"
        ):
            self.GROQ_MODEL = legacy_cloud_model
            logger.warning(
                "[config] DEFAULT_CLOUD_MODEL is deprecated for Groq; use GROQ_MODEL."
            )
        if not str(getattr(self, "DEEPSEEK_BASE_URL", "") or "").strip():
            self.DEEPSEEK_BASE_URL = _DEFAULT_DEEPSEEK_BASE
        if not _normalize_model_setting(
            getattr(self, "DEEPSEEK_CHAT_MODEL", None)
        ):
            self.DEEPSEEK_CHAT_MODEL = "deepseek-v4-flash"


# Create a singleton instance that can be imported across the application
settings = Settings()


@dataclass(frozen=True)
class VectorStoreRuntimeConfig:
    backend: str
    chroma_path: str
    collection: str

    def as_dict(self) -> dict[str, str]:
        return {
            "backend": self.backend,
            "chroma_path": self.chroma_path,
            "collection": self.collection,
        }


def _normalize_vector_store_backend(value: str | None) -> str:
    normalized = (value or "").strip().lower()
    if normalized in SUPPORTED_VECTOR_STORE_BACKENDS:
        return normalized
    if normalized:
        logger.warning(
            "[config] invalid CODEXIFY_VECTOR_STORE=%s; defaulting to %s",
            normalized,
            DEFAULT_VECTOR_STORE_BACKEND,
        )
    return DEFAULT_VECTOR_STORE_BACKEND


def _normalize_vector_store_text(value: str | None, default: str) -> str:
    normalized = str(value or "").strip()
    return normalized or default


def _resolve_vector_store_path(value: str | None) -> str:
    raw = _normalize_vector_store_text(value, DEFAULT_VECTOR_STORE_CHROMA_PATH)
    return str(Path(raw).expanduser().resolve())


def resolve_vector_store_runtime(
    settings_obj: Settings | None = None,
) -> VectorStoreRuntimeConfig:
    runtime_settings = settings_obj or settings

    backend = _normalize_vector_store_backend(
        os.getenv("CODEXIFY_VECTOR_STORE")
        or getattr(runtime_settings, "CODEXIFY_VECTOR_STORE", None)
    )
    chroma_path = _resolve_vector_store_path(
        os.getenv("CODEXIFY_CHROMA_PATH")
        or getattr(runtime_settings, "CODEXIFY_CHROMA_PATH", None)
    )
    collection = _normalize_vector_store_text(
        os.getenv("CODEXIFY_COLLECTION")
        or getattr(runtime_settings, "CODEXIFY_COLLECTION", None),
        DEFAULT_VECTOR_STORE_COLLECTION,
    )
    return VectorStoreRuntimeConfig(
        backend=backend,
        chroma_path=chroma_path,
        collection=collection,
    )


CLOUD_LLM_PROVIDERS = frozenset(
    provider
    for provider in ROUTER_SUPPORTED_LLM_PROVIDERS
    if provider != "local"
)
_VALID_CONFIG_SOURCES = {"strict", "core", "legacy"}
_SENSITIVE_ENV_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD")
_LOGGED_COHERENCE_SOURCES: set[str] = set()


class LLMConfigError(Exception):
    """Raised when LLM provider configuration is invalid."""


class ConfigCoherenceError(RuntimeError):
    """Raised when config sources disagree on security-relevant values."""


_COHERENCE_FIELDS = (
    "GUARDIAN_API_KEY",
    "GUARDIAN_API_KEYS",
    "GUARDIAN_DATABASE_URL",
    "OPENAI_API_KEY",
    "GROQ_API_KEY",
)

_TRUTHY = ("1", "true", "yes", "on")
_PROVIDER_BY_BACKEND = {
    "ollama": "local",
    "local": "local",
    "openai": "openai",
    "groq": "groq",
}


@dataclass(frozen=True)
class _CoherenceMismatch:
    label: str
    core_value: object
    legacy_value: object
    core_env_keys: tuple[str, ...]
    legacy_env_keys: tuple[str, ...]


def _normalize_optional(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_provider(value: object) -> str | None:
    raw = _normalize_optional(value)
    if raw is None:
        return None
    lowered = raw.lower()
    return _PROVIDER_BY_BACKEND.get(lowered, lowered)


def _normalize_db_url(value: object) -> str | None:
    url = _normalize_optional(value)
    if url and url.startswith("postgresql+"):
        return "postgresql://" + url.split("://", 1)[1]
    return url


def _load_legacy_settings_for_coherence() -> object | None:
    """
    Load legacy guardian.config settings for cross-system coherence checks.

    Returns None when the legacy module is unavailable or fails to load.
    """
    try:
        from guardian.config.core import get_settings as get_legacy_settings

        return get_legacy_settings()
    except Exception:
        return None


def _normalize_config_source(value: object) -> str:
    raw = (_normalize_optional(value) or "strict").lower()
    if raw not in _VALID_CONFIG_SOURCES:
        raise ConfigCoherenceError(
            "Invalid CODEXIFY_CONFIG_SOURCE="
            f"{raw!r}. Expected one of: strict, core, legacy."
        )
    return raw


def _mask_env_value(env_key: str, value: str) -> str:
    upper = env_key.upper()
    if any(marker in upper for marker in _SENSITIVE_ENV_MARKERS):
        return "<redacted>"
    return value


def _format_source(keys: tuple[str, ...], effective_value: object) -> str:
    declared: list[str] = []
    for env_key in keys:
        raw = os.getenv(env_key)
        if raw is None:
            continue
        declared.append(f"{env_key}={_mask_env_value(env_key, raw)}")
    if declared:
        return ", ".join(declared)

    if not keys:
        return f"<unknown> (effective={effective_value!r})"

    if len(keys) == 1:
        return f"{keys[0]}=<unset> (effective={effective_value!r})"
    return f"{'|'.join(keys)}=<unset> (effective={effective_value!r})"


def _format_coherence_error(mismatches: list[_CoherenceMismatch]) -> str:
    lines = ["Configuration coherence check failed:"]
    for mismatch in mismatches:
        lines.append(
            f"- {mismatch.label}: core={mismatch.core_value!r} "
            f"legacy={mismatch.legacy_value!r}"
        )
        lines.append(
            "  Core source: "
            + _format_source(mismatch.core_env_keys, mismatch.core_value)
        )
        lines.append(
            "  Legacy source: "
            + _format_source(mismatch.legacy_env_keys, mismatch.legacy_value)
        )
        lines.append(
            "  Fix: remove one set OR set CODEXIFY_CONFIG_SOURCE=core|legacy"
        )
    return "\n".join(lines)


def _validate_legacy_llm_config(legacy: object) -> None:
    provider = _normalize_provider(getattr(legacy, "AI_BACKEND", None))
    if not provider:
        raise ConfigCoherenceError(
            "Legacy settings invalid: AI_BACKEND is empty."
        )
    if provider == "local":
        return

    if provider == "openai":
        if not _normalize_optional(getattr(legacy, "OPENAI_API_KEY", None)):
            raise ConfigCoherenceError(
                "Legacy settings invalid: OPENAI_API_KEY is required when AI_BACKEND=openai."
            )
        return

    if provider == "groq":
        if not _normalize_optional(getattr(legacy, "GROQ_API_KEY", None)):
            raise ConfigCoherenceError(
                "Legacy settings invalid: GROQ_API_KEY is required when AI_BACKEND=groq."
            )
        return

    if provider == "gemini":
        if not (
            _normalize_optional(getattr(legacy, "GENAI_API_KEY", None))
            or _normalize_optional(getattr(legacy, "GOOGLE_API_KEY", None))
        ):
            raise ConfigCoherenceError(
                "Legacy settings invalid: GENAI_API_KEY or GOOGLE_API_KEY is required when AI_BACKEND=gemini."
            )
        return

    if provider == "anthropic":
        if not _normalize_optional(getattr(legacy, "ANTHROPIC_API_KEY", None)):
            raise ConfigCoherenceError(
                "Legacy settings invalid: ANTHROPIC_API_KEY is required when AI_BACKEND=anthropic."
            )
        return

    raise ConfigCoherenceError(
        f"Legacy settings invalid: unsupported AI_BACKEND={provider!r}."
    )


def _log_coherence_source_once(source: str) -> None:
    if source in _LOGGED_COHERENCE_SOURCES:
        return
    _LOGGED_COHERENCE_SOURCES.add(source)
    logger.info(
        "[config] Coherence mode selected: CODEXIFY_CONFIG_SOURCE=%s",
        source,
    )


def _coherence_mismatches(
    core: Settings, legacy: object
) -> list[_CoherenceMismatch]:
    mismatches: list[_CoherenceMismatch] = []

    for field in _COHERENCE_FIELDS:
        core_val = getattr(core, field, None)
        legacy_val = getattr(legacy, field, None)
        if field == "GUARDIAN_DATABASE_URL":
            core_norm = _normalize_db_url(core_val)
            legacy_norm = _normalize_db_url(legacy_val)
        else:
            core_norm = _normalize_optional(core_val)
            legacy_norm = _normalize_optional(legacy_val)
        if core_norm != legacy_norm:
            mismatches.append(
                _CoherenceMismatch(
                    label=field,
                    core_value=core_norm,
                    legacy_value=legacy_norm,
                    core_env_keys=(field,),
                    legacy_env_keys=(field,),
                )
            )

    if (
        os.getenv("LLM_PROVIDER") is not None
        or os.getenv("AI_BACKEND") is not None
    ):
        core_provider = _normalize_provider(core.LLM_PROVIDER)
        legacy_provider = _normalize_provider(
            getattr(legacy, "AI_BACKEND", None)
        )
        if core_provider != legacy_provider:
            mismatches.append(
                _CoherenceMismatch(
                    label="LLM_PROVIDER/AI_BACKEND",
                    core_value=core_provider,
                    legacy_value=legacy_provider,
                    core_env_keys=("LLM_PROVIDER",),
                    legacy_env_keys=("AI_BACKEND",),
                )
            )

    if os.getenv("CLOUD_ONLY") is not None:
        legacy_cloud_only = (
            _normalize_optional(getattr(legacy, "CLOUD_ONLY", None)) or ""
        ).lower() in _TRUTHY
        if legacy_cloud_only and not bool(core.ALLOW_CLOUD_PROVIDERS):
            mismatches.append(
                _CoherenceMismatch(
                    label=("CLOUD_ONLY requires ALLOW_CLOUD_PROVIDERS=true"),
                    core_value=bool(core.ALLOW_CLOUD_PROVIDERS),
                    legacy_value=legacy_cloud_only,
                    core_env_keys=("ALLOW_CLOUD_PROVIDERS",),
                    legacy_env_keys=("CLOUD_ONLY",),
                )
            )

    return mismatches


def is_cloud_provider(provider: str | None) -> bool:
    if not provider:
        return False
    return provider.strip().lower() in CLOUD_LLM_PROVIDERS


def _normalize_embedding_provider(provider: str | None) -> str:
    normalized = (provider or "").strip().lower()
    if normalized in {"local_api", "local"}:
        return "local"
    return normalized


def _validate_supported_profile_contract(settings: Settings) -> None:
    from guardian.core.supported_profile import (
        get_active_supported_profile,
        validate_supported_profile_runtime,
    )

    manifest = get_active_supported_profile()
    if manifest is None:
        return

    mismatches = validate_supported_profile_runtime(manifest, settings=settings)
    if mismatches:
        detail = "; ".join(mismatches)
        raise LLMConfigError(
            "supported profile requires blessed local gateway contract: "
            f"{detail}"
        )


def validate_llm_config(
    settings: Settings, provider_override: str | None = None
) -> None:
    """
    Validate that the configured LLM provider has its required credentials.

    Args:
        settings: Settings instance to validate.
        provider_override: Optional provider name to validate instead of settings.LLM_PROVIDER.

    Raises:
        LLMConfigError: if the provider is unsupported or missing a required API key.
    """
    provider = (
        (provider_override or settings.LLM_PROVIDER or "").strip().lower()
    )

    if provider == "local":
        if not settings.LOCAL_BASE_URL:
            raise LLMConfigError("LOCAL_BASE_URL is not configured")
        _validate_supported_profile_contract(settings)
        return

    if provider == "openai":
        if not settings.ALLOW_CLOUD_PROVIDERS:
            raise LLMConfigError(
                "Cloud providers are disabled (ALLOW_CLOUD_PROVIDERS=false). Set LLM_PROVIDER=local or enable cloud explicitly."
            )
        if not settings.OPENAI_API_KEY:
            raise LLMConfigError("OPENAI_API_KEY is not configured")
        _validate_supported_profile_contract(settings)
        return

    if provider == "groq":
        if not settings.ALLOW_CLOUD_PROVIDERS:
            raise LLMConfigError(
                "Cloud providers are disabled (ALLOW_CLOUD_PROVIDERS=false). Set LLM_PROVIDER=local or enable cloud explicitly."
            )
        if not settings.GROQ_API_KEY:
            raise LLMConfigError("GROQ_API_KEY is not configured")
        _validate_supported_profile_contract(settings)
        return

    if provider == "deepseek":
        if not settings.ALLOW_CLOUD_PROVIDERS:
            raise LLMConfigError(
                "Cloud providers are disabled (ALLOW_CLOUD_PROVIDERS=false). Set LLM_PROVIDER=local or enable cloud explicitly."
            )
        if not settings.DEEPSEEK_API_KEY:
            raise LLMConfigError("DEEPSEEK_API_KEY is not configured")
        _validate_supported_profile_contract(settings)
        return

    if provider == "alibaba":
        if not settings.ALLOW_CLOUD_PROVIDERS:
            raise LLMConfigError(
                "Cloud providers are disabled (ALLOW_CLOUD_PROVIDERS=false). Set LLM_PROVIDER=local or enable cloud explicitly."
            )
        missing: list[str] = []
        if not (settings.ALIBABA_API_KEY or "").strip():
            missing.append("ALIBABA_API_KEY")
        if not (settings.ALIBABA_API_BASE or "").strip():
            missing.append("ALIBABA_API_BASE")
        if missing:
            missing_text = ", ".join(missing)
            raise LLMConfigError(
                "LLM_PROVIDER is 'alibaba' but required environment variable(s) are missing: "
                f"{missing_text}. Set {missing_text} in your backend environment."
            )
        _validate_supported_profile_contract(settings)
        return

    if provider == "minimax":
        if not settings.ALLOW_CLOUD_PROVIDERS:
            raise LLMConfigError(
                "Cloud providers are disabled (ALLOW_CLOUD_PROVIDERS=false). Set LLM_PROVIDER=local or enable cloud explicitly."
            )
        missing: list[str] = []
        if not (settings.MINIMAX_API_KEY or "").strip():
            missing.append("MINIMAX_API_KEY")
        if not (settings.MINIMAX_API_BASE or "").strip():
            missing.append("MINIMAX_API_BASE")
        if missing:
            missing_text = ", ".join(missing)
            raise LLMConfigError(
                "LLM_PROVIDER is 'minimax' but required environment variable(s) are missing: "
                f"{missing_text}. Set {missing_text} in your backend environment."
            )
        api_flavor = str(
            getattr(settings, "MINIMAX_API_FLAVOR", "anthropic") or ""
        )
        api_flavor = api_flavor.strip().lower() or "anthropic"
        if api_flavor not in {"openai", "anthropic"}:
            raise LLMConfigError(
                "MINIMAX_API_FLAVOR must be one of: openai, anthropic."
            )
        _validate_supported_profile_contract(settings)
        return

    raise LLMConfigError(
        "Unsupported LLM_PROVIDER: "
        f"{provider or '<empty>'} (expected one of: "
        f"{_ROUTER_SUPPORTED_LLM_PROVIDER_TEXT})"
    )


def validate_embedding_provider_config(
    settings: Settings, provider_override: str | None = None
) -> None:
    """
    Validate embedding provider policy and credentials with fail-closed semantics.

    Args:
        settings: Settings instance to validate.
        provider_override: Optional provider name to validate instead of settings.EMBEDDER_PROVIDER.

    Raises:
        LLMConfigError: if provider is unsupported or violates policy/credentials.
    """
    provider = _normalize_embedding_provider(
        provider_override or settings.EMBEDDER_PROVIDER
    )
    if not provider:
        raise LLMConfigError("EMBEDDER_PROVIDER is not configured")

    if provider == "local":
        # Local provider intentionally has no cloud policy requirements.
        return

    # Import lazily to avoid circular module import during config bootstrap.
    from guardian.core.egress import EgressDeniedError, assert_egress_allowed

    try:
        assert_egress_allowed(provider, settings=settings)
    except EgressDeniedError as exc:
        raise LLMConfigError(str(exc)) from exc

    if provider == "openai":
        if not settings.OPENAI_API_KEY:
            raise LLMConfigError("OPENAI_API_KEY is not configured")
        return

    # Other providers are validated by runtime provider registry construction.
    return


def get_settings() -> Settings:
    """Return the shared Settings instance for dependency injection."""
    return settings


def assert_config_coherence(core_settings: Settings | None = None) -> None:
    """
    Ensure security-relevant settings are coherent across config systems.

    Raises ConfigCoherenceError when guardian.core.config and guardian.config.core
    disagree on overlapping critical settings.
    """
    core = core_settings or get_settings()
    config_source = _normalize_config_source(
        getattr(core, "CODEXIFY_CONFIG_SOURCE", None)
    )
    _log_coherence_source_once(config_source)

    legacy_settings = _load_legacy_settings_for_coherence()
    if config_source == "core":
        validate_llm_config(core)
        return

    if legacy_settings is None:
        if config_source == "legacy":
            raise ConfigCoherenceError(
                "CODEXIFY_CONFIG_SOURCE=legacy was requested, but legacy settings are unavailable."
            )
        return

    if config_source == "legacy":
        _validate_legacy_llm_config(legacy_settings)
        return

    mismatches = _coherence_mismatches(core, legacy_settings)
    if mismatches:
        raise ConfigCoherenceError(_format_coherence_error(mismatches))
