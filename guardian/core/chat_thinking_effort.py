"""Per-attempt native thinking effort for ordinary Guardian Chat."""

from typing import Any

from fastapi import HTTPException

from guardian.core.config import Settings
from guardian.core.provider_registry import (
    configured_openai_gpt6_models,
    provider_availability,
    resolve_provider_capability,
    supported_profile_posture,
)
from guardian.providers.deepseek_adapter import NATIVE_EFFORT_LEVELS, thinking_enabled

# Positive reasoning levels documented for these exact Chat Completions models.
_OPENAI_MODELS = {
    "gpt-6-luna",
    "gpt-6.1-terra",
    "gpt-6-sol",
    "gpt-6.1-sol",
    "gpt-6.2-sol",
}
_FIVE_EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")


def effort_levels(
    provider: str,
    model: str | None,
    settings: Settings | None,
    capability: dict[str, Any] | None = None,
    *,
    check_inventory: bool = False,
) -> tuple[str, ...]:
    if settings is None:
        return ()
    levels: tuple[str, ...]
    if provider == "openai":
        if (
            model not in _OPENAI_MODELS
            or model not in configured_openai_gpt6_models(settings)
            or str(settings.OPENAI_BASE_URL or "https://api.openai.com")
            .strip()
            .rstrip("/")
            != "https://api.openai.com"
        ):
            return ()
        levels = _FIVE_EFFORT_LEVELS
    elif provider == "minimax":
        flavor = str(settings.MINIMAX_API_FLAVOR).strip().lower()
        path = {"openai": "/v1", "anthropic": "/anthropic"}.get(flavor)
        if (
            model != "MiniMax-M3.1-Flash"
            or path is None
            or str(settings.MINIMAX_API_BASE).strip().rstrip("/")
            not in {f"https://api.minimax.io{path}", f"https://api.minimaxi.com{path}"}
        ):
            return ()
        levels = _FIVE_EFFORT_LEVELS
    elif provider == "deepseek":
        if (
            model != "deepseek-flash"
            or str(settings.DEEPSEEK_BASE_URL or "https://api.deepseek.com")
            .strip()
            .rstrip("/")
            != "https://api.deepseek.com"
            or settings.CODEXIFY_EGRESS_ALLOWLIST != "deepseek,deepgram"
        ):
            return ()
        posture = supported_profile_posture(settings)
        if posture["name"] != "v1-whooshd-deepseek-web" or not posture["valid"]:
            return ()
        levels = NATIVE_EFFORT_LEVELS
    else:
        return ()
    if capability is None and not check_inventory:
        return levels if provider_availability(provider, settings)[0] else ()
    route = (
        capability
        if capability is not None
        else resolve_provider_capability(provider, settings)
    )
    if (
        route["authorized"]
        and route["enabled"]
        and route["model_index"]["state"] == "available"
        and any(
            row["id"] == model and row.get("supports_chat") for row in route["models"]
        )
    ):
        return levels
    return ()


def validate_effort(
    effort: str | None,
    provider: str,
    model: str | None,
    mode: str | None,
    settings: Settings | None,
    *,
    check_inventory: bool = False,
) -> None:
    if effort is None:
        return
    levels = effort_levels(provider, model, settings, check_inventory=check_inventory)
    if not thinking_enabled(mode) or not levels or effort not in (*levels, "default"):
        raise HTTPException(
            status_code=409,
            detail="Thinking effort is unavailable on this route or mode. Select provider default and retry.",
        )
