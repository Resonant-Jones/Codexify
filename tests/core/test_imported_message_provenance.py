"""Shape, native exclusion, and import authenticity boundaries."""

from datetime import datetime, timezone

import pytest

from guardian.core.imported_message_provenance import (
    IMPORTED_ORIGIN_KEY,
    OPENAI_NORMALIZATION_PROFILE,
    OPENAI_SAVED_SOURCE_CUSTODY,
    build_openai_origin_assertion,
    coherent_openai_message,
    content_digest,
    parse_imported_origin_assertion,
)
from guardian.core.message_origin_classification import classify_message_origin

ACCOUNT_SOURCE = "9b61aa7c-4f7e-4659-a576-5b99ef513ea5"
NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)


def normalized(**changes):
    return {
        "source_thread_id": "provider-conversation",
        "source_message_id": "mapping-2",
        "mapping_node_record_id": "mapping-2",
        "role": "assistant",
        "raw_role": "assistant",
        "source_created_at": NOW,
        "source_time_basis": "message",
        "content_type": "text",
        "content": "original normalized café\r\n",
        **changes,
    }


def assertion(record=None):
    return build_openai_origin_assertion(
        record or normalized(),
        source_id=ACCOUNT_SOURCE,
        conversation_id="provider-conversation",
        acquired_at=NOW,
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"source_message_id": "", "mapping_node_record_id": ""},
        {
            "source_message_id": "codexify-openai-unresolved-x",
            "mapping_node_record_id": "codexify-openai-unresolved-x",
        },
        {"mapping_node_record_id": "contradictory"},
        {"role": "assistant", "raw_role": "tool"},
        {"role": "system", "raw_role": "system"},
        {"content_type": "execution_output"},
        {"source_is_internal": True},
        {"source_time_basis": "fabricated"},
    ],
)
def test_unsupported_normalized_record_proves_nothing(changes):
    assert assertion(normalized(**changes)) is None


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("provider", "anthropic"),
        ("version", True),
        ("version", 2),
        ("source_id", "synthetic"),
        ("external_id", " control "),
        ("role", "user"),
        ("identifier_kind", "other"),
        ("acquired_at", "2026-11-30"),
        ("content_sha256", "A" * 64),
    ],
)
def test_incomplete_and_forged_shapes_are_rejected(key, value):
    assert (
        parse_imported_origin_assertion({**assertion().as_metadata(), key: value})
        is None
    )


def test_origin_classification_does_not_confer_import_authority():
    proof = assertion()
    metadata = {
        IMPORTED_ORIGIN_KEY: proof.as_metadata(),
        "origin": "chatgpt_import",
        "source_thread_id": proof.conversation_id,
        "source_message_id": proof.external_id,
        "source_created_at": proof.source_at,
        "imported_at": proof.acquired_at,
        "raw_role": proof.source_role,
        "content_type": "text",
        "canonical_filter_profile": OPENAI_NORMALIZATION_PROFILE,
    }
    assert coherent_openai_message(metadata, proof, "assistant")
    assert proof.content_sha256 == content_digest(normalized()["content"])
    witness = OPENAI_SAVED_SOURCE_CUSTODY
    assert classify_message_origin(metadata, role="assistant").label == "imported"
    assert (
        classify_message_origin(
            metadata, role="assistant", imported_origin_custody=witness
        ).label
        == "imported"
    )
    assert (
        classify_message_origin(
            metadata, role="assistant", trusted_native_witness=True
        ).label
        == "conflicting"
    )
    assert (
        classify_message_origin(
            {**metadata, IMPORTED_ORIGIN_KEY: {}}, role="assistant"
        ).label
        == "unknown"
    )
    assert (
        classify_message_origin(
            {}, role="assistant", imported_origin_custody=witness
        ).label
        == "unknown"
    )
