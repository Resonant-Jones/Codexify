"""Source-independent values for offline normalization, prior to Guardian admission.

Document references are scoped to one capture's source namespace. They are
source identities, never local document IDs, access grants or storage handles.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Paths use individual keys and indices, so names containing dots or slashes
# remain unambiguous. Transport page boundaries do not enter these paths.
Path = tuple[str | int, ...]


@dataclass(frozen=True)
class Finding:
    path: Path
    reason: str


@dataclass(frozen=True)
class PreservedField:
    path: Path
    value: Any  # Inert, credential-filtered source JSON.


@dataclass
class SourceEvidence:
    provider: str
    namespace: str
    acquired_at: str
    normalization_version: int
    preserved: list[PreservedField] = field(default_factory=list)
    unavailable: list[Finding] = field(default_factory=list)
    unsupported: list[Finding] = field(default_factory=list)
    excluded: list[Finding] = field(default_factory=list)


@dataclass(frozen=True)
class DocumentRef:
    source_id: str


@dataclass(frozen=True)
class TextRun:
    text: str | None
    marks: tuple[str, ...]
    href: str | None = None
    target: DocumentRef | None = None


@dataclass(frozen=True)
class AssetOccurrence:
    filename: str | None
    caption: list[TextRun] | None


@dataclass(frozen=True)
class Choice:
    key: str | None
    label: str | None


@dataclass(frozen=True)
class DateRange:
    start: str | None
    end: str | None
    timezone: str | None


@dataclass
class Block:
    # A missing source key leaves the path as the snapshot-local identity.
    source_id: str | None
    path: Path
    kind: str
    runs: list[TextRun] | None = None
    attributes: dict[str, Any] = field(default_factory=dict)
    target: DocumentRef | None = None
    asset: AssetOccurrence | None = None
    children: list[Block] | None = None
    cells: list[list[TextRun]] | None = None


@dataclass(frozen=True)
class PropertyDefinition:
    key: str
    name: str
    kind: str
    options: tuple[Choice, ...] | None = None


@dataclass(frozen=True)
class Cell:
    kind: str
    value: (
        str
        | int
        | float
        | bool
        | None
        | DateRange
        | Choice
        | Cell
        | list[TextRun]
        | list[Choice]
        | list[AssetOccurrence]
        | list[DocumentRef | None]
    )


@dataclass
class TableSchema:
    source_id: str
    properties: list[PropertyDefinition]
    # Query order as observed. None means membership was not acquired.
    records: list[DocumentRef] | None


@dataclass
class Document:
    source_id: str
    kind: str
    title: list[TextRun] | None
    body: list[Block] | None
    # Records are page documents with property values. Membership belongs to
    # the table schema and always references this same document.
    values: dict[str, Cell] = field(default_factory=dict)
    schemas: list[TableSchema] = field(default_factory=list)


@dataclass
class NormalizedContent:
    documents: dict[str, Document]
    evidence: SourceEvidence
    format_version: int = 1
