"""Focused checks for the import worker's execution-local evidence."""

import hashlib

import pytest

from guardian.core.import_materialization_binding import (
    ImportMaterializationError,
    _ImportMaterialization,
)


@pytest.fixture
def materialized_file(tmp_path):
    path = tmp_path / "conversations.json"
    body = b'{"content":"verified synthetic input"}'
    path.write_bytes(body)
    binding = _ImportMaterialization(
        {
            "job_id": "synthetic-job",
            "user_id": "synthetic-account",
            "openai_import_source_id": "synthetic-source",
            "staging_locator": "synthetic-locator",
            "staged_manifest": [
                {
                    "path": path.name,
                    "size": len(body),
                    "sha256": hashlib.sha256(body).hexdigest(),
                }
            ],
        },
        tmp_path,
    )
    try:
        yield binding, path, body
    finally:
        binding.close()


def test_parser_reads_verified_snapshot_even_if_original_changes(materialized_file):
    binding, path, body = materialized_file
    with binding.open_verified(path) as checked:
        path.write_bytes(b"replacement synthetic bytes")
        assert checked.read() == body
    with (
        pytest.raises(
            ImportMaterializationError, match="size conflicts|integrity conflicts"
        ),
        binding.open_verified(path),
    ):
        pytest.fail("unverified input reached the parser")


def test_only_manifest_files_and_canonical_paths_are_eligible(materialized_file):
    binding, path, body = materialized_file
    assert binding.files(path.parent) == [path]
    appended = path.with_name("other.json")
    appended.write_bytes(body)
    with pytest.raises(ImportMaterializationError, match="file set conflicts"):
        binding.files(path.parent)
    with (
        pytest.raises(ImportMaterializationError, match="outside its materialization"),
        binding.open_verified(appended),
    ):
        pytest.fail("unlisted input reached the parser")
    appended.unlink()
    path.rename(path.with_suffix(".original"))
    path.symlink_to(path.with_suffix(".original"))
    with (
        pytest.raises(ImportMaterializationError, match="outside its materialization"),
        binding.open_verified(path),
    ):
        pytest.fail("aliased input reached the parser")
