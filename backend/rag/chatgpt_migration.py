"""ChatGPT export migration into Postgres with deferred enrichment."""

import json
import logging
import multiprocessing as mp
import os
from contextlib import nullcontext
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from guardian.core import dependencies
from guardian.core.import_materialization_binding import (
    ImportMaterializationError,
    _ImportMaterialization,
)
from guardian.personal_facts.guardrail_policy import (
    CandidateInput,
    classify_personal_fact_candidate,
)
from guardian.queue.redis_queue import enqueue_chat_import_embed

from .personal_fact_extraction import (
    extract_personal_fact_candidates,
    extract_personal_fact_candidates_third_person,
    persist_personal_fact_candidates,
)

logger = logging.getLogger(__name__)

_CHATGPT_IMPORT_PROFILE = "chatgpt_v1_canonical"
_CLAUDE_IMPORT_PROFILE = "claude_v1_canonical"
_FILTERED_CONTENT_TYPES = {
    "model_editable_context",
    "thoughts",
    "reasoning_recap",
}
_TRUTHY = {"1", "true", "yes", "on"}
_IMPORT_EMBEDDINGS_ENABLED = (
    os.getenv("CODEXIFY_CHATGPT_IMPORT_EMBEDDINGS", "1").strip().lower() in _TRUTHY
)
_IMPORT_EMBED_ISOLATED = (
    os.getenv("CODEXIFY_CHATGPT_IMPORT_EMBED_ISOLATED", "1").strip().lower() in _TRUTHY
)
_MAX_EMBED_TEXT_CHARS = int(
    os.getenv("CODEXIFY_CHATGPT_IMPORT_MAX_EMBED_TEXT_CHARS", "24000")
)
_EMBED_SUBPROCESS_TIMEOUT_S = float(
    os.getenv("CODEXIFY_CHATGPT_IMPORT_EMBED_TIMEOUT_SECONDS", "180")
)


def _parse_positive_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        logger.warning(
            "Invalid %s=%r; using default=%d",
            name,
            raw,
            default,
        )
        return default
    if value <= 0:
        logger.warning(
            "Invalid %s=%r; using default=%d",
            name,
            raw,
            default,
        )
        return default
    return value


_IMPORT_EMBED_BATCH_SIZE = _parse_positive_int_env(
    "CODEXIFY_CHATGPT_IMPORT_EMBED_BATCH_SIZE", 16
)


def _iter_embedding_batches(
    items: List[Dict[str, Any]],
    message_ids: List[int],
    batch_size: int,
):
    for start in range(0, len(items), batch_size):
        yield (
            items[start : start + batch_size],
            message_ids[start : start + batch_size],
        )


def _detect_non_json_hint(content: bytes) -> Optional[str]:
    raw = content.lstrip()
    if not raw:
        return "Uploaded file is empty."
    if raw.startswith(b"PK\x03\x04"):
        return (
            "Uploaded file appears to be a ZIP archive. "
            "Extract and upload the JSON export file content."
        )
    if raw.startswith(b"<"):
        return (
            "Uploaded file appears to be HTML. "
            "This importer only supports ChatGPT JSON exports."
        )
    return None


def _stable_text_hash(value: str) -> str:
    import hashlib

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _coerce_datetime_string(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc)
    if isinstance(value, (int, float)):
        return _parse_export_timestamp(value)
    if not isinstance(value, str):
        return None

    candidate = value.strip()
    if not candidate:
        return None

    normalized = candidate.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _coerce_string(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if value is None:
        return ""
    return str(value).strip()


def _extract_claude_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        rendered: List[str] = []
        for part in content:
            if isinstance(part, str):
                if part.strip():
                    rendered.append(part.strip())
                continue
            if not isinstance(part, dict):
                continue

            part_type = _coerce_string(
                part.get("type") or part.get("content_type")
            ).lower()
            if part_type in {"text", "markdown"}:
                text = part.get("text")
                if isinstance(text, str) and text.strip():
                    rendered.append(text.strip())
                continue
            if part_type in {
                "tool_result",
                "tool_use",
                "tool",
                "server_tool_use",
                "web_search_tool_result",
            }:
                tool_name = _coerce_string(
                    part.get("name") or part.get("tool_name") or "tool"
                )
                text = part.get("text") or part.get("content") or part.get("result")
                if isinstance(text, str) and text.strip():
                    rendered.append(f"[{tool_name}]\n{text.strip()}")
                else:
                    rendered.append(f"[{tool_name}]")
                continue
            if part_type in {"image", "attachment", "file"}:
                label = _coerce_string(
                    part.get("file_name")
                    or part.get("name")
                    or part.get("id")
                    or "attachment"
                )
                rendered.append(f"[Attachment: {label}]")
                continue

            text = part.get("text")
            if isinstance(text, str) and text.strip():
                rendered.append(text.strip())

        return "\n".join(segment for segment in rendered if segment).strip()

    if isinstance(content, dict):
        text = content.get("text")
        if isinstance(text, str) and text.strip():
            return text.strip()
        parts = content.get("parts")
        if isinstance(parts, list):
            return _extract_claude_text_content(parts)

    return ""


def _canonicalize_claude_role(raw_role: Any) -> Tuple[str, Optional[str]]:
    role = _coerce_string(raw_role).lower()
    if role in {"user", "human"}:
        return "user", None
    if role in {"assistant", "model"}:
        return "assistant", None
    if role in {"system", "developer"}:
        return "system", None
    if role in {"tool", "tool_result", "server_tool_result"}:
        return "tool", None
    if role:
        return "tool", role
    return "system", None


def _build_synthetic_claude_message_id(
    *,
    source_thread_id: str,
    turn_index: int,
    role: str,
    content: str,
) -> str:
    basis = ":".join((source_thread_id, str(turn_index), role, content[:512]))
    return f"claude-synth-{_stable_text_hash(basis)[:24]}"


def _extract_claude_message_created_at(
    message: Dict[str, Any],
    conversation_created_at: Optional[datetime],
    imported_at: datetime,
) -> Tuple[datetime, bool]:
    candidates = [
        message.get("created_at"),
        message.get("updated_at"),
        message.get("timestamp"),
        message.get("createdAt"),
        message.get("updatedAt"),
    ]
    for value in candidates:
        parsed = _coerce_datetime_string(value)
        if parsed:
            return parsed, False

    if conversation_created_at:
        return conversation_created_at, True
    return imported_at, True


def _collect_claude_messages_from_container(value: Any) -> List[Dict[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        for key in ("messages", "chat_messages", "conversation", "entries"):
            nested = value.get(key)
            if isinstance(nested, list):
                return [item for item in nested if isinstance(item, dict)]
    return []


def _validate_claude_export_payload(data: Any) -> List[Dict[str, Any]]:
    conversations: List[Dict[str, Any]] = []

    if isinstance(data, list):
        conversations = [item for item in data if isinstance(item, dict)]
    elif isinstance(data, dict):
        for key in ("conversations", "threads", "chats", "data"):
            nested = data.get(key)
            if isinstance(nested, list):
                conversations = [item for item in nested if isinstance(item, dict)]
                if conversations:
                    break
        if not conversations and _collect_claude_messages_from_container(data):
            conversations = [data]

    if not conversations:
        raise ValueError(
            "Invalid Claude export format: expected a conversation object or an array of conversation objects."
        )

    return conversations


def _normalize_claude_messages(
    *,
    conversation: Dict[str, Any],
    source_thread_id: str,
    conversation_created_at: Optional[datetime],
    imported_at: datetime,
) -> Tuple[List[Dict[str, Any]], int, Dict[str, int]]:
    raw_messages = _collect_claude_messages_from_container(conversation)
    normalized: List[Dict[str, Any]] = []
    filtered_count = 0
    filtered_reasons: Dict[str, int] = {}

    for turn_index, raw_message in enumerate(raw_messages):
        raw_role = (
            raw_message.get("role")
            or raw_message.get("sender")
            or raw_message.get("author")
            or raw_message.get("type")
        )
        canonical_role, source_role_raw = _canonicalize_claude_role(raw_role)

        if canonical_role == "system":
            filtered_count += 1
            filtered_reasons["internal_system"] = (
                filtered_reasons.get("internal_system", 0) + 1
            )
            continue

        content = (
            raw_message.get("content")
            if "content" in raw_message
            else raw_message.get("text")
        )
        canonical_text = _extract_claude_text_content(content)
        if not canonical_text:
            filtered_count += 1
            filtered_reasons["empty_content"] = (
                filtered_reasons.get("empty_content", 0) + 1
            )
            continue

        (
            created_at,
            source_created_at_inferred,
        ) = _extract_claude_message_created_at(
            raw_message,
            conversation_created_at=conversation_created_at,
            imported_at=imported_at,
        )

        source_message_id = _coerce_string(
            raw_message.get("uuid")
            or raw_message.get("id")
            or raw_message.get("message_id")
        )
        if not source_message_id:
            source_message_id = _build_synthetic_claude_message_id(
                source_thread_id=source_thread_id,
                turn_index=turn_index,
                role=canonical_role,
                content=canonical_text,
            )

        normalized.append(
            {
                "role": canonical_role,
                "content": canonical_text,
                "content_type": "text",
                "source_created_at": created_at,
                "source_created_at_inferred": source_created_at_inferred,
                "imported_at": imported_at,
                "source_thread_id": source_thread_id,
                "source_message_id": source_message_id,
                "turn_index": turn_index,
                "source_role_raw": source_role_raw,
                "raw_role": _coerce_string(raw_role).lower(),
                "raw_message": dict(raw_message),
                "origin": "claude_import",
                "era": "pre_codexify",
            }
        )

    return normalized, filtered_count, filtered_reasons


def _classify_import_candidates(
    candidates: list[Dict[str, Any]],
    *,
    source_role: str | None,
    source_type: str | None,
    source_label: str | None,
) -> tuple[list[Dict[str, Any]], int, int]:
    """Classify and filter import candidates through the guardrail.

    Returns (kept_candidates, skipped_discard, skipped_quarantine).
    Discard candidates are removed.  Quarantine and reviewable candidates
    are kept with guardrail metadata attached as private keys
    (_guardrail_disposition, _guardrail_reasons, etc.).
    """
    kept: list[Dict[str, Any]] = []
    skipped_discard = 0

    for cand in candidates:
        result = classify_personal_fact_candidate(
            CandidateInput(
                key=cand.get("key"),
                value=cand.get("value"),
                confidence=cand.get("confidence"),
                source_role=source_role,
                source_type=source_type,
                source_label=source_label,
                source_excerpt=cand.get("excerpt"),
                source_timestamp=None,
            )
        )

        if result.disposition == "discard":
            skipped_discard += 1
            continue

        # Attach guardrail outcome to candidate dict for downstream use.
        cand["_guardrail_disposition"] = result.disposition
        cand["_guardrail_reasons"] = list(result.reasons)
        cand["_guardrail_promotion_blocked"] = result.promotion_blocked
        cand["_guardrail_review_required"] = result.review_required

        kept.append(cand)

    return kept, skipped_discard, 0


def _ingest_canonical_messages(**kwargs) -> Tuple[int, int]:
    """Commit one canonical conversation before scheduling derived work."""
    chatlog_db = kwargs["chatlog_db"]
    pending_embed_items = kwargs["pending_embed_items"]
    pending_embed_message_ids = kwargs["pending_embed_message_ids"]
    staged_items: List[Dict[str, Any]] = []
    staged_message_ids: List[int] = []
    pending_facts: List[Tuple[Dict[str, Any], List[Dict[str, Any]], bool]] = []
    transaction = getattr(chatlog_db, "conversation_transaction", None)
    scope = transaction() if callable(transaction) else nullcontext()
    try:
        with scope:
            result = _write_canonical_messages(
                **{
                    **kwargs,
                    "pending_embed_items": staged_items,
                    "pending_embed_message_ids": staged_message_ids,
                    "pending_facts": pending_facts,
                }
            )
    except Exception as exc:
        # This historical global uniqueness constraint cannot admit equal
        # external message identities across accounts. Refuse without leaking
        # source identifiers or assigning the conversation to the other owner.
        if (
            kwargs.get("openai_import_source_id") is not None
            and getattr(getattr(exc, "diag", None), "constraint_name", None)
            == "uq_chat_messages_source_thread_message"
        ):
            from guardian.core.openai_import_routing import (
                OpenAIImportPlacementConflict,
            )

            raise OpenAIImportPlacementConflict(
                "OpenAI source conversation/message identity conflicts with an existing import"
            ) from None
        raise
    pending_embed_items.extend(staged_items)
    pending_embed_message_ids.extend(staged_message_ids)
    for message, candidates, require_message_db_id in pending_facts:
        try:
            persist_personal_fact_candidates(
                chatlog_db,
                user_id=kwargs["user_id"],
                message=message,
                candidates=candidates,
                require_message_db_id=require_message_db_id,
            )
        except Exception as exc:
            logger.warning(
                "Failed to persist imported personal fact candidates: %s", exc
            )
    return result


def _write_canonical_messages(
    *,
    chatlog_db,
    user_id: str,
    title: str,
    thread_summary: str,
    import_source: str,
    import_profile: str,
    source_thread_id: str,
    messages: List[Dict[str, Any]],
    imports_project_id: int | None,
    import_grouping_metadata: Dict[str, Any],
    pending_embed_items: List[Dict[str, Any]],
    pending_embed_message_ids: List[int],
    filtered_count: int,
    filtered_reasons: Dict[str, int],
    conversation_level_candidates: List[Dict[str, Any]] | None = None,
    embedding_mode: str = "enqueue",
    disable_personal_facts: bool = False,
    origin_system: str | None = None,
    openai_import_source_id: str | None = None,
    openai_import_job_id: str | None = None,
    anthropic_logical_source: str | None = None,
    anthropic_source_project_id: str | None = None,
    anthropic_project_membership_verified: bool = False,
    materialization: _ImportMaterialization | None = None,
    message_tags: list[bytes] | None = None,
    openai_group_id: str | None = None,
    placement_stats: dict[str, int] | None = None,
    pending_facts: (
        List[Tuple[Dict[str, Any], List[Dict[str, Any]], bool]] | None
    ) = None,
) -> Tuple[int, int]:
    # Resolve the canonical conversation-origin token. The import_source
    # token is the legacy product label (e.g. ``"chatgpt"``, ``"claude"``);
    # ``origin_system`` is the bounded registry value used as the
    # authoritative filter surface on ``chat_threads``. Unknown external
    # systems fail closed here rather than being silently mapped to
    # ``codexify`` — that would erase provenance.
    from guardian.conversation_origin import normalize_legacy_import_source

    if origin_system is not None:
        canonical_origin = origin_system
    else:
        legacy = normalize_legacy_import_source(import_source)
        if legacy is None:
            raise ValueError(
                f"_ingest_canonical_messages: unknown import_source={import_source!r}. "
                "Only legacy 'chatgpt'/'openai'/'claude'/'anthropic' tokens are "
                "recognized, or pass origin_system explicitly. New external "
                "systems must extend the canonical registry."
            )
        canonical_origin = legacy

    from contextvars import ContextVar

    from guardian.core.anthropic_import_routing import (
        ANTHROPIC_LOGICAL_SOURCE,
        resolve_anthropic_project_binding,
    )
    from guardian.core.imported_message_provenance import (
        IMPORTED_CUSTODY_FIELD,
        IMPORTED_ORIGIN_KEY,
        OPENAI_SAVED_SOURCE_CUSTODY,
        build_openai_origin_assertion,
        coherent_openai_message,
        parse_imported_origin_assertion,
    )
    from guardian.core.openai_import_routing import (
        OpenAIImportPlacementConflict,
        lock_import_owner,
        lock_openai_import_owner,
        resolve_openai_fresh_project,
    )
    if openai_import_job_id is not None and (
        canonical_origin != "openai" or openai_import_source_id is None
    ):
        raise OpenAIImportPlacementConflict(
            "Saved import requires a selected OpenAI source"
        )
    if materialization is not None:
        materialization.require_scope(
            openai_import_job_id, user_id, openai_import_source_id
        )
        if message_tags is None or len(message_tags) != len(messages):
            raise ImportMaterializationError(
                "OpenAI conversation lacks normalized message evidence"
            )

    if canonical_origin == "openai" and (
        openai_import_source_id is not None
        or isinstance(getattr(chatlog_db, "_conversation_connection", None), ContextVar)
    ):
        lock_openai_import_owner(chatlog_db, user_id, openai_import_source_id)
    elif canonical_origin == "anthropic" and callable(
        getattr(chatlog_db, "conversation_transaction", None)
    ):
        lock_import_owner(chatlog_db, user_id)

    if canonical_origin == "anthropic" and anthropic_source_project_id:
        binding_status = "unverified"
        if anthropic_project_membership_verified:
            binding_status = "unresolved"
        if anthropic_project_membership_verified and callable(
            getattr(chatlog_db, "_connect", None)
        ):
            binding = resolve_anthropic_project_binding(
                chatlog_db,
                user_id=user_id,
                logical_source=anthropic_logical_source or ANTHROPIC_LOGICAL_SOURCE,
                source_project_id=anthropic_source_project_id,
            )
            binding_status = binding.status
            if binding.project_id is not None:
                imports_project_id = binding.project_id
        import_grouping_metadata = {
            **import_grouping_metadata,
            "anthropic_source_project_id": anthropic_source_project_id,
            "anthropic_logical_source": (
                anthropic_logical_source or ANTHROPIC_LOGICAL_SOURCE
            ),
            "anthropic_project_binding_status": binding_status,
        }

    source_scope = (
        {"openai_import_source_id": openai_import_source_id}
        if openai_import_source_id is not None
        else {}
    )
    thread_id = _find_existing_thread_for_source(
        chatlog_db,
        user_id=user_id,
        source_thread_id=source_thread_id,
        origin_system=canonical_origin,
        **source_scope,
    )
    threads_count = 0
    messages_count = 0
    import_binding = None

    thread_updates: Dict[str, Any] = {
        "import_source": import_source,
        "import_profile": import_profile,
        "source_thread_id": source_thread_id,
        "graph_status": "pending",
        "import_summary": {
            "messages_kept": len(messages),
            "messages_filtered": filtered_count,
            "filtered_reasons": filtered_reasons,
        },
        **import_grouping_metadata,
    }

    if thread_id is None:
        if openai_import_source_id is not None:
            imports_project_id, created = resolve_openai_fresh_project(
                chatlog_db,
                user_id=user_id,
                source_id=openai_import_source_id,
                group_id=openai_group_id,
            )
            if placement_stats is not None and openai_group_id is not None:
                placement_stats[
                    "projects_created" if created else "projects_reused"
                ] += 1
        try:
            thread_record = chatlog_db.create_chat_thread(
                user_id=user_id,
                title=title,
                summary=thread_summary,
                project_id=imports_project_id,
                metadata=thread_updates,
                origin_system=canonical_origin,
                **source_scope,
            )
        except TypeError:
            if openai_import_source_id is not None:
                raise OpenAIImportPlacementConflict(
                    "Conversation store cannot persist the selected OpenAI import source"
                )
            thread_record = chatlog_db.create_chat_thread(
                user_id=user_id,
                title=title,
                summary=thread_summary,
                project_id=imports_project_id,
            )
            try:
                thread_id_for_update = int(thread_record.get("id") or 0)
            except Exception:
                thread_id_for_update = 0
            if thread_id_for_update > 0:
                _update_thread_metadata_best_effort(
                    chatlog_db,
                    thread_id=thread_id_for_update,
                    updates=thread_updates,
                    strict=callable(
                        getattr(chatlog_db, "conversation_transaction", None)
                    ),
                )

        thread_id = int(thread_record["id"])
        threads_count += 1
        if openai_import_job_id is not None:
            import_binding = chatlog_db.require_saved_openai_import(
                thread_id=thread_id,
                user_id=user_id,
                source_id=openai_import_source_id,
                job_id=openai_import_job_id,
                conversation_id=source_thread_id,
                materialization=materialization,
            )
    else:
        if openai_import_job_id is not None:
            import_binding = chatlog_db.require_saved_openai_import(
                thread_id=thread_id,
                user_id=user_id,
                source_id=openai_import_source_id,
                job_id=openai_import_job_id,
                conversation_id=source_thread_id,
                materialization=materialization,
            )
        _update_thread_metadata_best_effort(
            chatlog_db,
            thread_id=thread_id,
            updates=thread_updates,
            strict=callable(getattr(chatlog_db, "conversation_transaction", None)),
        )

    for index, msg in enumerate(messages):
        message_tag = message_tags[index] if message_tags is not None else None
        if materialization is not None:
            materialization._check_message(
                message_tag, source_thread_id, import_profile, msg
            )
        source_message_id = msg["source_message_id"]
        existing = _find_existing_message_for_source(
            chatlog_db,
            thread_id=thread_id,
            source_message_id=source_message_id,
        )
        temporal_meta = {
            "user_id": user_id,
            "source_thread_id": msg["source_thread_id"],
            "source_message_id": source_message_id,
            "turn_index": msg["turn_index"],
            "source_created_at": msg["source_created_at"].isoformat(),
            "imported_at": msg["imported_at"].isoformat(),
            "content_type": msg.get("content_type"),
            "raw_role": msg.get("raw_role"),
            "raw_message": msg.get("raw_message"),
            "origin": msg.get("origin"),
            "era": msg.get("era"),
            "canonical_filter_profile": import_profile,
            "embedding_status": "pending",
            "embedding_error": None,
            "embedding_queued_at": msg["imported_at"].isoformat(),
            **import_grouping_metadata,
        }

        if existing:
            mid = int(existing["id"])
            existing_meta = existing.get("extra_meta") or {}
            if (
                openai_import_source_id is not None
                and existing.get("user_id") != user_id
            ):
                raise OpenAIImportPlacementConflict("OpenAI message owner conflicts")
            if existing.get(IMPORTED_CUSTODY_FIELD) is not None:
                if materialization is None:
                    raise ImportMaterializationError(
                        "Witnessed OpenAI replay requires a verified materialization"
                    )
                stored = parse_imported_origin_assertion(
                    existing_meta.get(IMPORTED_ORIGIN_KEY)
                )
                proposed = build_openai_origin_assertion(
                    msg,
                    source_id=openai_import_source_id,
                    conversation_id=source_thread_id,
                    acquired_at=msg["imported_at"],
                )
                if (
                    existing[IMPORTED_CUSTODY_FIELD] != OPENAI_SAVED_SOURCE_CUSTODY
                    or stored is None
                    or proposed is None
                    or not coherent_openai_message(
                        existing_meta, stored, existing["role"]
                    )
                    or stored.source_id != proposed.source_id
                    or stored.conversation_id != proposed.conversation_id
                    or stored.external_id != proposed.external_id
                    or stored.role != proposed.role
                    or stored.content_sha256 != proposed.content_sha256
                    or (
                        stored.source_time_basis
                        == proposed.source_time_basis
                        != "acquisition"
                        and stored.source_at != proposed.source_at
                    )
                    or stored.source_time_basis != proposed.source_time_basis
                    or existing["content"] != msg["content"]
                ):
                    raise OpenAIImportPlacementConflict(
                        "Witnessed OpenAI message replay conflicts"
                    )
                continue
            merged_meta = _merge_temporal_meta(existing_meta, temporal_meta)
        elif materialization is not None:
            mid = chatlog_db.create_imported_openai_message(
                binding=import_binding,
                record=msg,
                metadata=temporal_meta,
                record_tag=message_tag,
            )
            messages_count += 1
            merged_meta = None
        else:
            mid = _create_message_with_fallback(
                chatlog_db,
                thread_id=thread_id,
                role=msg["role"],
                content=msg["content"],
                created_at=msg["source_created_at"],
            )
            messages_count += 1
            merged_meta = temporal_meta

        if merged_meta is not None:
            _persist_temporal_metadata(
                chatlog_db,
                message_id=mid,
                merged_meta=merged_meta,
                source_created_at=msg["source_created_at"],
            )

        existing_embedding_status = ""
        existing_embedding_queued_at = None
        if existing:
            existing_meta = existing.get("extra_meta") or {}
            existing_embedding_status = (
                str(existing_meta.get("embedding_status") or "").strip().lower()
            )
            existing_embedding_queued_at = existing_meta.get("embedding_queued_at")
        should_queue_embedding = embedding_mode not in ("defer", "off") and (
            not existing
            or (
                existing_embedding_status in {"", "failed"}
                and not existing_embedding_queued_at
            )
        )

        if not disable_personal_facts:
            personal_fact_candidates = extract_personal_fact_candidates(msg)
            if personal_fact_candidates:
                classified, skipped_discard, _ = _classify_import_candidates(
                    personal_fact_candidates,
                    source_role=msg.get("role"),
                    source_type=f"{import_source}_import",
                    source_label=import_source,
                )
                if skipped_discard:
                    logger.debug(
                        "Guardrail discarded %d import candidates for message %s",
                        skipped_discard,
                        mid,
                    )
                if classified:
                    assert pending_facts is not None
                    pending_facts.append(
                        ({**msg, "chatlog_message_id": mid}, classified, True)
                    )

        if should_queue_embedding:
            try:
                embed_text = _sanitize_embed_text(msg["content"])
                if not embed_text:
                    continue
                meta = {
                    "user_id": user_id,
                    "thread_id": thread_id,
                    "role": msg["role"],
                    "message_id": mid,
                    "timestamp": msg["source_created_at"].isoformat(),
                    "source_thread_id": msg["source_thread_id"],
                    "source_message_id": source_message_id,
                    "turn_index": msg["turn_index"],
                    "source_created_at_inferred": msg["source_created_at_inferred"],
                    "origin": msg["origin"],
                    "era": msg["era"],
                    "source": f"{import_source}_import",
                    "canonical_filter_profile": import_profile,
                    "embedding_status": "pending",
                    "embedding_queued_at": msg["imported_at"].isoformat(),
                    **import_grouping_metadata,
                }
                pending_embed_items.append(
                    {
                        "text": embed_text,
                        "meta": _sanitize_embed_meta(meta),
                    }
                )
                pending_embed_message_ids.append(mid)
            except Exception as e:
                logger.warning(
                    "Failed to queue embedded payload for imported %s message %s: %s",
                    import_source,
                    mid,
                    e,
                )

    # Persist conversation-level candidates (model_editable_context facts).
    # These have no per-message database record, so require_message_db_id=False.
    # model_editable_context is system-instructor-facing and gets classified
    # with ambiguous/system-like source role.
    if not disable_personal_facts and conversation_level_candidates:
        conv_message = {
            "source_thread_id": source_thread_id,
            "source_message_id": None,
            "chatlog_message_id": None,
        }
        conv_classified, conv_discard, _ = _classify_import_candidates(
            conversation_level_candidates,
            source_role="system",
            source_type=f"{import_source}_import",
            source_label=import_source,
        )
        if conv_discard:
            logger.debug(
                "Guardrail discarded %d conversation-level import candidates",
                conv_discard,
            )
        if conv_classified:
            assert pending_facts is not None
            pending_facts.append((conv_message, conv_classified, False))

    return threads_count, messages_count


def _sanitize_embed_text(text: Any) -> str:
    normalized = str(text or "").strip()
    if not normalized:
        return ""
    if len(normalized) > _MAX_EMBED_TEXT_CHARS:
        return normalized[:_MAX_EMBED_TEXT_CHARS]
    return normalized


def _sanitize_embed_meta(meta: Dict[str, Any]) -> Dict[str, Any]:
    safe: Dict[str, Any] = {}
    for key, value in meta.items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            safe[str(key)] = value
            continue
        safe[str(key)] = str(value)
    return safe


def _embed_items_subprocess(items: List[Dict[str, Any]]) -> None:
    # Child process entrypoint: isolate native embedding/indexing libs from API.
    from guardian.vector.store import VectorStore

    store = VectorStore()
    store.add_texts(items)


def _embed_items_best_effort(
    items: List[Dict[str, Any]],
    vector_store: Any,
) -> Dict[str, Any]:
    candidates = len(items)
    diagnostics: Dict[str, Any] = {
        "embedding_candidates": candidates,
        "embeddings_persisted": 0,
        "embeddings_failed": candidates,
        "embedding_coverage_degraded": candidates > 0,
        "failure_class": None,
    }
    if not items:
        diagnostics["embedding_coverage_degraded"] = False
        return diagnostics

    if vector_store is None:
        diagnostics["failure_class"] = "vector_store_unavailable"
        logger.warning(
            "ChatGPT import embedding unavailable; skipped candidate batch size=%d",
            candidates,
        )
        return diagnostics

    if not _IMPORT_EMBED_ISOLATED:
        try:
            persisted = vector_store.add_texts(items)
            if persisted is None:
                persisted_count = candidates
            else:
                persisted_count = max(
                    0,
                    min(candidates, int(persisted)),
                )
            diagnostics["embeddings_persisted"] = persisted_count
            diagnostics["embeddings_failed"] = candidates - persisted_count
            diagnostics["embedding_coverage_degraded"] = (
                diagnostics["embeddings_failed"] > 0
            )
            if diagnostics["embedding_coverage_degraded"]:
                diagnostics["failure_class"] = "partial_write"
        except Exception as exc:
            diagnostics["failure_class"] = type(exc).__name__
            logger.warning(
                "ChatGPT import embedding write failed in-process: %s",
                exc,
            )
        return diagnostics

    try:
        ctx = mp.get_context("spawn")
        proc = ctx.Process(target=_embed_items_subprocess, args=(items,))
        proc.start()
        proc.join(_EMBED_SUBPROCESS_TIMEOUT_S)
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=5.0)
            diagnostics["failure_class"] = "subprocess_timeout"
            logger.warning(
                "ChatGPT import embedding timed out after %.1fs; skipped batch size=%d",
                _EMBED_SUBPROCESS_TIMEOUT_S,
                candidates,
            )
            return diagnostics
        if proc.exitcode != 0:
            diagnostics["failure_class"] = f"subprocess_exit_{proc.exitcode}"
            logger.warning(
                "ChatGPT import embedding subprocess failed with exit code=%s for batch size=%d",
                proc.exitcode,
                candidates,
            )
            return diagnostics
        diagnostics["embeddings_persisted"] = candidates
        diagnostics["embeddings_failed"] = 0
        diagnostics["embedding_coverage_degraded"] = False
        return diagnostics
    except Exception as exc:
        diagnostics["failure_class"] = type(exc).__name__
        logger.warning(
            "ChatGPT import embedding subprocess launch failed: %s",
            exc,
        )
        return diagnostics


def _queue_chatgpt_embedding_batch(
    items: List[Dict[str, Any]],
) -> Dict[str, Any]:
    candidates = len(items)
    diagnostics: Dict[str, Any] = {
        "embedding_candidates": candidates,
        "embeddings_persisted": 0,
        "embeddings_failed": candidates,
        "embedding_coverage_degraded": candidates > 0,
        "failure_class": None,
    }
    if not items:
        diagnostics["embedding_coverage_degraded"] = False
        return diagnostics

    try:
        for item in items:
            payload = {
                "content": item["text"],
                "thread_id": item["meta"].get("thread_id"),
                "role": item["meta"].get("role"),
                "message_id": item["meta"].get("message_id"),
                "meta": item["meta"],
                "origin": item["meta"].get("origin", "chatgpt_import"),
                "source": item["meta"].get("source", "chatgpt_import"),
                "type": "chat_import_embed",
            }
            enqueue_chat_import_embed(payload)
        diagnostics["embeddings_persisted"] = candidates
        diagnostics["embeddings_failed"] = 0
        diagnostics["embedding_coverage_degraded"] = False
        return diagnostics
    except Exception as exc:
        diagnostics["failure_class"] = type(exc).__name__
        logger.warning("ChatGPT import embedding enqueue failed: %s", exc)
        return diagnostics


def _fetch_retryable_chatgpt_embedding_items(
    chatlog_db,
    *,
    user_id: str,
    limit: int = 5000,
) -> List[Dict[str, Any]]:
    if not hasattr(chatlog_db, "_connect"):
        return []

    rows: List[Dict[str, Any]] = []
    try:
        with chatlog_db._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    m.id AS message_id,
                    m.thread_id,
                    m.role,
                    m.content,
                    m.event_at,
                    COALESCE(m.extra_meta, '{}'::jsonb) AS extra_meta
                FROM chat_messages AS m
                JOIN chat_threads AS t
                  ON t.id = m.thread_id
                WHERE t.user_id = %s
                  AND COALESCE(t.metadata->>'import_source', '') = 'chatgpt'
                  AND (
                    COALESCE(m.extra_meta, '{}'::jsonb) ? 'source_message_id'
                    OR COALESCE(m.extra_meta, '{}'::jsonb) ? 'source_thread_id'
                  )
                  AND (
                    COALESCE(m.extra_meta->>'embedding_status', '') = ''
                    OR COALESCE(m.extra_meta->>'embedding_status', '') IN ('pending', 'failed')
                  )
                ORDER BY m.id ASC
                LIMIT %s
                """,
                (user_id, int(limit)),
            )
            rows = list(cur.fetchall() or [])
    except Exception as exc:
        logger.warning(
            "Unable to fetch retryable ChatGPT embedding items for user=%s: %s",
            user_id,
            exc,
        )
        return []

    retry_items: List[Dict[str, Any]] = []
    for row in rows:
        try:
            message_id = int(row.get("message_id"))
        except Exception:
            continue

        raw_meta = row.get("extra_meta")
        existing_meta = raw_meta if isinstance(raw_meta, dict) else {}

        text = _sanitize_embed_text(row.get("content"))
        if not text:
            continue

        event_at = row.get("event_at")
        timestamp = (
            event_at.isoformat()
            if hasattr(event_at, "isoformat")
            else str(existing_meta.get("source_created_at") or "")
        )
        if not timestamp:
            timestamp = datetime.now(timezone.utc).isoformat()

        retry_items.append(
            {
                "message_id": message_id,
                "text": text,
                "meta": _sanitize_embed_meta(
                    {
                        "user_id": user_id,
                        "thread_id": row.get("thread_id"),
                        "role": row.get("role"),
                        "message_id": message_id,
                        "timestamp": timestamp,
                        "source_thread_id": existing_meta.get("source_thread_id"),
                        "source_conversation_template_id": existing_meta.get(
                            "source_conversation_template_id"
                        ),
                        "source_gizmo_id": existing_meta.get("source_gizmo_id"),
                        "source_gizmo_type": existing_meta.get("source_gizmo_type"),
                        "source_message_id": existing_meta.get("source_message_id"),
                        "turn_index": existing_meta.get("turn_index"),
                        "source_created_at_inferred": existing_meta.get(
                            "source_created_at_inferred"
                        ),
                        "origin": "chatgpt_import",
                        "era": "pre_codexify",
                        "source": "chatgpt_import",
                        "canonical_filter_profile": _CHATGPT_IMPORT_PROFILE,
                    }
                ),
            }
        )
    return retry_items


def _persist_chatgpt_embedding_attempt_outcome(
    chatlog_db,
    *,
    message_ids: List[int],
    persisted_count: int,
    failure_reason: Optional[str] = None,
) -> None:
    if not message_ids or not hasattr(chatlog_db, "_connect"):
        return

    persisted_count = max(0, min(int(persisted_count), len(message_ids)))
    persisted_ids = set(message_ids[:persisted_count])
    attempted_at = datetime.now(timezone.utc).isoformat()

    try:
        with chatlog_db._connect() as conn, conn.cursor() as cur:
            for message_id in message_ids:
                cur.execute(
                    """
                    SELECT COALESCE(extra_meta, '{}'::jsonb) AS extra_meta
                    FROM chat_messages
                    WHERE id = %s
                    """,
                    (message_id,),
                )
                row = cur.fetchone()
                row_meta = row.get("extra_meta") if isinstance(row, dict) else {}
                extra_meta = dict(row_meta or {})

                attempts = extra_meta.get("embedding_attempts")
                try:
                    attempts_value = int(attempts)
                except (TypeError, ValueError):
                    attempts_value = 0

                if message_id in persisted_ids:
                    extra_meta["embedding_status"] = "persisted"
                    extra_meta["embedding_last_error"] = None
                else:
                    extra_meta["embedding_status"] = "failed"
                    extra_meta["embedding_last_error"] = str(
                        failure_reason or "embedding_write_failed"
                    )

                extra_meta["embedding_attempts"] = attempts_value + 1
                extra_meta["embedding_last_attempt_at"] = attempted_at

                cur.execute(
                    """
                    UPDATE chat_messages
                    SET extra_meta = %s::jsonb
                    WHERE id = %s
                    """,
                    (json.dumps(extra_meta), message_id),
                )
    except Exception as exc:
        logger.warning(
            "Unable to persist ChatGPT embedding retry outcome for %d messages: %s",
            len(message_ids),
            exc,
        )


def _log_chatgpt_embedding_batch(
    *,
    operation: str,
    batch_index: int,
    batch_total: int,
    candidate_count: int,
    persisted_count: int,
    failed_count: int,
    elapsed_ms: float,
    failure_class: Optional[str],
) -> None:
    level = logger.warning if failed_count > 0 else logger.info
    level(
        "ChatGPT %s embedding handoff batch batch_index=%d batch_total=%d embedding_item_count=%d queued_count=%d failed_count=%d elapsed_ms=%.1f failure_class=%s",
        operation,
        batch_index,
        batch_total,
        candidate_count,
        persisted_count,
        failed_count,
        elapsed_ms,
        failure_class or "none",
    )


def _process_chatgpt_embedding_batches(
    *,
    chatlog_db,
    items: List[Dict[str, Any]],
    message_ids: List[int],
    operation: str,
    failure_reason: str,
) -> Dict[str, Any]:
    diagnostics: Dict[str, Any] = {
        "embedding_candidates": 0,
        "embeddings_persisted": 0,
        "embeddings_failed": 0,
        "embedding_coverage_degraded": False,
    }
    if not items:
        return diagnostics

    batch_size = max(1, int(_IMPORT_EMBED_BATCH_SIZE))
    batch_total = (len(items) + batch_size - 1) // batch_size
    for batch_index, (batch_items, _batch_message_ids) in enumerate(
        _iter_embedding_batches(items, message_ids, batch_size),
        start=1,
    ):
        batch_diagnostics = _queue_chatgpt_embedding_batch(batch_items)
        elapsed_ms = 0.0

        _log_chatgpt_embedding_batch(
            operation=operation,
            batch_index=batch_index,
            batch_total=batch_total,
            candidate_count=int(batch_diagnostics.get("embedding_candidates", 0)),
            persisted_count=int(batch_diagnostics.get("embeddings_persisted", 0)),
            failed_count=int(batch_diagnostics.get("embeddings_failed", 0)),
            elapsed_ms=elapsed_ms,
            failure_class=batch_diagnostics.get("failure_class"),
        )

        diagnostics["embedding_candidates"] += int(
            batch_diagnostics.get("embedding_candidates", 0)
        )
        diagnostics["embeddings_persisted"] += int(
            batch_diagnostics.get("embeddings_persisted", 0)
        )
        diagnostics["embeddings_failed"] += int(
            batch_diagnostics.get("embeddings_failed", 0)
        )

    diagnostics["embedding_coverage_degraded"] = diagnostics["embeddings_failed"] > 0
    return diagnostics


def _validate_chatgpt_export_payload(data: Any) -> List[Dict[str, Any]]:
    if not isinstance(data, list):
        raise ValueError(
            "Invalid export format: expected a JSON array of conversations."
        )

    if not data:
        return []

    dict_items = [item for item in data if isinstance(item, dict)]
    if not dict_items:
        raise ValueError(
            "Invalid export format: expected conversation objects in the JSON array."
        )

    with_mapping = [
        item for item in dict_items if isinstance(item.get("mapping"), dict)
    ]
    if with_mapping:
        return dict_items

    first = dict_items[0]
    shared_keys = {"id", "conversation_id", "title", "is_anonymous"}
    if shared_keys.issubset(set(first.keys())):
        raise ValueError(
            "Unsupported ChatGPT export file: this looks like shared_conversations metadata. "
            "Use the full conversations JSON export (contains a 'mapping' field)."
        )

    raise ValueError(
        "Invalid export format: no conversation objects with a 'mapping' field were found."
    )


def _resolve_imports_project_id(chatlog_db, user_id: str) -> int:
    """Resolve only an active Imports destination owned by the importing account."""
    ensure_owned = getattr(chatlog_db, "ensure_owned_imports_project", None)
    if not callable(ensure_owned):
        raise RuntimeError(
            "Conversation store cannot verify an account-owned Imports project"
        )
    project_id = ensure_owned(user_id)
    if type(project_id) is not int or project_id < 1:
        raise RuntimeError("Unable to resolve an active owned Imports project")
    return project_id


def _build_import_grouping_metadata(
    conversation: Dict[str, Any],
) -> Dict[str, Any]:
    metadata: Dict[str, Any] = {}

    adapter_metadata = conversation.get("_codexify_import_metadata")
    if isinstance(adapter_metadata, dict):
        for key, value in adapter_metadata.items():
            if not isinstance(key, str) or not key.startswith("openai_export_"):
                continue
            if isinstance(value, (str, int, float, bool)) or value is None:
                metadata[key] = value
            else:
                metadata[key] = json.loads(json.dumps(value, default=str))

    template_id = _normalize_template_id(conversation.get("conversation_template_id"))
    if template_id:
        metadata["source_conversation_template_id"] = template_id

    gizmo_id = conversation.get("gizmo_id")
    if isinstance(gizmo_id, str) and gizmo_id.strip():
        metadata["source_gizmo_id"] = gizmo_id.strip()

    gizmo_type = conversation.get("gizmo_type")
    if isinstance(gizmo_type, str) and gizmo_type.strip():
        metadata["source_gizmo_type"] = gizmo_type.strip()

    return metadata


def _parse_export_timestamp(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    try:
        ts = float(value)
    except (TypeError, ValueError):
        return None
    # Some exports provide milliseconds, normalize to seconds.
    if ts > 1_000_000_000_000:
        ts = ts / 1000.0
    try:
        return datetime.fromtimestamp(ts, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def _extract_text_content(content: Dict[str, Any]) -> str:
    content_parts = content.get("parts") or []
    text_segments: list[str] = []
    for part in content_parts:
        if isinstance(part, str):
            text_segments.append(part)
        elif isinstance(part, dict):
            part_text = part.get("text")
            if isinstance(part_text, str):
                text_segments.append(part_text)
    text_content = "\n".join([segment for segment in text_segments if segment])
    if not text_content.strip():
        fallback_text = content.get("text")
        if isinstance(fallback_text, str):
            text_content = fallback_text
    return text_content


def _extract_multimodal_content(content: Dict[str, Any]) -> str:
    parts = content.get("parts")
    if not isinstance(parts, list):
        return ""

    rendered: list[str] = []
    for part in parts:
        if isinstance(part, str):
            if part.strip():
                rendered.append(part)
            continue
        if not isinstance(part, dict):
            continue

        part_type = str(part.get("content_type") or "").strip().lower()
        if part_type == "image_asset_pointer":
            metadata = part.get("metadata")
            if isinstance(metadata, dict):
                dalle_prompt = metadata.get("dalle_prompt")
                dalle_block = metadata.get("dalle")
                if isinstance(dalle_block, dict):
                    dalle_prompt = dalle_prompt or dalle_block.get("prompt")
                if isinstance(dalle_prompt, str) and dalle_prompt.strip():
                    rendered.append(f"[DALL-E Image: {dalle_prompt.strip()}]")
                    continue
            rendered.append("[Image]")
            continue
        if part_type == "code_interpreter_output":
            output = part.get("output") or part.get("text")
            if isinstance(output, str) and output.strip():
                rendered.append(f"```output\n{output.strip()}\n```")
                continue
        if part_type == "audio_transcription":
            text = part.get("text")
            if isinstance(text, str) and text.strip():
                rendered.append(f"[Audio transcription]\n{text.strip()}")
                continue

        text = part.get("text")
        if isinstance(text, str) and text.strip():
            rendered.append(text)

    return "\n".join(rendered)


def _extract_user_editable_context(content: Dict[str, Any]) -> str:
    text = content.get("text")
    if not isinstance(text, str):
        return ""
    cleaned = text.strip()
    if not cleaned:
        return ""

    wrappers = (
        "The user provided the following information about themselves:",
        "The user provided the additional info about how they would like you to respond:",
    )
    for wrapper in wrappers:
        cleaned = cleaned.replace(wrapper, "").strip()
    return cleaned


def _contains_dalle_image(content: Dict[str, Any]) -> bool:
    if str(content.get("content_type") or "") != "multimodal_text":
        return False
    parts = content.get("parts")
    if not isinstance(parts, list):
        return False
    for part in parts:
        if not isinstance(part, dict):
            continue
        if str(part.get("content_type") or "") != "image_asset_pointer":
            continue
        metadata = part.get("metadata")
        if not isinstance(metadata, dict):
            continue
        if metadata.get("dalle_prompt"):
            return True
        dalle_block = metadata.get("dalle")
        if isinstance(dalle_block, dict) and dalle_block.get("prompt"):
            return True
    return False


def _is_user_system_message(message: Dict[str, Any]) -> bool:
    metadata = message.get("metadata")
    if isinstance(metadata, dict) and metadata.get("is_user_system_message"):
        return True
    content = message.get("content")
    if (
        isinstance(content, dict)
        and content.get("content_type") == "user_editable_context"
    ):
        return True
    return False


def _canonicalize_message_role(
    raw_role: Any, content: Dict[str, Any]
) -> Tuple[str, Optional[str]]:
    role, source_role_raw = _map_role(raw_role)
    # Tool messages that include DALL-E payloads should read as assistant output.
    if role == "tool" and _contains_dalle_image(content):
        return "assistant", source_role_raw
    return role, source_role_raw


def _should_filter_message(
    *,
    raw_role: str,
    content: Dict[str, Any],
    message: Dict[str, Any],
) -> Optional[str]:
    metadata = message.get("metadata")
    if isinstance(metadata, dict) and metadata.get(
        "is_visually_hidden_from_conversation"
    ):
        return "visually_hidden"

    content_type = str(content.get("content_type") or "").strip().lower()
    if content_type in _FILTERED_CONTENT_TYPES:
        return f"content_type: {content_type}"

    if raw_role == "system" and not _is_user_system_message(message):
        return "internal_system"

    if raw_role == "tool" and not _contains_dalle_image(content):
        return "tool_noise"

    if (
        raw_role == "assistant"
        and content_type == "text"
        and content.get("parts") == [""]
    ):
        return "assistant_placeholder"

    return None


def _extract_canonical_content(
    *,
    content: Dict[str, Any],
    raw_role: str,
) -> str:
    content_type = str(content.get("content_type") or "").strip().lower()

    if content_type in {"", "text"}:
        return _extract_text_content(content)

    if content_type == "code":
        code = content.get("text")
        if isinstance(code, str) and code.strip():
            language = str(content.get("language") or "").strip()
            return (
                f"```{language}\n{code.strip()}\n```"
                if language
                else f"```\n{code.strip()}\n```"
            )
        return ""

    if content_type == "execution_output":
        output = content.get("text")
        if isinstance(output, str) and output.strip():
            return f"```output\n{output.strip()}\n```"
        return ""

    if content_type == "multimodal_text":
        return _extract_multimodal_content(content)

    if content_type == "user_editable_context":
        return _extract_user_editable_context(content)

    if content_type == "tether_browsing_display":
        result = content.get("result")
        return result if isinstance(result, str) else ""

    if content_type == "tether_quote":
        lines: list[str] = []
        title = content.get("title")
        if isinstance(title, str) and title.strip():
            lines.append(f"**{title.strip()}**")
        quote = content.get("text")
        if isinstance(quote, str) and quote.strip():
            lines.append(f"> {quote.strip()}")
        url = content.get("url")
        if isinstance(url, str) and url.strip():
            lines.append(f"Source: {url.strip()}")
        return "\n".join(lines)

    if content_type == "sonic_webpage":
        text = content.get("text")
        url = content.get("url")
        if isinstance(text, str) and text.strip():
            if isinstance(url, str) and url.strip():
                return f"[Web Content from {url.strip()}]\n{text.strip()}"
            return text.strip()

    # Fallback for unknown content types: retain plain text when possible.
    fallback = _extract_text_content(content)
    if fallback.strip():
        return fallback

    text = content.get("text")
    if isinstance(text, str):
        return text

    # Tool role fallback may still have useful rendered parts.
    if raw_role == "tool":
        return _extract_multimodal_content(content)

    return ""


def _normalize_template_id(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    if not candidate.startswith("g-p-"):
        return None
    return candidate


def _map_role(raw_role: Any) -> Tuple[str, Optional[str]]:
    role = str(raw_role or "").strip().lower()
    if role in {"assistant", "user", "system", "tool"}:
        return role, None
    if role:
        # Keep unknown roles visible while mapping to a safe canonical role.
        return "tool", role
    return "system", None


def _resolve_active_node(mapping: Dict[str, Any], current_node: Any) -> Optional[str]:
    if isinstance(current_node, str) and current_node in mapping:
        return current_node

    # Deterministic fallback: select leaf with message payload, then lexical id.
    children: Dict[str, int] = dict.fromkeys(mapping.keys(), 0)
    for node in mapping.values():
        parent = node.get("parent") if isinstance(node, dict) else None
        if isinstance(parent, str) and parent in children:
            children[parent] += 1
    leaves = sorted(
        [
            node_id
            for node_id, child_count in children.items()
            if child_count == 0 and mapping.get(node_id, {}).get("message")
        ]
    )
    if leaves:
        return leaves[-1]
    all_ids = sorted(mapping.keys())
    return all_ids[-1] if all_ids else None


def _linearize_mainline(
    mapping: Dict[str, Any], current_node: Any
) -> List[Tuple[str, Dict[str, Any]]]:
    active_node = _resolve_active_node(mapping, current_node)
    if not active_node:
        return []

    chain: List[Tuple[str, Dict[str, Any]]] = []
    seen: set[str] = set()
    node_id = active_node
    while isinstance(node_id, str) and node_id in mapping and node_id not in seen:
        seen.add(node_id)
        node = mapping[node_id]
        if isinstance(node, dict):
            chain.append((node_id, node))
            parent = node.get("parent")
            node_id = parent if isinstance(parent, str) else ""
            continue
        break
    chain.reverse()
    return chain


def _find_existing_thread_for_source(
    chatlog_db,
    user_id: str,
    source_thread_id: str,
    origin_system: str | None = None,
    openai_import_source_id: str | None = None,
) -> Optional[int]:
    if not source_thread_id or not hasattr(chatlog_db, "_connect"):
        return None
    origin_filter = "AND ct.origin_system = %s" if origin_system is not None else ""
    params = (
        (user_id, origin_system, source_thread_id)
        if origin_system is not None
        else (user_id, source_thread_id)
    )
    # Legacy callers still resolve the earliest row, but sort any scoped
    # collision first so they cannot accidentally adopt a grouped import.
    projection = (
        "DISTINCT cm.thread_id, to_jsonb(ct)->>'openai_import_source_id' AS import_source_id"
        if openai_import_source_id is not None
        else "cm.thread_id, to_jsonb(ct)->>'openai_import_source_id' AS import_source_id"
    )
    ordering = (
        "cm.thread_id"
        if openai_import_source_id is not None
        else "(to_jsonb(ct)->>'openai_import_source_id' IS NOT NULL) DESC, cm.id ASC LIMIT 1"
    )
    with chatlog_db._connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {projection}
            FROM chat_messages cm
            JOIN chat_threads ct ON ct.id = cm.thread_id
            WHERE ct.user_id = %s
              {origin_filter}
              AND cm.extra_meta->>'source_thread_id' = %s
            ORDER BY {ordering}
            """,
            params,
        )
        if openai_import_source_id is None:
            row = cur.fetchone()
            rows = [row] if row else []
        else:
            rows = cur.fetchall()
        if not rows:
            return None
        if any(
            row.get("import_source_id") != openai_import_source_id for row in rows
        ) or (openai_import_source_id is not None and len(rows) != 1):
            from guardian.core.openai_import_routing import (
                OpenAIImportPlacementConflict,
            )

            raise OpenAIImportPlacementConflict(
                "OpenAI conversation already belongs to another import source or to a legacy import"
            )
        thread_id = int(rows[0]["thread_id"])
        if openai_import_source_id is not None:
            cur.execute(
                """SELECT ct.id FROM chat_threads ct
                JOIN projects p ON p.id = ct.project_id AND p.user_id = ct.user_id
                WHERE ct.id = %s AND ct.user_id = %s AND p.archived_at IS NULL
                FOR UPDATE OF ct, p""",
                (thread_id, user_id),
            )
            if cur.fetchone() is None:
                from guardian.core.openai_import_routing import (
                    OpenAIImportPlacementConflict,
                )

                raise OpenAIImportPlacementConflict(
                    "The existing OpenAI conversation is not in an active owned Project"
                )
        return thread_id


def _find_existing_message_for_source(
    chatlog_db, thread_id: int, source_message_id: str
) -> Optional[Dict[str, Any]]:
    if not source_message_id or not hasattr(chatlog_db, "_connect"):
        return None
    with chatlog_db._connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, extra_meta, content, role, to_jsonb(m)->>'user_id' AS user_id,
                   to_jsonb(m)->>'imported_origin_custody' AS imported_origin_custody
            FROM chat_messages m
            WHERE thread_id = %s
              AND extra_meta->>'source_message_id' = %s
            ORDER BY id ASC
            LIMIT 1
            FOR SHARE
            """,
            (thread_id, source_message_id),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def _create_message_with_fallback(
    chatlog_db,
    thread_id: int,
    role: str,
    content: str,
    created_at: datetime,
) -> int:
    try:
        return chatlog_db.create_message(
            thread_id,
            role,
            content,
            created_at=created_at.isoformat(),
        )
    except TypeError:
        return chatlog_db.create_message(thread_id, role, content)


def _merge_temporal_meta(
    existing_meta: Dict[str, Any], new_meta: Dict[str, Any]
) -> Dict[str, Any]:
    merged = dict(existing_meta or {})
    for key, value in new_meta.items():
        if key == "imported_at" and merged.get(key):
            continue
        if key == "turn_index" and merged.get(key) is not None:
            continue
        if merged.get(key) is None:
            merged[key] = value
            continue
        if key not in merged:
            merged[key] = value
    for key, value in new_meta.items():
        if key not in merged:
            merged[key] = value
    return merged


def _persist_temporal_metadata(
    chatlog_db,
    message_id: int,
    merged_meta: Dict[str, Any],
    source_created_at: datetime,
) -> None:
    if not hasattr(chatlog_db, "_connect"):
        return
    with chatlog_db._connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE chat_messages
            SET event_at = COALESCE(event_at, %s),
                extra_meta = %s::jsonb
            WHERE id = %s
            """,
            (
                source_created_at.isoformat(),
                json.dumps(merged_meta),
                message_id,
            ),
        )


def _build_raw_envelope(
    *,
    raw_role: str,
    content: Dict[str, Any],
    message: Dict[str, Any],
) -> Dict[str, Any]:
    metadata = (
        message.get("metadata") if isinstance(message.get("metadata"), dict) else {}
    )
    content_type = str(content.get("content_type") or "").strip().lower() or None
    return {
        "author_role": raw_role or None,
        "content_type": content_type,
        "is_user_system_message": bool(_is_user_system_message(message)),
        "is_visually_hidden_from_conversation": bool(
            metadata.get("is_visually_hidden_from_conversation")
        ),
    }


def _normalize_mainline_messages(
    *,
    mainline_nodes: List[Tuple[str, Dict[str, Any]]],
    source_thread_id: str,
    conversation_created_at: Optional[datetime],
    imported_at: datetime,
    import_grouping_metadata: Dict[str, Any],
    extract_context_facts: bool = True,
) -> Tuple[List[Dict[str, Any]], int, Dict[str, int], List[Dict[str, Any]]]:
    messages: list[dict[str, Any]] = []
    filtered_count = 0
    filtered_reasons: dict[str, int] = {}
    model_editable_context_candidates: list[dict[str, Any]] = []

    for turn_index, (node_id, node) in enumerate(mainline_nodes):
        message = node.get("message")
        if not isinstance(message, dict):
            continue

        author = message.get("author")
        if isinstance(author, dict):
            raw_role = (
                str(author.get("role") or message.get("role") or "").strip().lower()
            )
        else:
            raw_role = str(message.get("role") or "").strip().lower()

        content = message.get("content")
        if not isinstance(content, dict):
            content = {}

        filter_reason = _should_filter_message(
            raw_role=raw_role,
            content=content,
            message=message,
        )
        if filter_reason:
            # Extract third-person personal facts from model_editable_context
            # BEFORE discarding the message content from the thread.
            if (
                extract_context_facts
                and filter_reason == "content_type: model_editable_context"
            ):
                context_text = _extract_text_content(content)
                if context_text:
                    temp_msg = {
                        "content": context_text,
                        "source_thread_id": source_thread_id,
                    }
                    third_person_candidates = (
                        extract_personal_fact_candidates_third_person(temp_msg)
                    )
                    model_editable_context_candidates.extend(third_person_candidates)
            filtered_count += 1
            filtered_reasons[filter_reason] = filtered_reasons.get(filter_reason, 0) + 1
            continue

        canonical_text = _extract_canonical_content(
            content=content,
            raw_role=raw_role,
        )
        if not canonical_text.strip():
            filtered_count += 1
            filtered_reasons["empty_content"] = (
                filtered_reasons.get("empty_content", 0) + 1
            )
            continue

        create_time = message.get("create_time")
        message_created_at = _parse_export_timestamp(create_time)
        source_time_basis = "message"
        source_created_at_inferred = False
        if not message_created_at:
            message_created_at = conversation_created_at
            source_time_basis = "conversation"
        if not message_created_at:
            message_created_at = imported_at
            source_created_at_inferred = True
            source_time_basis = "acquisition"

        guardian_role, source_role_raw = _canonicalize_message_role(raw_role, content)

        messages.append(
            {
                "role": guardian_role,
                "content": canonical_text,
                "content_type": str(content.get("content_type") or "").strip().lower(),
                "source_created_at": message_created_at,
                "source_created_at_inferred": source_created_at_inferred,
                "imported_at": imported_at,
                "source_thread_id": source_thread_id,
                "source_message_id": str(node_id),
                "mapping_node_record_id": (
                    None
                    if node.get("_codexify_synthetic_identity")
                    else node.get("id", node_id)
                ),
                "source_is_internal": _is_user_system_message(message),
                "source_time_basis": source_time_basis,
                "turn_index": turn_index,
                "source_role_raw": source_role_raw,
                "raw_role": raw_role,
                "raw_message": dict(message),
                "origin": "chatgpt_import",
                "era": "pre_codexify",
            }
        )

    return (
        messages,
        filtered_count,
        filtered_reasons,
        model_editable_context_candidates,
    )


def _merge_thread_metadata(
    existing: Dict[str, Any] | None,
    updates: Dict[str, Any],
) -> Dict[str, Any]:
    merged = dict(existing or {})
    for key, value in updates.items():
        if value is None:
            continue
        if key not in merged or merged.get(key) in (None, ""):
            merged[key] = value
            continue
        if key == "import_summary" and isinstance(value, dict):
            existing_summary = merged.get("import_summary")
            if isinstance(existing_summary, dict):
                summary = dict(existing_summary)
                for k, v in value.items():
                    if k not in summary:
                        summary[k] = v
                    elif isinstance(v, int) and isinstance(summary.get(k), int):
                        summary[k] = max(summary[k], v)
                    elif isinstance(v, dict) and isinstance(summary.get(k), dict):
                        merged_counts = dict(summary[k])
                        for rk, rv in v.items():
                            if isinstance(rv, int):
                                merged_counts[rk] = max(
                                    int(merged_counts.get(rk) or 0), rv
                                )
                        summary[k] = merged_counts
                    else:
                        summary[k] = v
                merged[key] = summary
                continue
        merged[key] = value
    return merged


def _update_thread_metadata_best_effort(
    chatlog_db,
    *,
    thread_id: int,
    updates: Dict[str, Any],
    strict: bool = False,
) -> None:
    try:
        get_thread = getattr(chatlog_db, "get_chat_thread", None)
        update_thread_metadata = getattr(chatlog_db, "update_thread_metadata", None)
        if not callable(get_thread) or not callable(update_thread_metadata):
            return
        thread = get_thread(thread_id)
        if not isinstance(thread, dict):
            thread = {}
        existing_metadata = thread.get("metadata")
        if not isinstance(existing_metadata, dict):
            existing_metadata = {}
        merged = _merge_thread_metadata(existing_metadata, updates)
        updated = update_thread_metadata(thread_id, merged)
        if strict and not updated:
            raise RuntimeError(f"Thread {thread_id} provenance update failed")
    except Exception:
        if strict:
            raise
        return


def ingest_chatgpt_export(
    content: bytes, user_id: Optional[str] = None
) -> Dict[str, int]:
    """
    Ingest a ChatGPT export (JSON bytes) into the database and vector store.
    """
    if not user_id:
        raise ValueError(
            "ingest_chatgpt_export requires a valid user_id (got None or empty)"
        )

    hint = _detect_non_json_hint(content)
    if hint:
        raise ValueError(hint)

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        raise ValueError("Invalid JSON file: unable to parse uploaded content.")

    data = _validate_chatgpt_export_payload(parsed)

    return ingest_chatgpt_conversation_records(data, user_id=user_id)


def ingest_chatgpt_conversation_records(
    data: List[Dict[str, Any]],
    user_id: Optional[str] = None,
    embedding_mode: str = "enqueue",
    disable_personal_facts: bool = False,
    openai_import_source_id: str | None = None,
    openai_import_job_id: str | None = None,
    materialization: _ImportMaterialization | None = None,
) -> Dict[str, Any]:
    """Ingest validated ChatGPT-shaped conversation records.

    embedding_mode controls inline embedding enqueue behavior:
    - "defer": skip inline enqueue, leave embeddings to worker backfill
    - "enqueue": best-effort enqueue after import (backward-compatible default)
    - "off": skip inline enqueue, report as explicitly disabled

    disable_personal_facts: skip personal fact extraction during import
        (useful for Stage A messages-only passes).
    """
    if not user_id:
        raise ValueError(
            "ingest_chatgpt_conversation_records requires a valid user_id (got None or empty)"
        )
    if openai_import_job_id is not None and openai_import_source_id is None:
        raise ValueError("A saved import job requires its selected source")

    if materialization is not None:
        if not isinstance(materialization, _ImportMaterialization):
            raise ImportMaterializationError("Invalid OpenAI materialization")
        materialization.require_scope(
            openai_import_job_id, user_id, openai_import_source_id
        )
        # Consume only the canonical decoded envelope. The ordinary callback
        # and diagnostics copy is never the normalizer's authority.
        data = [materialization._read_conversation(conv) for conv in data]
    data = _validate_chatgpt_export_payload(data)

    chatlog_db = dependencies.chatlog_db

    if not chatlog_db:
        # Try to init if not ready (e.g. in tests)
        chatlog_db = dependencies.init_database()

    if not chatlog_db:
        raise RuntimeError("Database not available")

    threads_count = 0
    messages_count = 0
    messages_filtered = 0
    from guardian.core.openai_import_routing import (
        UnresolvedOpenAIGroup,
        classify_openai_group,
        original_openai_conversation_id,
    )

    placement_stats = {"projects_created": 0, "projects_reused": 0}
    unresolved_grouping_ids: list[str] = []
    imports_project_id = (
        None
        if openai_import_source_id is not None
        else _resolve_imports_project_id(chatlog_db, user_id)
    )
    pending_embed_items: List[Dict[str, Any]] = []
    pending_embed_message_ids: List[int] = []

    for conv in data:
        writing_canonical = False
        try:
            if not user_id:
                raise RuntimeError("User identity lost during ChatGPT import loop")

            # Process messages
            mapping = conv.get("mapping", {})
            if not isinstance(mapping, dict):
                logger.warning("Skipping conversation with non-dict mapping")
                continue

            source_thread_id = str(conv.get("id") or conv.get("conversation_id") or "")
            conversation_created_at = _parse_export_timestamp(
                conv.get("create_time")
            ) or _parse_export_timestamp(conv.get("update_time"))
            imported_at = datetime.now(timezone.utc)
            import_grouping_metadata = _build_import_grouping_metadata(conv)

            # Linearize canonical mainline (root -> active leaf).
            mainline_nodes = _linearize_mainline(mapping, conv.get("current_node"))
            (
                messages,
                conv_filtered_count,
                filtered_reasons,
                model_editable_context_candidates,
            ) = _normalize_mainline_messages(
                mainline_nodes=mainline_nodes,
                source_thread_id=source_thread_id,
                conversation_created_at=conversation_created_at,
                imported_at=imported_at,
                import_grouping_metadata=import_grouping_metadata,
            )
            messages_filtered += conv_filtered_count

            # Avoid creating empty threads for malformed/empty conversations.
            if not messages:
                continue

            title = str(conv.get("title") or "Imported Chat")
            source_scope = {}
            if openai_import_source_id is not None:
                try:
                    group_id = classify_openai_group(conv)
                    source_thread_id = original_openai_conversation_id(conv)
                except UnresolvedOpenAIGroup:
                    unresolved_grouping_ids.append(source_thread_id)
                    continue
                source_scope = {
                    "openai_import_source_id": openai_import_source_id,
                    "openai_group_id": group_id,
                    "placement_stats": placement_stats,
                    "openai_import_job_id": openai_import_job_id,
                }
                if materialization is not None:
                    source_scope["materialization"] = materialization
                    source_scope["message_tags"] = [
                        materialization._tag(
                            "normalized-message",
                            source_thread_id,
                            _CHATGPT_IMPORT_PROFILE,
                            message,
                        )
                        for message in messages
                    ]

            writing_canonical = True
            imported_threads, imported_messages = _ingest_canonical_messages(
                chatlog_db=chatlog_db,
                user_id=user_id,
                title=title,
                thread_summary="Imported from ChatGPT",
                import_source="chatgpt",
                import_profile=_CHATGPT_IMPORT_PROFILE,
                source_thread_id=source_thread_id,
                messages=messages,
                imports_project_id=imports_project_id,
                import_grouping_metadata=import_grouping_metadata,
                pending_embed_items=pending_embed_items,
                pending_embed_message_ids=pending_embed_message_ids,
                filtered_count=conv_filtered_count,
                filtered_reasons=filtered_reasons,
                conversation_level_candidates=model_editable_context_candidates,
                embedding_mode=embedding_mode,
                disable_personal_facts=disable_personal_facts,
                **source_scope,
            )
            threads_count += imported_threads
            messages_count += imported_messages

        except (ValueError, KeyError, TypeError) as e:
            if writing_canonical or materialization is not None:
                raise
            logger.error("Failed to import conversation: %s", e)
            continue

    embedding_diagnostics: Dict[str, Any] = {
        "embedding_candidates": len(pending_embed_items),
        "embeddings_persisted": 0,
        "embeddings_failed": 0,
        "embedding_coverage_degraded": False,
        "embedding_mode": embedding_mode,
    }

    if embedding_mode in ("defer", "off"):
        if pending_embed_items:
            logger.info(
                "ChatGPT import embedding %s: %d candidates deferred to worker backfill",
                embedding_mode,
                len(pending_embed_items),
            )
    elif embedding_mode == "enqueue":
        embedding_diagnostics = _process_chatgpt_embedding_batches(
            chatlog_db=chatlog_db,
            items=pending_embed_items,
            message_ids=pending_embed_message_ids,
            operation="import",
            failure_reason="embedding_coverage_degraded",
        )
    embedding_diagnostics["embedding_mode"] = embedding_mode

    return {
        "threads_imported": threads_count,
        "messages_imported": messages_count,
        **placement_stats,
        **(
            {"unresolved_grouping_ids": unresolved_grouping_ids}
            if openai_import_source_id is not None
            else {}
        ),
        "messages_filtered": messages_filtered,
        "embedding_candidates": embedding_diagnostics["embedding_candidates"],
        "embeddings_persisted": embedding_diagnostics["embeddings_persisted"],
        "embeddings_failed": embedding_diagnostics["embeddings_failed"],
        "embedding_coverage_degraded": embedding_diagnostics[
            "embedding_coverage_degraded"
        ],
    }


def ingest_claude_export(
    content: bytes,
    user_id: Optional[str] = None,
    *,
    logical_source: str | None = None,
    verified_project_memberships: Dict[str, str] | None = None,
) -> Dict[str, int]:
    """
    Ingest a Claude export (JSON bytes) into the database and vector store.
    """
    if not user_id:
        raise ValueError(
            "ingest_claude_export requires a valid user_id (got None or empty)"
        )

    chatlog_db = dependencies.chatlog_db
    if not chatlog_db:
        chatlog_db = dependencies.init_database()
    if not chatlog_db:
        raise RuntimeError("Database not available")

    hint = _detect_non_json_hint(content)
    if hint:
        raise ValueError(hint)

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        raise ValueError("Invalid JSON file: unable to parse uploaded content.")

    data = _validate_claude_export_payload(parsed)

    threads_count = 0
    messages_count = 0
    messages_filtered = 0
    conversations_accepted = 0
    conversations_failed = 0
    canonical_duplicate_count = 0
    projects_created = 0
    projects_reused = 0
    imports_project_id = _resolve_imports_project_id(chatlog_db, user_id)
    if logical_source is None:
        from guardian.core.anthropic_import_routing import ANTHROPIC_LOGICAL_SOURCE

        logical_source = ANTHROPIC_LOGICAL_SOURCE
    verified_project_memberships = verified_project_memberships or {}
    pending_embed_items: List[Dict[str, Any]] = []
    pending_embed_message_ids: List[int] = []

    for conv in data:
        writing_canonical = False
        try:
            if not user_id:
                raise RuntimeError("User identity lost during Claude import loop")

            source_thread_id = _coerce_string(
                conv.get("uuid")
                or conv.get("id")
                or conv.get("conversation_id")
                or conv.get("chat_id")
            )
            if not source_thread_id:
                title_seed = _coerce_string(
                    conv.get("name") or conv.get("title") or "claude-thread"
                )
                source_thread_id = f"claude-thread-{_stable_text_hash(title_seed + json.dumps(conv, sort_keys=True, default=str))[:24]}"

            conversation_created_at = (
                _coerce_datetime_string(conv.get("created_at"))
                or _coerce_datetime_string(conv.get("updated_at"))
                or _coerce_datetime_string(conv.get("createdAt"))
                or _coerce_datetime_string(conv.get("updatedAt"))
            )
            imported_at = datetime.now(timezone.utc)
            import_grouping_metadata: Dict[str, Any] = {}
            raw_project_id = conv.get("project_uuid")
            source_project_id = (
                raw_project_id
                if isinstance(raw_project_id, str) and raw_project_id
                else None
            )
            project_membership_verified = bool(
                source_project_id
                and verified_project_memberships.get(source_thread_id)
                == source_project_id
            )

            (
                messages,
                conv_filtered_count,
                filtered_reasons,
            ) = _normalize_claude_messages(
                conversation=conv,
                source_thread_id=source_thread_id,
                conversation_created_at=conversation_created_at,
                imported_at=imported_at,
            )
            messages_filtered += conv_filtered_count

            if not messages:
                continue

            title = _coerce_string(
                conv.get("name") or conv.get("title") or "Imported Claude Chat"
            )
            writing_canonical = True
            imported_threads, imported_messages = _ingest_canonical_messages(
                chatlog_db=chatlog_db,
                user_id=user_id,
                title=title,
                thread_summary="Imported from Claude",
                import_source="claude",
                import_profile=_CLAUDE_IMPORT_PROFILE,
                source_thread_id=source_thread_id,
                messages=messages,
                imports_project_id=imports_project_id,
                import_grouping_metadata=import_grouping_metadata,
                pending_embed_items=pending_embed_items,
                pending_embed_message_ids=pending_embed_message_ids,
                filtered_count=conv_filtered_count,
                filtered_reasons=filtered_reasons,
                embedding_mode="enqueue",
                anthropic_logical_source=logical_source,
                anthropic_source_project_id=source_project_id,
                anthropic_project_membership_verified=project_membership_verified,
            )
            threads_count += imported_threads
            messages_count += imported_messages
            conversations_accepted += 1
            canonical_duplicate_count += (1 - imported_threads) + (
                len(messages) - imported_messages
            )
        except (ValueError, KeyError, TypeError) as e:
            if writing_canonical:
                raise
            logger.error(
                "Failed to import Claude conversation before canonical write error_type=%s",
                type(e).__name__,
            )
            conversations_failed += 1
            continue

    embedding_diagnostics = _process_chatgpt_embedding_batches(
        chatlog_db=chatlog_db,
        items=pending_embed_items,
        message_ids=pending_embed_message_ids,
        operation="import",
        failure_reason="embedding_coverage_degraded",
    )

    return {
        "threads_imported": threads_count,
        "messages_imported": messages_count,
        "conversations_accepted": conversations_accepted,
        "conversations_failed": conversations_failed,
        "canonical_duplicate_count": canonical_duplicate_count,
        "projects_created": projects_created,
        "projects_reused": projects_reused,
        "messages_filtered": messages_filtered,
        "embedding_candidates": embedding_diagnostics["embedding_candidates"],
        "embeddings_persisted": embedding_diagnostics["embeddings_persisted"],
        "embeddings_failed": embedding_diagnostics["embeddings_failed"],
        "embedding_coverage_degraded": embedding_diagnostics[
            "embedding_coverage_degraded"
        ],
    }


def retry_chatgpt_import_embeddings(
    *, user_id: Optional[str] = None, limit: int = 5000
) -> Dict[str, Any]:
    if not user_id:
        raise ValueError(
            "retry_chatgpt_import_embeddings requires a valid user_id (got None or empty)"
        )

    chatlog_db = dependencies.chatlog_db
    if not chatlog_db:
        chatlog_db = dependencies.init_database()
    if not chatlog_db:
        raise RuntimeError("Database not available")

    retryable_items = _fetch_retryable_chatgpt_embedding_items(
        chatlog_db,
        user_id=user_id,
        limit=limit,
    )
    if not retryable_items:
        return {
            "embedding_candidates": 0,
            "embeddings_persisted": 0,
            "embeddings_failed": 0,
            "embedding_coverage_degraded": False,
        }

    payload_items = [
        {"text": item["text"], "meta": item["meta"]} for item in retryable_items
    ]
    message_ids = [
        int(item["message_id"])
        for item in retryable_items
        if item.get("message_id") is not None
    ]

    diagnostics = _process_chatgpt_embedding_batches(
        chatlog_db=chatlog_db,
        items=payload_items,
        message_ids=message_ids,
        operation="retry",
        failure_reason="embedding_retry_degraded",
    )
    return {
        "embedding_candidates": int(diagnostics.get("embedding_candidates", 0)),
        "embeddings_persisted": int(diagnostics.get("embeddings_persisted", 0)),
        "embeddings_failed": int(diagnostics.get("embeddings_failed", 0)),
        "embedding_coverage_degraded": bool(
            diagnostics.get("embedding_coverage_degraded", False)
        ),
    }
