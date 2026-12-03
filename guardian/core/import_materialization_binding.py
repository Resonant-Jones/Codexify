"""Execution-local evidence for a verified, selected OpenAI import."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import stat
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any, BinaryIO


class ImportMaterializationError(RuntimeError):
    """The selected import could not establish materialization lineage."""


@dataclass(frozen=True)
class _VerifiedInput:
    size: int
    sha256: str


def _encode(*fields: Any) -> bytes:
    def encode_timestamp(value: datetime) -> str:
        return value.isoformat()

    return json.dumps(
        fields,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        default=encode_timestamp,
    ).encode("ascii")


class _VerifiedConversation(dict):
    """The envelope stays out of the archive payload and ordinary metadata."""

    def __init__(self, ordinal: int, payload: str, tag: bytes):
        super().__init__(json.loads(payload))
        self._envelope = (ordinal, payload, tag)


class _CheckedArchive:
    """File and scratch integrity shared by import and verification readers."""

    def __init__(self, manifest: list[dict[str, Any]], root: Path):
        self.root = root
        self._files = {
            root / item["path"]: _VerifiedInput(int(item["size"]), item["sha256"])
            for item in manifest
        }
        self.__key: bytes | None = secrets.token_bytes(32)

    def close(self) -> None:
        self.__key = None

    @property
    def _closed(self) -> bool:
        return self.__key is None

    def check_progress(self) -> None:
        """Creation uses the worker lifecycle. Verification also has a read deadline."""

    def files(self, root: Path) -> list[Path]:
        actual = {
            path for path in root.rglob("*") if path.is_symlink() or not path.is_dir()
        }
        if root != self.root or actual != self._files.keys():
            raise ImportMaterializationError(
                "OpenAI materialization file set conflicts"
            )
        return sorted(self._files)

    @contextmanager
    def open_verified(self, path: Path) -> Iterator[BinaryIO]:
        """Spool bounded chunks to an anonymous file and parse that same handle."""
        expected = self._files.get(path)
        if self.__key is None or expected is None or path.resolve() != path:
            raise ImportMaterializationError(
                "OpenAI parser input is outside its materialization"
            )
        digest = hashlib.sha256()
        size = 0
        try:
            directory_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
            with ExitStack() as directories:
                parent = os.open(self.root, directory_flags)
                directories.callback(os.close, parent)
                for part in path.relative_to(self.root).parts[:-1]:
                    parent = os.open(part, directory_flags, dir_fd=parent)
                    directories.callback(os.close, parent)
                fd = os.open(
                    path.name,
                    os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                    dir_fd=parent,
                )
        except OSError as exc:
            raise ImportMaterializationError(
                "OpenAI parser input is unavailable"
            ) from exc
        with os.fdopen(fd, "rb") as source, TemporaryFile("w+b") as checked:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise ImportMaterializationError(
                    "OpenAI parser input is not a regular file"
                )
            while chunk := source.read(1024 * 1024):
                self.check_progress()
                size += len(chunk)
                if size > expected.size:
                    raise ImportMaterializationError(
                        "OpenAI parser input size conflicts"
                    )
                digest.update(chunk)
                checked.write(chunk)
            if size != expected.size or not hmac.compare_digest(
                digest.hexdigest(), expected.sha256
            ):
                raise ImportMaterializationError(
                    "OpenAI parser input integrity conflicts"
                )
            checked.seek(0)
            yield checked

    def _use_extracted_members(
        self, root: Path, members: dict[Path, _VerifiedInput]
    ) -> None:
        """Called by the safe extractor after consuming the verified ZIP handle."""
        self.root = root
        self._files = members

    def _tag(self, boundary: str, *fields: Any) -> bytes:
        if self.__key is None:
            raise ImportMaterializationError("OpenAI materialization has ended")
        return hmac.digest(self.__key, _encode(boundary, *fields), "sha256")

    def _check(self, tag: bytes, boundary: str, *fields: Any) -> None:
        if not isinstance(tag, bytes) or not hmac.compare_digest(
            tag, self._tag(boundary, *fields)
        ):
            raise ImportMaterializationError(
                "OpenAI materialization record integrity conflicts"
            )


class _VerificationArchive(_CheckedArchive):
    """Private comparison reader. This type has no creation or job authority."""

    def __init__(
        self,
        manifest: list[dict[str, Any]],
        root: Path,
        check_deadline: Callable[[], None],
    ):
        super().__init__(manifest, root)
        self._check_deadline = check_deadline

    def check_progress(self) -> None:
        self._check_deadline()


class _ImportMaterialization(_CheckedArchive):
    """Execution-local normalized-record authority for the admitted import."""

    def __init__(self, snapshot: dict[str, Any], root: Path):
        self._scope = (
            snapshot["job_id"],
            snapshot["user_id"],
            snapshot["openai_import_source_id"],
        )
        self.staging_locator = snapshot["staging_locator"]
        self.manifest = json.dumps(snapshot["staged_manifest"], sort_keys=True)
        super().__init__(snapshot["staged_manifest"], root)

    def require_scope(
        self, job_id: str | None, account_id: str, source_id: str | None
    ) -> None:
        if self._closed or (job_id, account_id, source_id) != self._scope:
            raise ImportMaterializationError("OpenAI materialization scope conflicts")

    def _verified_conversation(
        self, ordinal: int, payload: str, tag: bytes
    ) -> _VerifiedConversation:
        self._check(tag, "conversation", ordinal, payload)
        return _VerifiedConversation(ordinal, payload, tag)

    def _read_conversation(self, conversation: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(conversation, _VerifiedConversation):
            raise ImportMaterializationError(
                "OpenAI conversation has no materialization evidence"
            )
        ordinal, payload, tag = conversation._envelope
        canonical = self._verified_conversation(ordinal, payload, tag)
        if _encode(canonical) != _encode(conversation):
            raise ImportMaterializationError("OpenAI materialized conversation changed")
        return canonical

    def _check_message(
        self, tag: bytes, conversation_id: str, profile: str, record: dict[str, Any]
    ) -> None:
        self._check(tag, "normalized-message", conversation_id, profile, record)
