"""File and identity boundaries of the verification-only OpenAI reader."""

import json
import time
from types import SimpleNamespace

import pytest

from backend.rag import chatgpt_migration as migration
from backend.rag.openai_export_adapter import AmbiguousOpenAIIdentity
from guardian.core import retrospective_import_verification as verifier
from guardian.core.import_materialization_binding import _VerificationArchive
from guardian.core.imported_message_provenance import content_digest
from guardian.services.openai_account_import import AccountImportLimits
from tests.migration.test_imported_message_origin_custody_postgres import record


def inspect(tmp_path, payload, node="m1"):
    root = tmp_path / "staged"
    root.mkdir()
    path = root / "records.dat"
    path.write_bytes(payload)
    entries = [
        {
            "path": path.name,
            "size": len(payload),
            "sha256": content_digest(payload.decode()),
        }
    ]
    context = _VerificationArchive(entries, root, lambda: None)
    row = {
        "conversation_id": "historic",
        "meta": {"source_message_id": node, "imported_at": "2020-01-01T00:00:00+00:00"},
    }
    try:
        return verifier._inspect_archive(
            root,
            context,
            SimpleNamespace(limits=AccountImportLimits()),
            tmp_path,
            row,
            time.monotonic() + 60,
        )
    finally:
        context.close()


@pytest.mark.parametrize(
    "payload",
    [
        b'{"id":"historic","mapping":{"m1":{},"m1":{}}}',
        b'{"id":"historic","messages":[{"id":"m1","role":"user","content":"first"},{"id":"m1","role":"user","content":"second"}]}',
        b'{"conversation_id":"historic","id":"m1","role":"user","content":"first"}\n{"conversation_id":"historic","id":"m1","role":"user","content":"second"}',
        b'{"id":"historic","conversation_id":"different","mapping":{}}',
        b'{"id":"historic","mapping":{},"conversations":[{"id":"historic","mapping":{}}]}',
    ],
)
def test_detect_ambiguity_before_adapter_collapses_records(tmp_path, payload):
    with pytest.raises(AmbiguousOpenAIIdentity):
        inspect(tmp_path, payload)


def test_no_personal_fact_extraction_even_for_filtered_context(tmp_path, monkeypatch):
    item = record("historic")
    item["mapping"]["m2"]["message"]["content"] = {
        "content_type": "model_editable_context",
        "parts": ["synthetic context"],
    }

    def forbidden(*args):
        pytest.fail("filtered context reached candidate extraction")

    monkeypatch.setattr(
        migration, "extract_personal_fact_candidates_third_person", forbidden
    )
    assert inspect(tmp_path, json.dumps([item]).encode())["source_message_id"] == "m1"


@pytest.mark.parametrize("basis", ["message", "conversation", "acquisition"])
def test_source_time_and_basis_survive_normalization(tmp_path, basis):
    item = record("historic")
    if basis != "message":
        item["mapping"]["m1"]["message"].pop("create_time")
    if basis == "acquisition":
        item.pop("create_time")
        item.pop("update_time")
    selected = inspect(tmp_path, json.dumps(item).encode())
    assert selected["source_time_basis"] == basis
    if basis == "acquisition":
        assert selected["source_created_at"].isoformat() == "2020-01-01T00:00:00+00:00"


def test_sharded_message_record_with_original_identity(tmp_path):
    selected = inspect(
        tmp_path,
        b'{"conversation_id":"historic","id":"m1","role":"user","content":"synthetic"}',
    )
    assert selected["mapping_node_record_id"] == "m1"


def test_partial_traversal_after_target_is_not_a_match(tmp_path):
    payload = json.dumps(record("historic")) + "\n" + ('{"other":true}\n' * 25) + "{"
    with pytest.raises(ValueError):
        inspect(tmp_path, payload.encode())


def test_synthesis_does_not_invent_an_attributed_role(tmp_path):
    from backend.rag.openai_export_adapter import UnsupportedOpenAIRecord

    with pytest.raises(UnsupportedOpenAIRecord):
        inspect(
            tmp_path,
            b'{"id":"historic","messages":[{"id":"m1","content":"synthetic"}]}',
        )


def test_conflicting_role_aliases_fail_before_synthesis(tmp_path):
    with pytest.raises(AmbiguousOpenAIIdentity):
        inspect(
            tmp_path,
            b'{"id":"historic","messages":[{"id":"m1","role":"assistant","author":{"role":"user"},"content":"synthetic"}]}',
        )


def test_shared_original_message_alias_on_a_different_node_is_ambiguous(tmp_path):
    item = record("historic")
    item["mapping"]["m2"]["message"]["id"] = "m1"
    with pytest.raises(verifier._Stop) as refused:
        inspect(tmp_path, json.dumps(item).encode())
    assert refused.value.result.reason == "ambiguous_node"


@pytest.mark.parametrize(
    "payload",
    [
        b'{"conversation_id":"historic","mapping":{},"message":{"id":"m1"}}',
        b'{"id":"historic","mapping":{},"conversations":{"id":"historic","mapping":{}}}',
        b'{"id":"historic","messages":[]}',
    ],
)
def test_overlapping_and_unreadable_record_containers(tmp_path, payload):
    with pytest.raises((ValueError, AmbiguousOpenAIIdentity)):
        inspect(tmp_path, payload)


def test_supplied_conversation_time_cannot_upgrade_an_uncertain_legacy_time():
    from datetime import datetime, timezone

    acquired = datetime.now(timezone.utc)
    row = {"meta": {}, "raw_time": None}
    record = {"source_time_basis": "conversation", "source_created_at": acquired}
    assert (
        verifier._historical_basis(row, record, acquired)
        == "acquisition_or_conversation"
    )
    row["meta"]["source_created_at_inferred"] = True
    with pytest.raises(verifier._Stop):
        verifier._historical_basis(row, record, acquired)


def test_invisible_synthesized_message_cannot_be_attributed(tmp_path):
    from backend.rag.openai_export_adapter import UnsupportedOpenAIRecord

    with pytest.raises(UnsupportedOpenAIRecord):
        inspect(
            tmp_path,
            b'{"conversation_id":"historic","id":"m1","role":"user","content":"synthetic","metadata":{"is_visually_hidden_from_conversation":true}}',
        )


@pytest.mark.parametrize(
    "payload",
    [
        b'{"id":"historic","chat_id":"other","mapping":{}}',
        b'{"id":"historic","messages":[{"id":"m1","conversation_id":"other","role":"user","content":"x"}]}',
        b'{"id":"historic","messages":[{"message":{"id":"m1","thread_id":"other","role":"user","content":"x"}}]}',
        b'{"conversation_id":"other","mapping":{"m1":{"message":{"id":"m1","chat_id":"historic","role":"user","content":"x"}}}}',
    ],
)
def test_child_source_scope_must_agree_before_selection(tmp_path, payload):
    with pytest.raises(AmbiguousOpenAIIdentity):
        inspect(tmp_path, payload)


def test_nested_null_does_not_change_explicit_outer_attribution(tmp_path):
    from backend.rag.openai_export_adapter import UnsupportedOpenAIRecord

    with pytest.raises(UnsupportedOpenAIRecord):
        inspect(
            tmp_path,
            b'{"id":"historic","messages":[{"role":"assistant","message":{"id":"m1","role":null,"content":"x"}}]}',
        )
