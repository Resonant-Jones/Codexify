"""Bounded acquisition of the containment tree under explicitly selected roots."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import unquote
from uuid import UUID

from guardian.connections.notion.service import (
    NOTION_API_VERSION,
    NotionClient,
    NotionTransportError,
    SourceHTTPError,
    SourceRead,
)

Object = dict[str, Any]


@dataclass(frozen=True)
class Root:
    kind: Literal["page", "database"]
    object_id: str

    def __post_init__(self):
        if self.kind not in ("page", "database"):
            raise ValueError("Select a page or database")
        object.__setattr__(self, "object_id", str(UUID(self.object_id)))


@dataclass(frozen=True)
class Limits:
    requests: int = 500
    bytes: int = 16 * 1024 * 1024
    depth: int = 32
    seconds: float = 90

    def __post_init__(self):
        if not (
            0 < self.requests <= 500
            and 0 < self.bytes <= 16 * 1024 * 1024
            and 0 <= self.depth <= 32
            and 0 < self.seconds <= 90
        ):
            raise ValueError("Invalid acquisition limits")


@dataclass
class ReadCoverage:
    source: SourceRead
    complete: bool = False
    requests: int = 0
    pages_received: int = 0
    items: int = 0
    provider_request_ids: list[str] = field(default_factory=list)
    http_status: int | None = None
    transport_failure: bool = False
    malformed: bool = False
    cursor_failure: bool = False
    provider_incomplete: bool = False
    unsupported_member: bool = False
    depth_exhausted: bool = False
    conflicting_identity: bool = False


@dataclass(frozen=True)
class RevisionObservation:
    object_id: str
    object_type: str
    last_edited_time: str | None
    revision: str | int | None


@dataclass
class Coverage:
    roots: tuple[Root, ...]
    api_version: str = NOTION_API_VERSION
    reads: list[ReadCoverage] = field(default_factory=list)
    revisions: list[RevisionObservation] = field(default_factory=list)
    requests: int = 0
    bytes_read: int = 0
    request_limit_reached: bool = False
    byte_limit_reached: bool = False
    deadline_reached: bool = False
    normalization_failed: bool = False
    source_change_observed: bool = False
    # The provider offers separate reads, with no transaction spanning them.
    point_in_time_verified: bool = False

    traversal_complete: bool = False
    capture_complete: bool = False

    def finish(self) -> None:
        self.traversal_complete = bool(self.reads) and not (
            self.request_limit_reached
            or self.byte_limit_reached
            or self.deadline_reached
            or any(not read.complete for read in self.reads)
        )
        self.capture_complete = (
            self.traversal_complete and not self.normalization_failed
        )


@dataclass
class Capture:
    coverage: Coverage
    objects: dict[str, Object] = field(default_factory=dict, repr=False)
    children: dict[str, list[Object]] = field(default_factory=dict, repr=False)
    records: dict[str, list[Object]] = field(default_factory=dict, repr=False)


class _Stop(Exception):
    """A global budget or throttling boundary ended traversal."""


def _id(obj: Object) -> str:
    # Provider object IDs in detail, membership and containment must agree
    # exactly at the G1 boundary. Root input may also use compact UUIDs.
    if not isinstance(obj, dict):
        raise ValueError("Invalid source object")
    ident = obj.get("id")
    if not isinstance(ident, str) or str(UUID(ident)) != ident:
        raise ValueError("Invalid source identity")
    return ident


def _parent_id(obj: Object) -> str | None:
    parent = obj.get("parent", {})
    kind = parent.get("type")
    if kind in ("page_id", "database_id", "data_source_id", "block_id"):
        return parent[kind]
    return None


class _Traversal:
    def __init__(
        self, roots: tuple[Root, ...], authorize: Callable[[], str], limits: Limits
    ):
        self.report = Coverage(roots)
        self.capture = Capture(self.report)
        self.authorize = authorize
        self.limits = limits
        self.deadline = time.monotonic() + limits.seconds
        self.visited: set[SourceRead] = set()
        self.parents: dict[str, str] = {}
        self.observations: dict[tuple[str, str], RevisionObservation] = {}

    def charge(self, size: int) -> None:
        self.report.bytes_read += size
        if self.report.bytes_read > self.limits.bytes:
            self.report.byte_limit_reached = True
            raise _Stop

    def request(
        self, progress: ReadCoverage, cursor: str | None = None
    ) -> Object | None:
        token = self.authorize()
        for attempt in range(2):
            if time.monotonic() >= self.deadline:
                self.report.deadline_reached = True
                raise _Stop
            if self.report.requests >= self.limits.requests:
                self.report.request_limit_reached = True
                raise _Stop
            progress.requests += 1
            self.report.requests += 1
            denied = False
            try:
                payload = NotionClient(token).read_source(
                    progress.source,
                    cursor,
                    deadline=self.deadline,
                    charge_bytes=self.charge,
                )
                request_id = payload.pop("request_id", None)
                if isinstance(request_id, str):
                    progress.provider_request_ids.append(request_id)
                return payload
            except SourceHTTPError as exc:
                if exc.status == 401:
                    denied = True
                else:
                    progress.http_status = exc.status
                    if exc.status == 429:
                        raise _Stop from None
            except TimeoutError:
                self.report.deadline_reached = True
                raise _Stop from None
            except NotionTransportError:
                progress.transport_failure = True
            except (ValueError, RecursionError):
                progress.malformed = True
            finally:
                # Even the last response can race a disconnect. A successful
                # refresh of this grant may have superseded the sent token.
                current = self.authorize()
                if time.monotonic() >= self.deadline:
                    self.report.deadline_reached = True
            if denied:
                if attempt == 0 and current != token:
                    token = current
                    continue
                raise PermissionError("Provider declined the acquisition credential")
            break
        return None

    def observe(self, obj: Object) -> None:
        kind = obj["object"]
        ident = _id(obj)
        revision = obj.get("revision", obj.get("version"))
        stamp = obj.get("last_edited_time")
        if not isinstance(kind, str) or (
            stamp is not None and not isinstance(stamp, str)
        ):
            raise ValueError("Invalid provider modification metadata")
        observed = RevisionObservation(
            ident, kind, stamp, revision if type(revision) in (int, str) else None
        )
        previous = self.observations.get((kind, ident))
        if previous != observed:
            self.report.revisions.append(observed)
            if previous is not None:
                for before, after in (
                    (previous.last_edited_time, stamp),
                    (previous.revision, observed.revision),
                ):
                    if before is not None and after is not None and before != after:
                        self.report.source_change_observed = True
            self.observations[kind, ident] = observed

    def listing(self, progress: ReadCoverage) -> Iterator[Object]:
        cursor = None
        cursors = set()
        while True:
            page = self.request(progress, cursor)
            if page is None:
                return
            if (
                page.get("object") != "list"
                or not isinstance(page.get("results"), list)
                or type(page.get("has_more")) is not bool
            ):
                progress.malformed = True
                return
            status = page.get("request_status")
            if status is not None and (
                not isinstance(status, dict) or status.get("type") != "complete"
            ):
                progress.provider_incomplete = True
            progress.pages_received += 1
            progress.items += len(page["results"])
            yield page
            if not page["has_more"]:
                if page.get("next_cursor") is not None:
                    progress.cursor_failure = True
                progress.complete = not (
                    progress.unsupported_member
                    or progress.cursor_failure
                    or progress.provider_incomplete
                    or progress.malformed
                    or progress.conflicting_identity
                )
                return
            cursor = page.get("next_cursor")
            if (
                not isinstance(cursor, str)
                or not cursor
                or len(cursor) > 4096
                or cursor in cursors
            ):
                progress.cursor_failure = True
                return
            cursors.add(cursor)

    def store(self, obj: Object, kind: str, ident: str, progress: ReadCoverage) -> bool:
        if _id(obj) != ident or obj.get("object") != kind:
            progress.conflicting_identity = True
            return False
        parent_id = _parent_id(obj)
        if (
            ident in self.parents
            and parent_id is not None
            and parent_id != self.parents[ident]
        ):
            progress.conflicting_identity = True
            return False
        self.observe(obj)
        existing = self.capture.objects.get(ident)
        if existing is not None and json.dumps(existing, sort_keys=True) != json.dumps(
            obj, sort_keys=True
        ):
            progress.conflicting_identity = True
            return False
        self.capture.objects[ident] = obj
        return True

    def visit(self, read: SourceRead, ancestors: tuple[str, ...]) -> None:
        ident = read.object_id
        progress = ReadCoverage(read)
        if ident in ancestors and read.kind not in ("children", "records"):
            progress.conflicting_identity = True
            self.report.reads.append(progress)
            return
        if read in self.visited:
            return
        self.report.reads.append(progress)
        if len(ancestors) > self.limits.depth:
            progress.depth_exhausted = True
            return
        self.visited.add(read)
        try:
            if read.kind in ("children", "records"):
                self.enumerate(progress, ancestors)
                return
            obj = self.request(progress)
            if obj is None or not self.store(obj, read.kind, ident, progress):
                return
            self.descend(obj, progress, ancestors)
            progress.complete = not (
                progress.malformed or progress.conflicting_identity
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            progress.malformed = True

    def descend(
        self, obj: Object, progress: ReadCoverage, ancestors: tuple[str, ...]
    ) -> None:
        ident = _id(obj)
        if obj["object"] == "page":
            if not isinstance(obj.get("properties"), dict):
                progress.malformed = True
            self.visit(SourceRead("children", ident), ancestors)
        elif obj["object"] == "database":
            schemas = obj.get("data_sources")
            if not isinstance(schemas, list):
                progress.malformed = True
                return
            seen = set()
            for schema in schemas:
                schema_id = _id(schema)
                if schema_id in seen or self.parents.get(schema_id, ident) != ident:
                    progress.conflicting_identity = True
                    continue
                seen.add(schema_id)
                self.parents[schema_id] = ident
                self.visit(SourceRead("data_source", schema_id), (*ancestors, ident))
        elif obj["object"] == "data_source":
            if not isinstance(obj.get("properties"), dict):
                progress.malformed = True
            self.visit(SourceRead("records", ident), ancestors)

    def enumerate(self, progress: ReadCoverage, ancestors: tuple[str, ...]) -> None:
        read = progress.source
        records = read.kind == "records"
        dest = self.capture.records if records else self.capture.children
        seen = set()
        for page in self.listing(progress):
            accepted = []
            # Only create a list entry after observing a real provider response.
            dest.setdefault(read.object_id, []).append(
                {"results": accepted, "has_more": page["has_more"]}
            )
            for index, item in enumerate(
                page["results"], start=progress.items - len(page["results"])
            ):
                ident = _id(item)
                # A detail obtained from a previous explicit root must also
                # agree with containment discovered later in this traversal.
                observed_parents = (
                    _parent_id(item),
                    _parent_id(self.capture.objects.get(ident, {})),
                )
                if (
                    ident in seen
                    or ident in (*ancestors, read.object_id)
                    or self.parents.get(ident, read.object_id) != read.object_id
                    or any(
                        p is not None and p != read.object_id for p in observed_parents
                    )
                ):
                    progress.conflicting_identity = True
                    continue
                seen.add(ident)
                self.parents[ident] = read.object_id
                lineage = (*ancestors, read.object_id)
                if records:
                    # Wiki queries may contain data sources. G1 accepts page
                    # records only; never recast a database as a record page.
                    if item.get("object") == "data_source":
                        self.observe(item)
                        self.source_evidence(
                            self.capture.objects[read.object_id],
                            f"unsupported_member_{index}",
                            item,
                        )
                        progress.unsupported_member = True
                        continue
                    if not self.store(item, "page", ident, progress):
                        continue
                    accepted.append(item)
                    # Query rows are page detail objects. Overlapping explicit
                    # roots share this body and property acquisition.
                    self.visited.add(SourceRead("page", ident))
                    self.descend(item, progress, lineage)
                else:
                    if (
                        item.get("object") != "block"
                        or type(item.get("has_children")) is not bool
                    ):
                        progress.malformed = True
                        continue
                    self.observe(item)
                    accepted.append(item)
                    kind = item["type"]
                    if kind in ("child_page", "child_database"):
                        target = "page" if kind == "child_page" else "database"
                        self.visit(SourceRead(target, ident), lineage)
                    elif item["has_children"]:
                        self.visit(SourceRead("children", ident), lineage)

    def hydrate(self, page: Object) -> None:
        properties = page["properties"]
        schema = self.capture.objects.get(self.parents.get(_id(page)), {})
        known = {prop["id"] for prop in properties.values()}
        missing = {}
        if schema.get("object") == "data_source":
            for name, definition in schema.get("properties", {}).items():
                if definition["id"] in known:
                    continue
                if name in properties:
                    self.report.reads.append(
                        ReadCoverage(
                            SourceRead("property", _id(page), definition["id"]),
                            conflicting_identity=True,
                        )
                    )
                    continue
                # The schema supplies identity and type, never a default value.
                missing[name] = {"id": definition["id"], "type": definition["type"]}
        for name, prop in {**properties, **missing}.items():
            kind = prop["type"]
            paginated = kind in ("title", "rich_text", "people", "relation", "rollup")
            if not paginated and kind in prop and not prop.get("has_more"):
                continue
            progress = ReadCoverage(SourceRead("property", _id(page), prop["id"]))
            self.report.reads.append(progress)
            if paginated:
                try:
                    self.hydrate_property(prop, progress)
                finally:
                    if name in missing and len(prop) > 2:
                        properties[name] = prop
            else:
                item = self.request(progress)
                if item is None:
                    continue
                if (
                    item.get("object") != "property_item"
                    or item.get("type") != kind
                    or unquote(item["id"]) != unquote(prop["id"])
                    or kind not in item
                ):
                    progress.malformed = True
                    continue
                self.source_evidence(prop, "property_item", item)
                if kind in prop:
                    self.source_evidence(prop, "inline_value", prop[kind])
                prop[kind] = item[kind]
                properties[name] = prop
                progress.items = 1
                progress.provider_incomplete = bool(item.get("has_more"))
                progress.complete = not progress.provider_incomplete
                if "has_more" in prop:
                    prop["has_more"] = progress.provider_incomplete

    def hydrate_property(self, prop: Object, progress: ReadCoverage) -> None:
        kind = prop["type"]
        items = []
        final_rollup = None
        try:
            for batch in self.listing(progress):
                metadata = batch.get("property_item")
                if metadata is not None and (
                    metadata.get("type") != kind
                    or unquote(metadata["id"]) != unquote(prop["id"])
                ):
                    progress.malformed = True
                    return
                for item in batch["results"]:
                    item_kind = item.get("type")
                    if (
                        item.get("object") != "property_item"
                        or not isinstance(item_kind, str)
                        or item_kind not in item
                        or (
                            kind != "rollup"
                            and (
                                item_kind != kind
                                or unquote(item["id"]) != unquote(prop["id"])
                            )
                        )
                    ):
                        progress.malformed = True
                        return
                    items.append(item)
                if kind == "rollup" and not batch["has_more"] and metadata:
                    final_rollup = metadata.get("rollup")
            if progress.complete:
                if kind == "rollup":
                    result_type = (
                        final_rollup.get("type")
                        if isinstance(final_rollup, dict)
                        else None
                    )
                    if (
                        result_type in (None, "incomplete", "unsupported")
                        or result_type not in final_rollup
                    ):
                        progress.provider_incomplete = True
                        progress.complete = False
                        return
                    value = dict(final_rollup)
                    if result_type == "array" and items:
                        if value["array"]:
                            self.source_evidence(prop, "terminal_array", value["array"])
                        value["array"] = [
                            {"type": i["type"], i["type"]: i[i["type"]]} for i in items
                        ]
                else:
                    value = [i[kind] for i in items]
                if kind in prop and prop[kind] != value:
                    self.source_evidence(prop, "inline_value", prop[kind])
                prop[kind] = value
                if "has_more" in prop:
                    prop["has_more"] = False
        finally:
            # Preserve available ordered property observations even on a torn
            # listing. G1 filters these adapter annotations as inert evidence.
            # Cursors, next_url and pagination boundaries do not enter content.
            if items:
                self.source_evidence(prop, "property_items", items)
            if final_rollup is not None and not progress.complete:
                self.source_evidence(prop, "rollup_metadata", final_rollup)

    @staticmethod
    def source_evidence(prop: Object, name: str, value: Any) -> None:
        key = "_codexify_acquired_" + name
        while key in prop:
            key = "_" + key
        prop[key] = value

    def run(self) -> Capture:
        try:
            for root in self.report.roots:
                self.visit(SourceRead(root.kind, root.object_id), ())
            # Keep one object per identity in both G1 input families. Hydrate
            # only after comparing the provider's original observations.
            for batches in self.capture.records.values():
                for batch in batches:
                    batch["results"] = [
                        self.capture.objects[_id(row)] for row in batch["results"]
                    ]
            for obj in self.capture.objects.values():
                if obj["object"] == "page":
                    try:
                        self.hydrate(obj)
                    except (KeyError, ValueError, TypeError, AttributeError):
                        self.report.reads.append(
                            ReadCoverage(SourceRead("page", _id(obj)), malformed=True)
                        )
        except _Stop:
            pass
        return self.capture


def acquire(
    roots: tuple[Root, ...], authorize: Callable[[], str], limits: Limits
) -> Capture:
    return _Traversal(roots, authorize, limits).run()
