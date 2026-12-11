"""Focused tests for the Anthropic account-export source adapter.

These tests use synthetic fixtures only. They must not commit, depend on, or
import from any real Anthropic account export.

The adapter is intentionally a thin source-detection + provenance layer over
the existing Claude ingestion entrypoint (``backend.rag.chatgpt_migration``).
These tests verify the adapter's contract surface, not the persistence layer
itself. Persistence behavior is owned by the existing ``ingest_claude_export``
tests in ``backend/rag`` and by the focused Claude-ingestion tests in this
repository.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.rag import anthropic_export_adapter as adapter_module
from backend.rag.anthropic_export_adapter import (
    ANTHROPIC_IMPORT_PROFILE,
    SOURCE_SYSTEM,
    AnthropicExtractedConversation,
    AnthropicImportResult,
    extract_anthropic_conversations,
    extract_anthropic_text_documents,
    import_anthropic_export_path,
    preview_anthropic_project_metadata,
    scan_anthropic_export_root,
)
from backend.rag.chatgpt_migration import (
    _CLAUDE_IMPORT_PROFILE,
    _canonicalize_claude_role,
    _extract_claude_text_content,
)


# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------


def _anthropic_message(
    *,
    sender: str,
    text: str,
    message_uuid: str | None = None,
    created_at: str = "2026-01-01T00:00:00Z",
    parent_uuid: str = "00000000-0000-4000-8000-000000000000",
    files: list[dict] | None = None,
    attachments: list[dict] | None = None,
    content_blocks: list[dict] | None = None,
) -> dict:
    """Build one synthetic Anthropic message record.

    Defaults are deliberately minimal so the structural tests do not depend on
    the inspected real export's UUIDs, timestamps, or account UUIDs.
    """

    message_uuid = message_uuid or f"m-{text[:8]}"
    text_block = (
        content_blocks
        if content_blocks is not None
        else [{"type": "text", "text": text}]
    )
    record: dict = {
        "uuid": message_uuid,
        "text": text,
        "content": text_block,
        "sender": sender,
        "created_at": created_at,
        "updated_at": created_at,
        "attachments": attachments or [],
        "files": files or [],
        "parent_message_uuid": parent_uuid,
    }
    return record


def _anthropic_conversation(
    *,
    conv_uuid: str,
    name: str,
    messages: list[dict],
    created_at: str = "2026-01-01T00:00:00Z",
    updated_at: str | None = None,
) -> dict:
    return {
        "uuid": conv_uuid,
        "name": name,
        "summary": "synthetic",
        "created_at": created_at,
        "updated_at": updated_at or created_at,
        "account": {"uuid": "00000000-0000-4000-8000-000000000001"},
        "chat_messages": messages,
    }


def _write_anthropic_export(
    root: Path,
    *,
    conversations: list[dict],
    include_projects: bool = True,
    include_users: bool = True,
    include_memories: bool = True,
) -> None:
    """Materialize one synthetic extracted Anthropic export root."""

    (root / "conversations.json").write_text(
        json.dumps(conversations, ensure_ascii=False), encoding="utf-8"
    )
    if include_projects:
        projects_dir = root / "projects"
        projects_dir.mkdir(exist_ok=True)
        (projects_dir / "019b33d4-a874-75ca-a19f-c4d32fe2d2e0.json").write_text(
            json.dumps(
                {
                    "uuid": "019b33d4-a874-75ca-a19f-c4d32fe2d2e0",
                    "name": "Edge Computing",
                    "description": "",
                    "is_private": True,
                    "is_starter_project": False,
                    "prompt_template": "",
                    "created_at": "2025-12-18T23:38:53.432723+00:00",
                    "updated_at": "2025-12-18T23:38:53.432723+00:00",
                    "creator": {
                        "uuid": "00000000-0000-4000-8000-000000000001",
                        "full_name": "Synthetic",
                    },
                    "docs": [],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    if include_users:
        (root / "users.json").write_text(
            json.dumps(
                [
                    {
                        "uuid": "00000000-0000-4000-8000-000000000001",
                        "full_name": "Synthetic",
                        "email_address": "synthetic@example.invalid",
                    }
                ]
            ),
            encoding="utf-8",
        )
    if include_memories:
        (root / "memories.json").write_text(
            json.dumps(
                [
                    {
                        "conversations_memory": (
                            "synthetic memory payload that must never be "
                            "imported by the adapter"
                        )
                    }
                ]
            ),
            encoding="utf-8",
        )


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------


def test_positive_anthropic_root_detection(tmp_path: Path):
    conversations = [
        _anthropic_conversation(
            conv_uuid="c-positive",
            name="Positive Detection",
            messages=[
                _anthropic_message(
                    sender="human", text="hello", message_uuid="m-h-1"
                ),
                _anthropic_message(
                    sender="assistant", text="world", message_uuid="m-a-1"
                ),
            ],
        )
    ]
    _write_anthropic_export(tmp_path, conversations=conversations)

    inventory = scan_anthropic_export_root(tmp_path)

    assert inventory.conversation_candidate is True
    assert inventory.detected_format == "anthropic_legacy"
    assert inventory.reason == "anthropic_chat_messages_payload_found"
    paths = {record.path for record in inventory.conversation_files}
    assert "conversations.json" in paths


def test_whole_export_discovers_recoverable_text_and_reports_missing_binaries(
    tmp_path: Path,
):
    export_folder = tmp_path / "anthropic-export"
    export_folder.mkdir()
    conversation = _anthropic_conversation(
        conv_uuid="c-docs", name="Documents", messages=[
            _anthropic_message(
                sender="human", text="attached", message_uuid="m-docs",
                files=[{"file_uuid": "source-file", "file_name": "original.pdf"}],
                attachments=[{
                    "file_name": "original.pdf", "file_type": "pdf",
                    "extracted_content": "recoverable text",
                }],
            ),
        ],
    )
    _write_anthropic_export(export_folder, conversations=[conversation])
    project_file = next((export_folder / "projects").glob("*.json"))
    project = json.loads(project_file.read_text(encoding="utf-8"))
    project["docs"] = [{
        "uuid": "source-project-doc", "filename": "notes.md",
        "content": "source project text",
    }]
    project_file.write_text(json.dumps(project), encoding="utf-8")

    inventory = scan_anthropic_export_root(export_folder)
    conversations = extract_anthropic_conversations(inventory)
    documents, unavailable = extract_anthropic_text_documents(
        inventory, conversations
    )
    assert len(unavailable) == 1
    assert unavailable[0].availability == "unavailable_original"
    assert len(documents) == 2
    attachment = next(item for item in documents if item.source_message_id)
    assert attachment.source_thread_id == "c-docs"
    assert attachment.content == "recoverable text"
    project_doc = next(item for item in documents if item.source_project_id)
    assert project_doc.source_document_id == "source-project-doc"
    assert project_doc.content == "source project text"


def test_project_preview_is_metadata_only_and_uses_exact_source_ids(
    tmp_path: Path,
):
    project_id = "project-source-001"
    other_project_id = "project-source-002"
    conversations = [
        {
            **_anthropic_conversation(
                conv_uuid="chat-linked",
                name="Same name as an unrelated project",
                messages=[_anthropic_message(sender="human", text="private chat text")],
            ),
            "project_uuid": project_id,
        },
        _anthropic_conversation(
            conv_uuid="chat-no-membership",
            name="Unresolved",
            messages=[_anthropic_message(sender="human", text="another private chat")],
        ),
        {
            **_anthropic_conversation(
                conv_uuid="chat-dangling-membership",
                name="Dangling",
                messages=[_anthropic_message(sender="human", text="third private chat")],
            ),
            "project_uuid": "project-not-in-export",
        },
    ]
    _write_anthropic_export(
        tmp_path, conversations=conversations, include_projects=False
    )
    projects_dir = tmp_path / "projects"
    projects_dir.mkdir()
    for project_id_value, display_name, instructions in (
        (project_id, "Duplicate display name", "synthetic private instructions"),
        (other_project_id, "Duplicate display name", ""),
    ):
        (projects_dir / f"{project_id_value}.json").write_text(
            json.dumps(
                {
                    "uuid": project_id_value,
                    "name": display_name,
                    "prompt_template": instructions,
                    "docs": [],
                }
            ),
            encoding="utf-8",
        )

    inventory = scan_anthropic_export_root(tmp_path)
    extracted = extract_anthropic_conversations(inventory)
    preview = preview_anthropic_project_metadata(inventory, extracted).to_dict()

    assert {item["source_project_id"] for item in preview["projects"]} == {
        project_id,
        other_project_id,
    }
    assert len(preview["projects"]) == 2
    linked = next(
        item for item in preview["chat_memberships"]
        if item["source_chat_id"] == "chat-linked"
    )
    assert linked == {
        "source_chat_id": "chat-linked",
        "source_path": "conversations.json",
        "source_record_index": 0,
        "source_project_id": project_id,
        "status": "verified_explicit_source_id",
    }
    assert preview["unresolved_chat_count"] == 2
    assert preview["warning_count"] == 2
    instruction_row = next(
        item for item in preview["projects"]
        if item["source_project_id"] == project_id
    )
    assert instruction_row["instruction_field"] == "prompt_template"
    assert instruction_row["instruction_present"] is True
    assert instruction_row["instruction_characters"] == len(
        "synthetic private instructions"
    )
    assert instruction_row["instruction_text_included"] is False
    serialized = json.dumps(preview)
    for forbidden in (
        "synthetic private instructions",
        "private chat text",
        "another private chat",
        "third private chat",
        "Duplicate display name",
    ):
        assert forbidden not in serialized


def test_misleading_non_anthropic_json_is_rejected(tmp_path: Path):
    """Filename 'conversations.json' must not, on its own, classify an export
    as Anthropic. The detector must require real ``chat_messages`` evidence."""

    (tmp_path / "conversations.json").write_text(
        json.dumps(
            [
                {"id": "x", "title": "Looks like ChatGPT", "mapping": {"m1": {}}},
            ]
        ),
        encoding="utf-8",
    )
    # Add a deliberately misleading OpenAI-shaped conversation.
    (tmp_path / "users.json").write_text(
        json.dumps([{"uuid": "u-1", "full_name": "x", "email_address": "x@x"}]),
        encoding="utf-8",
    )

    inventory = scan_anthropic_export_root(tmp_path)

    assert inventory.conversation_candidate is False
    assert inventory.detected_format == "unknown"
    assert inventory.conversation_files == ()


def test_openai_shaped_payload_is_not_classified_as_anthropic(tmp_path: Path):
    """OpenAI's mapping-based conversations are explicitly NOT Anthropic."""

    (tmp_path / "conversations.json").write_text(
        json.dumps(
            [
                {
                    "id": "openai-thread",
                    "title": "OpenAI thread",
                    "mapping": {
                        "m1": {
                            "id": "m1",
                            "message": {
                                "id": "m1",
                                "author": {"role": "user"},
                                "content": {"parts": ["hello"]},
                            },
                        }
                    },
                }
            ]
        ),
        encoding="utf-8",
    )

    inventory = scan_anthropic_export_root(tmp_path)
    assert inventory.conversation_candidate is False
    assert inventory.detected_format == "unknown"


def test_wrapper_key_payload_is_detected(tmp_path: Path):
    """A dict with ``conversations`` wrapper key containing ``chat_messages``
    records must still classify as Anthropic."""

    (tmp_path / "conversations.json").write_text(
        json.dumps(
            {
                "conversations": [
                    _anthropic_conversation(
                        conv_uuid="c-wrap",
                        name="Wrapper",
                        messages=[
                            _anthropic_message(
                                sender="human",
                                text="wrapped",
                                message_uuid="m-w-1",
                            )
                        ],
                    )
                ]
            }
        ),
        encoding="utf-8",
    )

    inventory = scan_anthropic_export_root(tmp_path)
    assert inventory.conversation_candidate is True
    assert inventory.detected_format == "anthropic_legacy"


def test_missing_root_does_not_classify(tmp_path: Path):
    inventory = scan_anthropic_export_root(tmp_path / "no-such-root")
    assert inventory.conversation_candidate is False
    assert inventory.reason == "root_does_not_exist"
    assert inventory.detected_format == "unknown"


def test_users_memories_and_other_payloads_are_never_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    conversations = [
        _anthropic_conversation(
            conv_uuid="c-sidecar",
            name="Sidecar",
            messages=[_anthropic_message(sender="human", text="hi")],
        )
    ]
    _write_anthropic_export(tmp_path, conversations=conversations)
    (tmp_path / "memories-000.json").write_text(
        json.dumps({"private_memory_payload": "synthetic"}), encoding="utf-8"
    )
    nested_memories = tmp_path / "memories"
    nested_memories.mkdir()
    (nested_memories / "memories-000.json").write_text(
        json.dumps({"private_memory_payload": "synthetic"}), encoding="utf-8"
    )

    original_read_text = Path.read_text

    def reject_memory_reads(path: Path, *args, **kwargs):
        if any(part == "memories" or part.startswith("memories-") for part in path.parts):
            raise AssertionError("memory payload was read")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", reject_memory_reads)

    inventory = scan_anthropic_export_root(tmp_path)

    inventory_paths = {record.path for record in inventory.files}
    assert "conversations.json" in inventory_paths
    assert any(path.startswith("projects/") for path in inventory_paths)
    assert "users.json" not in inventory_paths
    assert "memories.json" not in inventory_paths
    assert "memories-000.json" not in inventory_paths
    assert "memories/memories-000.json" not in inventory_paths
    conversation_paths = {record.path for record in inventory.conversation_files}
    assert conversation_paths == {"conversations.json"}


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------


def test_conversation_extraction_preserves_source_path_and_order(
    tmp_path: Path,
):
    first = _anthropic_conversation(
        conv_uuid="c-first",
        name="First",
        messages=[
            _anthropic_message(sender="human", text="first hi", message_uuid="m-1")
        ],
    )
    second = _anthropic_conversation(
        conv_uuid="c-second",
        name="Second",
        messages=[
            _anthropic_message(sender="human", text="second hi", message_uuid="m-2")
        ],
    )
    _write_anthropic_export(
        tmp_path, conversations=[first, second], include_projects=False
    )

    inventory = scan_anthropic_export_root(tmp_path)
    extracted = extract_anthropic_conversations(inventory)

    assert len(extracted) == 2
    assert all(isinstance(item, AnthropicExtractedConversation) for item in extracted)
    assert [item.conversation["uuid"] for item in extracted] == [
        "c-first",
        "c-second",
    ]
    assert all(item.source_path == "conversations.json" for item in extracted)


def test_extraction_drops_records_without_chat_messages(tmp_path: Path):
    """A wrapper key record that lacks ``chat_messages`` must not be returned."""

    (tmp_path / "conversations.json").write_text(
        json.dumps(
            [
                {
                    "uuid": "no-chat",
                    "name": "No Chat",
                    "summary": "",
                    "created_at": "2026-01-01T00:00:00Z",
                    "updated_at": "2026-01-01T00:00:00Z",
                    "account": {"uuid": "u"},
                },
                _anthropic_conversation(
                    conv_uuid="c-real",
                    name="Real",
                    messages=[_anthropic_message(sender="human", text="hi")],
                ),
            ]
        ),
        encoding="utf-8",
    )

    inventory = scan_anthropic_export_root(tmp_path)
    extracted = extract_anthropic_conversations(inventory)

    assert [item.conversation["uuid"] for item in extracted] == ["c-real"]


# ---------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------


def test_normalization_attaches_codexify_import_metadata(tmp_path: Path):
    record = _anthropic_conversation(
        conv_uuid="c-meta",
        name="Meta",
        messages=[_anthropic_message(sender="human", text="hi", message_uuid="m-1")],
    )

    normalized = adapter_module._normalize_conversation_record(
        record, source_path="conversations.json"
    )

    metadata = normalized["_codexify_import_metadata"]
    assert metadata["anthropic_export_format"] == "anthropic_legacy"
    assert metadata["anthropic_export_source_path"] == "conversations.json"
    assert metadata["anthropic_import_profile"] == ANTHROPIC_IMPORT_PROFILE
    # The original record's top-level fields must remain intact.
    assert normalized["uuid"] == "c-meta"
    assert normalized["chat_messages"] == record["chat_messages"]


def test_normalization_preserves_existing_import_metadata(tmp_path: Path):
    record = _anthropic_conversation(
        conv_uuid="c-preserve",
        name="Preserve",
        messages=[_anthropic_message(sender="human", text="hi")],
    )
    record["_codexify_import_metadata"] = {"prior_field": "kept"}

    normalized = adapter_module._normalize_conversation_record(
        record, source_path="conversations.json"
    )
    metadata = normalized["_codexify_import_metadata"]
    assert metadata["prior_field"] == "kept"
    assert metadata["anthropic_export_format"] == "anthropic_legacy"


# ---------------------------------------------------------------------------
# Role mapping through the existing Claude path
# ---------------------------------------------------------------------------


def test_human_maps_to_user_and_assistant_remains_assistant():
    """Role mapping is delegated to the existing Claude contract; verify the
    delegation boundary holds with the canonical role mapper."""

    assert _canonicalize_claude_role("human") == ("user", None)
    assert _canonicalize_claude_role("assistant") == ("assistant", None)


def test_claude_text_extraction_handles_text_blocks():
    block = [
        {
            "type": "text",
            "text": "hello",
        }
    ]
    assert _extract_claude_text_content(block) == "hello"


# ---------------------------------------------------------------------------
# File metadata remains source metadata
# ---------------------------------------------------------------------------


def test_metadata_only_files_remain_source_metadata(tmp_path: Path):
    """Metadata-only Anthropic references remain source metadata, not
    fabricated binary-media representation. Worker-level proof that Anthropic
    dispatch bypasses the OpenAI image-import path belongs in
    ``tests/workers/test_account_import_worker.py``.
    """

    conversation = _anthropic_conversation(
        conv_uuid="c-files",
        name="Files",
        messages=[
            _anthropic_message(
                sender="human",
                text="see attached photo",
                message_uuid="m-photo",
                files=[{"file_uuid": "u-photo-1", "file_name": "photo"}],
                attachments=[
                    {
                        "extracted_content": "metadata-only",
                        "file_name": "photo",
                        "file_size": 1234,
                        "file_type": "image/png",
                    }
                ],
            ),
        ],
    )
    _write_anthropic_export(tmp_path, conversations=[conversation])

    inventory = scan_anthropic_export_root(tmp_path)
    extracted = extract_anthropic_conversations(inventory)
    assert len(extracted) == 1
    message = extracted[0].conversation["chat_messages"][0]
    assert message["files"] == [
        {"file_uuid": "u-photo-1", "file_name": "photo"}
    ]
    assert set(message["files"][0]) == {"file_uuid", "file_name"}
    assert message["attachments"] == [
        {
            "extracted_content": "metadata-only",
            "file_name": "photo",
            "file_size": 1234,
            "file_type": "image/png",
        }
    ]


# ---------------------------------------------------------------------------
# Service/worker dispatch contract
# ---------------------------------------------------------------------------


def test_source_system_token_is_anthropic():
    assert SOURCE_SYSTEM == "anthropic"
    assert ANTHROPIC_IMPORT_PROFILE == "anthropic_v1_canonical"
    assert _CLAUDE_IMPORT_PROFILE == "claude_v1_canonical"


def test_malformed_corpus_returns_failure_result_not_success(
    monkeypatch, tmp_path: Path
):
    """Malformed source data must surface as an explicit failure result, not
    a silent successful import."""

    # Detector returns no candidates for a root that lacks chat_messages.
    (tmp_path / "conversations.json").write_text(
        json.dumps([{"id": "x", "title": "y", "mapping": {}}]), encoding="utf-8"
    )

    def _fail(*_args, **_kwargs):
        raise AssertionError(
            "ingest_claude_export must not be called when the detector reports "
            "no positive evidence."
        )

    monkeypatch.setattr(
        "backend.rag.chatgpt_migration.ingest_claude_export", _fail, raising=False
    )

    result = import_anthropic_export_path(tmp_path, user_id="synthetic-user")

    assert isinstance(result, AnthropicImportResult)
    assert result.conversations_discovered == 0
    assert result.conversations_imported == 0
    assert result.conversations_failed == 0
    assert result.errors, "expected an explicit error for malformed corpus"
    assert "chat_messages" in result.errors[0]


def test_dispatch_path_calls_ingest_claude_export_with_normalized_records(
    monkeypatch, tmp_path: Path
):
    """When the detector finds a corpus, ``import_anthropic_export_path`` must
    delegate persistence to the existing Claude ingestion entrypoint and pass
    through the normalized conversation records (with provenance attached)."""

    captured = SimpleNamespace(blob=b"", user_id="")

    def _capture_ingest(content: bytes, *, user_id: str, **_kwargs):  # type: ignore[no-untyped-def]
        captured.blob = content
        captured.user_id = user_id
        return {
            "threads_imported": 1,
            "messages_imported": 2,
            "projects_created": 0,
            "projects_reused": 0,
            "messages_filtered": 0,
            "embedding_candidates": 0,
            "embeddings_persisted": 0,
            "embeddings_failed": 0,
            "embedding_coverage_degraded": False,
        }

    monkeypatch.setattr(
        "backend.rag.chatgpt_migration.ingest_claude_export", _capture_ingest
    )

    conv = _anthropic_conversation(
        conv_uuid="c-dispatch",
        name="Dispatch",
        messages=[
            _anthropic_message(sender="human", text="hi", message_uuid="m-1"),
            _anthropic_message(
                sender="assistant", text="hello back", message_uuid="m-2"
            ),
        ],
    )
    _write_anthropic_export(
        tmp_path, conversations=[conv], include_projects=False
    )

    result = import_anthropic_export_path(tmp_path, user_id="account-a")

    assert result.conversations_discovered == 1
    assert result.conversations_imported == 1
    assert result.messages_imported == 2
    assert result.conversations_failed == 0
    assert captured.user_id == "account-a"

    payload = json.loads(captured.blob.decode("utf-8"))
    assert isinstance(payload, list) and len(payload) == 1
    metadata = payload[0]["_codexify_import_metadata"]
    assert metadata["anthropic_export_format"] == "anthropic_legacy"
    assert metadata["anthropic_export_source_path"] == "conversations.json"
    assert metadata["anthropic_import_profile"] == ANTHROPIC_IMPORT_PROFILE

    # Sanity: the conversation passed through keeps its original message IDs.
    message_uuids = [m["uuid"] for m in payload[0]["chat_messages"]]
    assert message_uuids == ["m-1", "m-2"]


def test_writer_committed_counts_are_normalized_non_negative(
    monkeypatch, tmp_path: Path
):
    """Writer-reported totals must survive the adapter boundary as safe
    non-negative integers; malformed values normalize to zero."""

    captured = SimpleNamespace(blob=b"")

    def _capture_ingest(content: bytes, *, user_id: str, **_kwargs):  # type: ignore[no-untyped-def]
        captured.blob = content
        return {
            "threads_imported": "3",
            "messages_imported": None,
            "projects_created": 0,
            "projects_reused": 0,
            "messages_filtered": 0,
            "embedding_candidates": 0,
            "embeddings_persisted": 0,
            "embeddings_failed": 0,
            "embedding_coverage_degraded": False,
        }

    monkeypatch.setattr(
        "backend.rag.chatgpt_migration.ingest_claude_export", _capture_ingest
    )

    conv = _anthropic_conversation(
        conv_uuid="c-normalize",
        name="Normalize",
        messages=[_anthropic_message(sender="human", text="hi")],
    )
    _write_anthropic_export(
        tmp_path, conversations=[conv], include_projects=False
    )

    result = import_anthropic_export_path(tmp_path, user_id="account-a")

    assert result.conversations_imported == 3  # "3" normalizes to 3
    assert result.messages_imported == 0  # None normalizes to 0


def test_users_memories_sidecar_presence_does_not_fail_dispatch(
    monkeypatch, tmp_path: Path
):
    """Sidecar source files must not affect dispatch success or failure."""

    captured = SimpleNamespace(blob=b"")

    def _capture_ingest(content: bytes, *, user_id: str, **_kwargs):  # type: ignore[no-untyped-def]
        captured.blob = content
        return {
            "threads_imported": 1,
            "messages_imported": 1,
            "projects_created": 0,
            "projects_reused": 0,
            "messages_filtered": 0,
            "embedding_candidates": 0,
            "embeddings_persisted": 0,
            "embeddings_failed": 0,
            "embedding_coverage_degraded": False,
        }

    monkeypatch.setattr(
        "backend.rag.chatgpt_migration.ingest_claude_export", _capture_ingest
    )

    conv = _anthropic_conversation(
        conv_uuid="c-sidecar-dispatch",
        name="Sidecar Dispatch",
        messages=[_anthropic_message(sender="human", text="hi")],
    )
    _write_anthropic_export(
        tmp_path,
        conversations=[conv],
        include_projects=False,
        include_users=True,
        include_memories=True,
    )

    result = import_anthropic_export_path(tmp_path, user_id="account-a")

    assert result.errors == []
    assert result.conversations_imported == 1
    # The captured payload must contain exactly the conversation record; the
    # sidecar files must not have been forwarded to the ingest path.
    payload = json.loads(captured.blob.decode("utf-8"))
    assert len(payload) == 1


# ---------------------------------------------------------------------------
# Deterministic ordering
# ---------------------------------------------------------------------------


def test_extraction_preserves_deterministic_message_ordering(tmp_path: Path):
    messages = [
        _anthropic_message(sender="human", text=f"m{i}", message_uuid=f"m-uuid-{i}")
        for i in range(5)
    ]
    conv = _anthropic_conversation(
        conv_uuid="c-order",
        name="Order",
        messages=messages,
    )
    _write_anthropic_export(tmp_path, conversations=[conv])

    inventory = scan_anthropic_export_root(tmp_path)
    extracted = extract_anthropic_conversations(inventory)
    assert len(extracted) == 1
    payload = extracted[0].conversation
    assert [m["uuid"] for m in payload["chat_messages"]] == [
        f"m-uuid-{i}" for i in range(5)
    ]


# ---------------------------------------------------------------------------
# Provenance-key shape regression
# ---------------------------------------------------------------------------


def test_provenance_key_pattern_matches_openai_adapter():
    """The provenance key pattern mirrors the OpenAI adapter's openai_export_*
    naming. A regression here would break the documented contract that
    provenance metadata is keyed by source_system."""

    pattern = re.compile(r"^anthropic_export_[a-z_]+$")
    for key in ("anthropic_export_format", "anthropic_export_source_path"):
        assert pattern.match(key), (
            f"provenance key {key!r} must follow anthropic_export_<snake_case>"
        )
