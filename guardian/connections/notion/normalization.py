"""Pure translation of acquired Notion objects. Never calls the live reader.

`objects` contains detail responses for selected pages, databases and data
sources. `children` and `records` map a parent ID to ordered API list responses
(block children and data-source query respectively). Each list response carries
`results` and `has_more`. The caller supplies the source namespace and capture
time. No clock, cursor, storage identity or provider credential is needed.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from guardian.services.structured_content import (
    AssetOccurrence,
    Block,
    Cell,
    Choice,
    DateRange,
    Document,
    DocumentRef,
    Finding,
    NormalizedContent,
    Path,
    PreservedField,
    PropertyDefinition,
    SourceEvidence,
    TableSchema,
    TextRun,
)

JsonObject = dict[str, Any]
Pages = Mapping[str, Sequence[JsonObject]]
_MISSING = object()
_PRIVATE_KEY = re.compile(
    r"token|password|credential|authorization|secret|signature|cookie|"
    r"api[_-]?key|private[_-]?key|^headers?$|^sig$|^x-amz-|^x-goog-",
    re.I,
)
_BLOCKS = {
    "paragraph": "paragraph",
    "heading_1": "heading",
    "heading_2": "heading",
    "heading_3": "heading",
    "bulleted_list_item": "bullet_item",
    "numbered_list_item": "numbered_item",
    "to_do": "check_item",
    "toggle": "toggle",
    "callout": "callout",
    "code": "code",
    "child_page": "child_document",
    "child_database": "child_document",
    "link_to_page": "document_link",
    "table": "inline_table",
    "table_row": "table_row",
    "image": "image",
    "file": "file",
}
_TYPES = {
    "title": "title",
    "rich_text": "text",
    "number": "number",
    "checkbox": "boolean",
    "url": "url",
    "formula": "computed",
    "rollup": "aggregate",
    "relation": "references",
    "date": "date_range",
    "select": "choice",
    "multi_select": "choices",
    "status": "choice",
    "email": "email",
    "phone_number": "phone",
    "files": "files",
}
_MARKS = ("bold", "italic", "strikethrough", "underline", "code")


def _id(obj: JsonObject) -> str:
    key = obj.get("id")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("A source identity is required")
    return key


def _secret_url(value: str) -> bool:
    if "://" not in value:
        return False
    try:
        url = urlsplit(value)
        return bool(
            url.username
            or url.password
            or any(
                _PRIVATE_KEY.search(key)
                for segment in (url.query, url.fragment)
                for key, _ in parse_qsl(segment, keep_blank_values=True)
            )
        )
    except ValueError:
        return True


class _Mapper:
    def __init__(self, namespace: str, acquired_at: str):
        self.evidence = SourceEvidence("notion", namespace, acquired_at, 1)
        self.visited_children: set[str] = set()
        self.references: list[tuple[Path, DocumentRef]] = []

    def gap(self, path: Path, reason: str) -> None:
        self.evidence.unavailable.append(Finding(path, reason))

    def clean(self, value: Any, path: Path) -> Any:
        """Copy JSON before translating it. Exclusions never retain the value."""
        if isinstance(value, dict):
            result = {}
            for key, child in value.items():
                child_path = (*path, key)
                # Property labels are user data, including labels like "Token".
                named_property = (
                    len(path) == 3 and path[0] == "objects" and path[-1] == "properties"
                )
                hosted_url = key == "url" and path[-1:] == ("file",)
                if (not named_property and _PRIVATE_KEY.search(key)) or hosted_url:
                    self.evidence.excluded.append(
                        Finding(
                            child_path, "Credential field or temporary asset locator"
                        )
                    )
                else:
                    cleaned = self.clean(child, child_path)
                    if cleaned is not _MISSING:
                        result[key] = cleaned
            return result
        if isinstance(value, list):
            # Keep list positions even when a sensitive locator is excluded.
            result = []
            for index, item in enumerate(value):
                cleaned = self.clean(item, (*path, index))
                result.append(None if cleaned is _MISSING else cleaned)
            return result
        if isinstance(value, str) and _secret_url(value):
            self.evidence.excluded.append(Finding(path, "Credential-bearing locator"))
            return _MISSING
        return value

    def preserve(self, path: Path, value: Any) -> None:
        self.evidence.preserved.append(PreservedField(path, value))

    def remainder(self, path: Path, fields: JsonObject) -> None:
        for key, value in fields.items():
            self.preserve((*path, key), value)

    def ref(self, value: Any, path: Path) -> DocumentRef | None:
        if not isinstance(value, str) or not value.strip():
            self.gap(path, "Document target identity unavailable")
            return None
        target = DocumentRef(value)
        self.references.append((path, target))
        return target

    def runs(self, source: list, path: Path) -> list[TextRun]:
        runs = []
        for index, item in enumerate(source):
            here = (*path, index)
            raw = dict(item)
            kind = raw.pop("type", None)
            plain = raw.pop("plain_text", None)
            href = raw.pop("href", None)
            annotations = dict(raw.pop("annotations", {}))
            marks = tuple(mark for mark in _MARKS if annotations.pop(mark, False))
            self.remainder((*here, "annotations"), annotations)
            target = None
            if kind == "text":
                payload = dict(raw.pop("text", {}))
                content = payload.pop("content", None)
                if content is not None:
                    if plain is not None and plain != content:
                        self.preserve((*here, "plain_text"), plain)
                    plain = content
                link = payload.pop("link", None)
                if link is not None:
                    link = dict(link)
                    url = link.pop("url", None)
                    if href is None:
                        href = url
                    elif href != url:
                        self.preserve((*here, "text", "link", "url"), url)
                    self.remainder((*here, "text", "link"), link)
                self.remainder((*here, "text"), payload)
            elif kind == "mention":
                mention = raw.get("mention", {})
                typ = mention.get("type")
                if typ in ("page", "database"):
                    target = self.ref(
                        mention.get(typ, {}).get("id"), (*here, "mention", typ, "id")
                    )
            elif kind is not None:
                self.preserve((*here, "type"), kind)
            if plain is None:
                self.gap(here, "Display text unavailable")
            self.remainder(here, raw)
            runs.append(TextRun(plain, marks, href, target))
        return runs

    def listing(self, batches: Pages, key: str, path: Path) -> list | None:
        pages = batches.get(key)
        if not pages:
            self.gap(path, "Listing was not acquired")
            return None
        items = []
        for index, page in enumerate(pages):
            if (
                not isinstance(page.get("results"), list)
                or type(page.get("has_more")) is not bool
            ):
                raise ValueError("Invalid acquired list response")
            if not page["has_more"] and index + 1 < len(pages):
                raise ValueError("Unexpected results after terminal page")
            items.extend(page["results"])
        if pages[-1]["has_more"]:
            self.gap(path, "Listing ends before its terminal page")
        return items

    def blocks(
        self, key: str, path: Path, children: Pages, ancestors: tuple
    ) -> list[Block] | None:
        self.visited_children.add(key)
        items = self.listing(children, key, path)
        if items is None:
            return None
        result = []
        seen_ids = set()
        for index, item in enumerate(items):
            here = (*path, index)
            raw = self.clean(item, here)
            kind = raw.pop("type")
            ident = raw.pop("id", None)
            if ident is not None:
                if ident in seen_ids:
                    raise ValueError("Duplicate block identity in child listing")
                seen_ids.add(ident)
            has_children = raw.pop("has_children", None)
            block = Block(ident, here, _BLOCKS.get(kind, "opaque"))
            if kind in _BLOCKS:
                payload = dict(raw.pop(kind))
                if "rich_text" in payload:
                    block.runs = self.runs(
                        payload.pop("rich_text"), (*here, kind, "rich_text")
                    )
                if kind.startswith("heading_"):
                    block.attributes["level"] = int(kind[-1])
                for field in (
                    "checked",
                    "language",
                    "table_width",
                    "has_column_header",
                    "has_row_header",
                    "title",
                ):
                    if field in payload:
                        block.attributes[field] = payload.pop(field)
                if kind in ("child_database", "child_page"):
                    block.target = self.ref(ident, (*here, "id"))
                if kind == "link_to_page":
                    target_kind = payload.get("type")
                    block.target = self.ref(payload.get(target_kind), (*here, kind))
                if kind == "table_row":
                    block.cells = [
                        self.runs(cell, (*here, kind, "cells", i))
                        for i, cell in enumerate(payload.pop("cells"))
                    ]
                if kind in ("file", "image"):
                    block.asset = self.asset(payload, (*here, kind))
                else:
                    self.remainder((*here, kind), payload)
            else:
                self.preserve((*here, "type"), kind)
            self.remainder(here, raw)
            # Addressable child pages own their bodies independently.
            if kind not in ("child_page", "child_database"):
                if ident in children or has_children:
                    if not ident or ident in ancestors:
                        self.gap(here, "Missing or cyclic child listing identity")
                    else:
                        block.children = self.blocks(
                            ident, (*here, "children"), children, (*ancestors, ident)
                        )
                elif has_children is False:
                    block.children = []
            result.append(block)
        return result

    def asset(self, payload: JsonObject, path: Path) -> AssetOccurrence:
        caption = (
            self.runs(payload.pop("caption"), (*path, "caption"))
            if "caption" in payload
            else None
        )
        asset = AssetOccurrence(payload.pop("name", None), caption)
        self.remainder(path, payload)
        self.gap(path, "Asset bytes were not acquired")
        return asset

    def choice(self, item: JsonObject, path: Path) -> Choice:
        option = dict(item)
        choice = Choice(option.pop("id", None), option.pop("name", None))
        self.remainder(path, option)
        return choice

    def cell(self, prop: JsonObject, path: Path) -> Cell | None:
        kind = prop.pop("type")
        value = prop.pop(kind, _MISSING)
        if prop.get("has_more") is True:
            self.gap(path, "Property value is only partially acquired")
        self.remainder(path, prop)
        if value is _MISSING:
            self.gap((*path, kind), "Property value unavailable")
            return None
        here = (*path, kind)
        if kind not in _TYPES:
            self.preserve((*path, "type"), kind)
            self.preserve(here, value)
            return Cell("opaque", None)
        if value is not None:
            if kind in ("rich_text", "title"):
                value = self.runs(value, here)
            elif kind in ("formula", "rollup"):
                result = dict(value)
                typ = result.pop("type")
                observed = result.pop(typ, _MISSING)
                self.remainder(here, result)
                if observed is _MISSING:
                    self.gap((*here, typ), "Computed result unavailable")
                    return None
                # Complex provider result shapes remain inert in source evidence.
                if typ in ("string", "number", "boolean"):
                    value = Cell({"string": "text"}.get(typ, typ), observed)
                else:
                    self.preserve(here, value)
                    value = Cell("opaque", None)
            elif kind == "relation":
                refs = []
                for index, entity in enumerate(value):
                    target = dict(entity)
                    refs.append(self.ref(target.pop("id", None), (*here, index, "id")))
                    self.remainder((*here, index), target)
                value = refs
            elif kind in ("select", "status"):
                value = self.choice(value, here)
            elif kind == "multi_select":
                value = [
                    self.choice(option, (*here, i)) for i, option in enumerate(value)
                ]
            elif kind == "date":
                date = dict(value)
                value = DateRange(
                    date.pop("start", None),
                    date.pop("end", None),
                    date.pop("time_zone", None),
                )
                self.remainder(here, date)
            elif kind == "checkbox" and type(value) is not bool:
                raise ValueError("Invalid checkbox value")
            elif kind == "number" and type(value) not in (int, float):
                raise ValueError("Invalid numeric value")
            elif kind in ("url", "email", "phone_number") and not isinstance(
                value, str
            ):
                raise ValueError("Invalid text property value")
            elif kind == "files":
                value = [
                    self.asset(dict(entry), (*here, i)) for i, entry in enumerate(value)
                ]
        return Cell(_TYPES[kind], value)

    def page(self, raw: JsonObject, path: Path, body: list[Block] | None) -> Document:
        doc = Document(_id(raw), "page", None, body)
        if "properties" not in raw:
            self.gap((*path, "properties"), "Page properties were not acquired")
        props = raw.pop("properties", {})
        seen = set()
        for name, item in props.items():
            here = (*path, "properties", name)
            prop = dict(item)
            key = _id(prop)
            prop.pop("id")
            if key in seen:
                raise ValueError("Duplicate property identity on page")
            seen.add(key)
            # Preserve the source name-to-key association even without a schema.
            self.preserve((*here, "id"), key)
            cell = self.cell(prop, here)
            if cell is not None:
                doc.values[key] = cell
                if cell.kind == "title":
                    doc.title = cell.value
        return doc

    def schema(self, raw: JsonObject, path: Path, rows: list | None) -> TableSchema:
        properties = []
        seen = set()
        definitions = raw.pop("properties", None)
        if definitions is None:
            self.gap((*path, "properties"), "Property definitions unavailable")
        for name, item in (definitions or {}).items():
            prop = dict(item)
            key = _id(prop)
            if key in seen:
                raise ValueError("Duplicate schema property identity")
            seen.add(key)
            kind = prop.pop("type")
            prop.pop("id")
            here = (*path, "properties", name)
            options = None
            if kind in ("select", "multi_select", "status") and "options" in prop.get(
                kind, {}
            ):
                config = dict(prop.pop(kind))
                options = tuple(
                    self.choice(option, (*here, kind, "options", i))
                    for i, option in enumerate(config.pop("options"))
                )
                self.remainder((*here, kind), config)
            properties.append(
                PropertyDefinition(key, name, _TYPES.get(kind, "opaque"), options)
            )
            if kind not in _TYPES:
                self.preserve((*here, "type"), kind)
            if kind in ("formula", "rollup"):
                self.evidence.unsupported.append(
                    Finding((*here, kind), "Computation is not executed")
                )
            self.remainder(here, prop)
        for row in rows or []:
            keys = {_id(p) for p in row.get("properties", {}).values()}
            for missing in sorted(seen - keys):
                self.gap(
                    ("objects", _id(row), "values", missing),
                    "Declared property absent from record",
                )
        refs = None if rows is None else [DocumentRef(_id(row)) for row in rows]
        return TableSchema(_id(raw), properties, refs)


def normalize(
    *,
    namespace: str,
    acquired_at: str,
    objects: Sequence[JsonObject],
    children: Pages,
    records: Pages,
) -> NormalizedContent:
    """Normalize a single logical source capture, without allocating local IDs."""
    if not namespace or not acquired_at:
        raise ValueError("Capture namespace and observation time are required")
    mapper = _Mapper(namespace, acquired_at)
    details: dict[str, JsonObject] = {}

    def register(item: JsonObject, path: Path) -> bool:
        if not isinstance(item.get("id"), str) or not item["id"].strip():
            mapper.gap(path, "Document identity unavailable")
            mapper.preserve(path, mapper.clean(item, path))
            return False
        key = _id(item)
        if key in details:
            # Python equality conflates false with zero and ignores schema field order.
            previous = details[key]
            schema_order_changed = item.get("object") in (
                "database",
                "data_source",
            ) and (
                list(previous.get("properties", {})) != list(item.get("properties", {}))
            )
            if schema_order_changed or json.dumps(
                previous, sort_keys=True
            ) != json.dumps(item, sort_keys=True):
                raise ValueError(
                    "Conflicting acquired objects with one source identity"
                )
        else:
            details[key] = item
        return True

    for index, item in enumerate(objects):
        register(item, ("objects", index))
    members = {}
    record_parents: dict[str, str] = {}
    for key in sorted(records):
        rows = mapper.listing(records, key, ("schemas", key, "records"))
        accepted = []
        for index, row in enumerate(rows or []):
            if row.get("object") != "page":
                raise ValueError("Record is not a page document")
            if not register(row, ("schemas", key, "records", index)):
                continue
            row_id = _id(row)
            if row_id in record_parents:
                raise ValueError("Duplicate or conflicting record membership")
            parent = row.get("parent") or {}
            if (
                parent.get("type") in ("database_id", "data_source_id")
                and parent.get(parent["type"]) != key
            ):
                raise ValueError("Record parent disagrees with query membership")
            record_parents[row_id] = key
            accepted.append(row)
        members[key] = None if rows is None else accepted

    documents = {}
    used_schemas = set()
    for key in sorted(details):
        path = ("objects", key)
        source = details[key]
        kind = source.get("object")
        if kind == "data_source":
            continue
        raw = mapper.clean(source, path)
        if kind == "page":
            body = mapper.blocks(key, (*path, "body"), children, (key,))
            doc = mapper.page(raw, path, body)
        elif kind == "database":
            title = (
                mapper.runs(raw.pop("title"), (*path, "title"))
                if "title" in raw
                else None
            )
            doc = Document(key, "database", title, None)
            schemas = raw.pop("data_sources", [])
            # Older responses carry their sole schema on the database itself.
            schema_ids = [_id(item) for item in schemas]
            for i, descriptor in enumerate(schemas):
                mapper.remainder(
                    (*path, "data_sources", i),
                    {k: v for k, v in descriptor.items() if k != "id"},
                )
            if "properties" in raw:
                schema_ids.append(key)
            if not schema_ids:
                mapper.gap(path, "No database schema was acquired")
            for schema_id in schema_ids:
                if schema_id in used_schemas:
                    raise ValueError("Conflicting database schema membership")
                used_schemas.add(schema_id)
                schema_path = ("objects", schema_id)
                if schema_id == key:
                    schema = raw
                elif details.get(schema_id, {}).get("object") == "data_source":
                    schema = mapper.clean(details[schema_id], schema_path)
                else:
                    mapper.gap(schema_path, "Referenced schema was not acquired")
                    schema = {"id": schema_id}
                rows = members.get(schema_id)
                if schema_id not in members:
                    mapper.gap(
                        ("schemas", schema_id, "records"), "Listing was not acquired"
                    )
                doc.schemas.append(mapper.schema(schema, schema_path, rows))
                if schema is not raw:
                    mapper.remainder(schema_path, schema)
        else:
            mapper.preserve(path, raw)
            continue
        documents[key] = doc
        mapper.remainder(path, raw)

    if set(children) - mapper.visited_children:
        raise ValueError("Child listing has no reachable parent")
    if set(members) - used_schemas:
        raise ValueError("Record listing has no selected database schema")
    for key, item in sorted(details.items()):
        if item.get("object") == "data_source" and key not in used_schemas:
            mapper.preserve(("objects", key), mapper.clean(item, ("objects", key)))
    for path, ref in mapper.references:
        if ref.source_id not in documents:
            mapper.gap(path, "Target document was not acquired")
    return NormalizedContent(documents, mapper.evidence)
