"""
System prompt builder.

Fetches imprint/persona/system-doc data, composes deterministic prompt segments
through the modular builder, and returns prompt metadata for UI/token warnings.

Current contract:
- Guardian is the stable actor.
- Imprint and persona are additive layers.
- Request-scoped persona selection is resolved before prompt assembly, but it
  never replaces the core base prompt or safety rules.
"""

from __future__ import annotations

from typing import Any

from guardian.cognition.generative_ui_prompt import build_generative_ui_guidance_block
from guardian.cognition.identity_resolution import resolve_imprint, resolve_persona
from guardian.cognition.modular_prompt_builder import PromptBudgets, build_system_prompt
from guardian.cognition.prompts import (
    _base_codexify_system_prompt,
    _depth_block,
    _imprint_zero_style_block,
    _rag_hint_block,
    _system_docs_block,
    _system_profile_block,
    _user_persona_block,
)
from guardian.cognition.system_docs.store import (
    estimate_token_cost_for_docs,
    get_docs_for,
)
from guardian.cognition.system_profiles.resolver import ResolvedSystemProfile


def _render_profile_guidance(
    profile: ResolvedSystemProfile | dict[str, Any] | None,
) -> str:
    if not profile:
        return ""
    if isinstance(profile, ResolvedSystemProfile):
        payload = profile.model_dump(mode="json", exclude_none=True)
    elif isinstance(profile, dict):
        payload = dict(profile)
    else:
        return ""

    blocks_raw = payload.get("system_prompt_blocks")
    if not isinstance(blocks_raw, dict):
        blocks_raw = {}

    lines: list[str] = []
    profile_id = str(payload.get("profile_id") or "").strip()
    if profile_id:
        lines.append(f"profile_id: {profile_id}")

    profile_name = str(payload.get("name") or "").strip()
    if profile_name:
        lines.append(f"name: {profile_name}")

    provider = str(
        payload.get("provider_override") or payload.get("model_provider") or ""
    ).strip()
    if provider:
        lines.append(f"model_provider: {provider}")

    model_id = str(
        payload.get("model_override") or payload.get("model_id") or ""
    ).strip()
    if model_id:
        lines.append(f"model_id: {model_id}")

    temperature = payload.get("temperature_override")
    if temperature is None:
        temperature = payload.get("temperature")
    if isinstance(temperature, (int, float)):
        lines.append(f"temperature: {temperature}")

    system_prompt = str(payload.get("system_prompt") or "").strip()
    if system_prompt:
        lines.append(f"system_prompt:\n  {system_prompt}")

    for key in ("style", "behavior", "constraints"):
        value = blocks_raw.get(key)
        if isinstance(value, str) and value.strip():
            lines.append(f"{key}: {value.strip()}")

    # Preserve any additional named blocks while keeping the core order stable.
    for key in sorted(blocks_raw.keys()):
        if key in {"style", "behavior", "constraints"}:
            continue
        value = blocks_raw.get(key)
        if isinstance(value, str) and value.strip():
            lines.append(f"{key}: {value.strip()}")

    return "\n".join(lines).strip()


def _segment_map(meta: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = meta.get("segments")
    if not isinstance(raw, list):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if isinstance(name, str):
            out[name] = item
    return out


def _build_docs_block(docs: list[Any]) -> str:
    if not docs:
        return ""
    sections: list[str] = []
    for doc in docs:
        sections.append(f"=== System Document: {doc.title} ===\n{doc.content}\n")
    return "\n".join(sections).strip()


def _build_project_instructions_block(instructions: str | None) -> str:
    if not isinstance(instructions, str) or not instructions.strip():
        return ""
    return (
        "Project-specific user guidance. It does not redefine Guardian identity, "
        "system policy, or authorize tools:\n"
        + instructions.strip()
    )


# Inserted: Current-turn priority block
def _current_turn_priority_block() -> str:
    return (
        "Current-turn instruction:\n"
        "Respond only to the user's most recent message.\n"
        "Use earlier conversation only as background context for continuity, "
        "reference resolution, and relevance.\n"
        "Do not answer prior messages as separate pending requests, "
        "do not continue older threads unless explicitly asked, "
        "and do not respond sequentially to the conversation history.\n"
        "If prior context is not needed to answer the latest message, ignore it.\n"
        "Avoid repeating earlier framing, summaries, metaphors, or recommendations "
        "unless the current message asks for them or repetition is necessary for clarity."
    )


def _compose_guardian_system_prompt(
    *,
    include_legacy_persona: bool,
    user_id: str,
    project_id: int | None,
    depth: str,
    bundle: dict | None = None,
    token_cap: int | None = None,
    profile: ResolvedSystemProfile | dict[str, Any] | None = None,
    identity_context: dict[str, Any] | None = None,
    project_instructions: str | None = None,
) -> tuple[str, dict]:
    """
    Orchestrate prompt assembly for Guardian.

    The platform-owned base defines Guardian's stable role and policy
    obligations, not its name, personality, or relationship to the user.
    User preferences, persona and authorized context guide presentation;
    they do not replace the platform actor or override safety and policy.

    Returns:
        system_prompt (str): the single system message to prepend
        meta (dict): size estimates and segment breakdown
    """
    bundle_payload = bundle if isinstance(bundle, dict) else {}
    resolved_imprint = resolve_imprint(user_id, project_id)
    # Requested persona is request-scoped state copied in by the completion
    # path. It may select a persisted persona record or supply inline text.
    resolved_persona = (
        resolve_persona(
            user_id,
            project_id,
            requested_persona_id_or_name=bundle_payload.get("requested_persona"),
        )
        if include_legacy_persona
        else None
    )
    docs = get_docs_for(user_id, project_id)

    persona_body = (resolved_persona.body or None) if resolved_persona else None
    imprint_data = {
        "guardian_name": resolved_imprint.guardian_name,
        "preferred_name": resolved_imprint.preferred_name,
        "style": resolved_imprint.style,
        "grammar_prefs": resolved_imprint.grammar_prefs,
        "metrics": resolved_imprint.metrics,
        "heat_score": resolved_imprint.heat_score,
    }
    if not any(
        [
            imprint_data.get("guardian_name"),
            imprint_data.get("preferred_name"),
            imprint_data.get("style"),
            imprint_data.get("grammar_prefs"),
            imprint_data.get("metrics"),
            imprint_data.get("heat_score"),
        ]
    ):
        imprint_data = None

    runtime_identity_context = (
        identity_context if isinstance(identity_context, dict) else {}
    )

    docs_block = _build_docs_block(docs)
    profile_text = _render_profile_guidance(profile)

    scratchpad_parts = [
        _depth_block(depth).strip(),
        _current_turn_priority_block().strip(),
        _system_profile_block(profile_text).strip(),
        _rag_hint_block(bundle_payload).strip(),
    ]
    # Feature-gated (GUARDIAN_GENERATIVE_UI, default off). Provider-neutral:
    # rides the ordinary prompt rather than the provider-gated tool rail.
    generative_ui_block = build_generative_ui_guidance_block()
    if generative_ui_block:
        scratchpad_parts.append(generative_ui_block)
    user_system_override = bundle_payload.get("user_system_override")
    if isinstance(user_system_override, str) and user_system_override.strip():
        scratchpad_parts.append(
            "User system override:\n" + user_system_override.strip()
        )
    scratchpad_block = "\n\n".join(part for part in scratchpad_parts if part)

    cap_tokens = token_cap or 2000
    system_prompt, builder_meta = build_system_prompt(
        base_system_prompt=_base_codexify_system_prompt(),
        imprint_block=_imprint_zero_style_block(imprint_data, runtime_identity_context),
        persona_block=_user_persona_block(persona_body),
        project_instructions_block=_build_project_instructions_block(
            project_instructions
        ),
        system_docs_block=_system_docs_block(docs_block),
        scratchpad_block=scratchpad_block,
        budgets=PromptBudgets(total_max_tokens=cap_tokens),
    )

    segment_lookup = _segment_map(builder_meta)
    docs_segment = segment_lookup.get("system_docs", {})
    scratch_segment = segment_lookup.get("scratchpad", {})

    meta = {
        "total_chars": len(system_prompt or ""),
        "estimated_tokens": builder_meta["estimated_tokens_total"],
        "estimated_tokens_total": builder_meta["estimated_tokens_total"],
        "docs_count": len(docs),
        "segments": builder_meta["segments"],
        "segments_char_map": {
            name: int(segment.get("chars") or 0)
            for name, segment in segment_lookup.items()
        },
        "truncation_notes": builder_meta.get("truncation_notes", []),
        "cap_tokens": cap_tokens,
        "docs_truncated": bool(docs_segment.get("truncated")),
        "profile_truncated": bool(scratch_segment.get("truncated") and profile_text),
        "overflow": False,
        "active_profile_id": (
            profile.active_profile_id
            if isinstance(profile, ResolvedSystemProfile)
            else (
                (profile or {}).get("active_profile_id")
                if isinstance(profile, dict)
                else None
            )
        ),
        "resolved_persona_source": (
            resolved_persona.source if resolved_persona else None
        ),
        "resolved_imprint_source": resolved_imprint.source,
        "resolved_persona_source": (
            resolved_persona.source if resolved_persona else None
        ),
        "resolved_persona_id": (
            resolved_persona.persona_id if resolved_persona else None
        ),
        "persona_has_body": bool(persona_body),
        "project_instructions_present": bool(
            isinstance(project_instructions, str) and project_instructions.strip()
        ),
        "project_instructions_chars": (
            len(project_instructions)
            if isinstance(project_instructions, str)
            else 0
        ),
    }
    meta["docs_estimated_tokens"] = estimate_token_cost_for_docs(docs)
    return system_prompt, meta


def build_guardian_system_prompt(
    *,
    user_id: str,
    project_id: int | None,
    depth: str,
    bundle: dict | None = None,
    token_cap: int | None = None,
    profile: ResolvedSystemProfile | dict[str, Any] | None = None,
    identity_context: dict[str, Any] | None = None,
    project_instructions: str | None = None,
) -> tuple[str, dict]:
    """Build the existing legacy-inclusive runtime prompt and metadata."""
    return _compose_guardian_system_prompt(
        include_legacy_persona=True,
        user_id=user_id,
        project_id=project_id,
        depth=depth,
        bundle=bundle,
        token_cap=token_cap,
        profile=profile,
        identity_context=identity_context,
        project_instructions=project_instructions,
    )


def build_guardian_system_prompt_inspection_metadata(
    *,
    user_id: str,
    project_id: int | None,
    depth: str,
    token_cap: int | None = None,
    profile: ResolvedSystemProfile | None = None,
    identity_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Measure a canonical inspection projection, not an executed runtime prompt.

    Profile authority must already be resolved by the caller. Legacy Persona
    resolution is excluded; raw composition text never leaves this API.
    """
    _, meta = _compose_guardian_system_prompt(
        include_legacy_persona=False,
        user_id=user_id,
        project_id=project_id,
        depth=depth,
        token_cap=token_cap,
        profile=profile,
        identity_context=identity_context,
    )
    return {
        "projection_kind": "canonical_inspection",
        "legacy_persona_included": False,
        **{
            key: meta[key]
            for key in (
                "total_chars",
                "estimated_tokens",
                "estimated_tokens_total",
                "docs_count",
                "cap_tokens",
                "docs_truncated",
                "profile_truncated",
                "docs_estimated_tokens",
            )
        },
        "segments": [
            {
                key: segment[key]
                for key in (
                    "name",
                    "chars",
                    "estimated_tokens",
                    "truncated",
                    "cacheable",
                )
            }
            for segment in meta["segments"]
        ],
    }


__all__ = [
    "build_guardian_system_prompt",
    "build_guardian_system_prompt_inspection_metadata",
]
