"""Derived v1 passages for uploaded documents. Only SQL + verified bodies grant reads."""

import json
import re
from dataclasses import dataclass
from itertools import islice

from guardian.core.storage import create_storage_from_env
from guardian.db.models import (
    ChatThread,
    ProjectDocumentLink,
    StructuredDocumentMapping,
    StructuredSnapshot,
    UploadedDocument,
)
from guardian.protocol_tokens import EmbeddingLifecycleStatus as Status
from guardian.queue.document_embed_queue import enqueue_document_embed
from guardian.services import structured_attachment_store as custody
from guardian.services import structured_content_store as store
from guardian.services.document_chunking import chunk_document_text
from guardian.services.structured_content_view import title


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _links(session, owner, project_id):
    return (
        session.query(UploadedDocument, ProjectDocumentLink, StructuredDocumentMapping)
        .join(
            ProjectDocumentLink, ProjectDocumentLink.document_id == UploadedDocument.id
        )
        .join(
            StructuredDocumentMapping,
            StructuredDocumentMapping.document_id == UploadedDocument.id,
        )
        .filter(
            ProjectDocumentLink.project_id == project_id,
            ProjectDocumentLink.document_type == "uploaded",
            UploadedDocument.project_id == project_id,
            UploadedDocument.user_id == owner,
            UploadedDocument.mime_type == store.MIME,
            UploadedDocument.deleted_at.is_(None),
            StructuredDocumentMapping.user_id == owner,
            StructuredDocumentMapping.project_id == project_id,
        )
    )


def request_index(request, db, project_id, document_ids):
    """Explicit internal selection or rebuild. Viewing or importing never calls this."""
    owner = store.authenticated_owner(request)
    selected = set(document_ids)
    with db.get_session() as session:
        store.require_project(session, owner, project_id)
        rows = (
            _links(session, owner, project_id)
            .filter(UploadedDocument.id.in_(selected))
            .with_for_update()
            .all()
        )
        if not selected or len(rows) != len(selected):
            raise PermissionError("Selection unavailable")
        for doc, link, _ in rows:
            if doc.embedding_status == Status.PROCESSING.value:
                raise ValueError("Indexing in progress")
            link.is_enabled = True
            doc.embedding_status = Status.PENDING.value
        session.commit()
    # Same post-commit queue boundary as uploads. Pending never grants recall.
    for key in sorted(selected):
        enqueue_document_embed(key, origin="project_library")


def _blocks(items, prefix=(), headings=()):
    for i, block in enumerate(items or ()):
        path = (*prefix, i)
        if block["kind"] == "heading":
            level = block["attributes"]["level"]
            headings = tuple(h for h in headings if h[0] < level) + (
                (level, _text(block["runs"])),
            )
        yield path, headings, block
        yield from _blocks(block["children"], path, headings)


def _text(runs):
    return "".join(r["text"] or "" for r in runs or ())


def _matches(ref, key, source):
    return ref and ref["document_id"] == key and ref["source_id"] == source


@dataclass
class Projection:
    document_id: str
    snapshot_id: str
    title: str
    provenance: dict
    passages: dict

    def chunk_id(self, path):
        return f"{self.snapshot_id}/{self.document_id}/{path}"

    def texts(self):
        # Keep a record's properties and prose on the same page identity.
        return [self.title + " " + _json(part) for part in self.passages.values()]


class Scope:
    """Short-lived, per-session cache. Never reuse across authorization boundaries."""

    def __init__(self, session, owner, project_id, *, indexing=False):
        store.require_project(session, owner, project_id)
        self.session = session
        self.owner = owner
        self.storage = create_storage_from_env()
        self.rows = _links(session, owner, project_id).filter(
            ProjectDocumentLink.is_enabled.is_(True)
        )
        if not indexing:
            self.rows = self.rows.filter(
                UploadedDocument.embedding_status == Status.READY.value
            )
        self.bodies = {}

    def read(self, key, snapshot_id=None):
        if key not in self.bodies:
            row = (
                self.rows.filter(UploadedDocument.id == key)
                .with_for_update(read=True)
                .one_or_none()
            )
            if not row or (snapshot_id and row[2].snapshot_id != snapshot_id):
                raise PermissionError
            snapshot = self.session.get(StructuredSnapshot, row[2].snapshot_id)
            body = store._verified_bodies(
                self.session, self.storage, self.owner, snapshot, key
            )
            self.bodies[key] = (body, snapshot.receipt)
        body, receipt = self.bodies[key]
        if snapshot_id and body["snapshot_id"] != snapshot_id:
            raise PermissionError
        return body, receipt

    def parent(self, body):
        # v1 stores containment on the parent only. Bound reverse inspection,
        # prioritizing database definitions, without promoting disabled sources.
        key = body["document_id"]
        source = body["document"]["source_id"]
        candidates = (
            self.rows.filter(
                StructuredDocumentMapping.snapshot_id == body["snapshot_id"],
                UploadedDocument.id != key,
            )
            .order_by(StructuredDocumentMapping.source_kind, UploadedDocument.id)
            .limit(17)
        )
        for i, (row, _, _) in enumerate(candidates):
            if i == 16:
                return {"parent_search_bounded": True}, []
            try:
                other, _ = self.read(row.id, body["snapshot_id"])
            except (ValueError, OSError):
                continue
            doc = other["document"]
            for schema in doc["schemas"]:
                if any(_matches(ref, key, source) for ref in schema["records"] or ()):
                    return {"database": title(other), "database_id": row.id}, schema[
                        "properties"
                    ]
            if any(
                b["kind"] == "child_document" and _matches(b["target"], key, source)
                for _, _, b in _blocks(doc["body"])
            ):
                return {"parent": title(other), "parent_id": row.id}, []
        return {}, []

    def project(self, key):
        body, receipt = self.read(key)
        doc = body["document"]
        snapshot = body["snapshot_id"]
        parent, definitions = self.parent(body)
        parts = {}

        def add(path, **fields):
            parts[path] = {**parent, **fields}

        references = {}

        def resolve(ref):
            if not ref or not ref["document_id"]:
                return {"unresolved": True}
            identity = (snapshot, ref["document_id"], ref["source_id"])
            if identity not in references:
                if len(references) >= 16:
                    return {"unresolved": True, "bounded": True}
                references[identity] = {"unresolved": True}
                try:
                    target, _ = self.read(ref["document_id"], snapshot)
                except (OSError, ValueError):
                    return references[identity]
                if target["document"]["source_id"] == ref["source_id"]:
                    references[identity] = {
                        "id": target["document_id"],
                        "title": title(target),
                    }
            return references[identity]

        def attachment(item):
            try:
                _, state, _ = custody._describe_for_owner(
                    self.session, self.owner, body, tuple(item["occurrence_path"])
                )
            except (PermissionError, ValueError):
                return {"unavailable": True}
            return {
                "name": item["filename"],
                "caption": _text(item["caption"]),
                "custody": state,
                "inspected": False,
            }

        def cell(item):
            if item is None:
                return {"unavailable": True}
            kind, value = item["kind"], item["value"]
            if kind == "opaque":
                return {"unsupported": True}
            if value is not None:
                if kind in ("computed", "aggregate"):
                    value = cell(value)
                elif kind == "references":
                    value = [resolve(r) for r in value]
                elif kind == "files":
                    value = [attachment(f) for f in value]
                elif isinstance(value, list) and kind in ("title", "text"):
                    links = [resolve(r["target"]) for r in value if r["target"]]
                    value = (
                        {"text": _text(value), "links": links}
                        if links
                        else _text(value)
                    )
            return {"type": kind, "value": value}

        add("title", kind=doc["kind"], body_available=doc["body"] is not None)
        for i, schema in enumerate(doc["schemas"]):
            for j, prop in enumerate(schema["properties"]):
                add(f"schema/{i}/{j}", column=prop["name"], type=prop["kind"])
        names = {p["key"]: p["name"] for p in definitions}
        for prop in dict.fromkeys([*names, *sorted(doc["values"])]):
            label = (
                {"property": names[prop]} if prop in names else {"property_key": prop}
            )
            add("values/" + prop, **label, **cell(doc["values"].get(prop)))
        for path, headings, block in _blocks(doc["body"]):
            location = "body/" + "/children/".join(map(str, path))
            fields = {"block": block["kind"]}
            if headings:
                fields["headings"] = headings
            if block["kind"] == "opaque":
                fields["unsupported"] = True
            if "checked" in block["attributes"]:
                fields["checked"] = block["attributes"]["checked"]
            if block["target"]:
                fields["target"] = resolve(block["target"])
            if block["cells"] is not None:
                fields["cells"] = [_text(c) for c in block["cells"]]
            if block["asset"]:
                fields["attachment"] = attachment(block["asset"])
            links = [resolve(r["target"]) for r in block["runs"] or () if r["target"]]
            if links:
                fields["links"] = links
            text = _text(block["runs"])
            if text and not links:
                chunks = chunk_document_text(text, chunk_size=120, chunk_overlap=20)
                for chunk in chunks:
                    add(f"{location}/{chunk.index}", text=chunk.text, **fields)
            else:
                add(location, text=text, **fields)

        return Projection(
            key,
            snapshot,
            title(body),
            {
                "provider": receipt["provider"],
                "captured": receipt["acquired_at"],
                "source_id": doc["source_id"],
                "version": body["format_version"],
                "coverage": body["coverage"],
                "snapshot_id": snapshot,
                "findings": {
                    k: len(body["evidence"].get(k, ()))
                    for k in ("unsupported", "unavailable", "preserved", "excluded")
                },
            },
            parts,
        )


def _thread(session, owner, project_id, thread_id):
    return (
        session.query(ChatThread.id)
        .filter_by(id=thread_id, user_id=owner, project_id=project_id, archived_at=None)
        .one_or_none()
        is not None
    )


def _record(projection, path, project_id, owner, budget):
    part = projection.passages.get(path)
    if not part or budget <= 0:
        return None
    info = projection.provenance
    evidence = {
        "document_id": projection.document_id,
        "title": projection.title,
        "source": info["provider"],
        "captured": info["captured"],
        "capture_complete": info["coverage"]["capture_complete"],
        "location": path,
        "passage": part,
    }
    excerpt = _json(evidence)
    if len(excerpt) > budget:
        # The full capture timestamp remains available in provenance.
        del evidence["captured"]
        excerpt = _json(evidence)
    if len(excerpt) > budget:
        # Keep typed data atomic. Even a missing suffix can invert a claim.
        evidence["passage"] = {"omitted": "exceeds excerpt budget"}
        excerpt = _json(evidence)
        if len(excerpt) > budget:
            return None
    return {
        "id": projection.document_id,
        "document_id": projection.document_id,
        "title": projection.title,
        "excerpt": excerpt,
        "scope": "project",
        "document_type": "uploaded",
        "source_table": "uploaded_documents",
        "source": store.MIME,
        "source_type": "uploaded",
        "role": "document",
        "project_id": project_id,
        "user_id": owner,
        "retrieval_lane": "project_docs",
        "policy_reason": "project_library",
        "chunk_id": projection.chunk_id(path),
        "chunk_index": list(projection.passages).index(path),
        "chunk_count": len(projection.passages),
        "provenance": {"relation": "project_library", "location": path, **info},
    }


def ranked(
    session,
    vector,
    *,
    owner,
    project_id,
    thread_id,
    query,
    limit,
    budget,
    minimum_score,
):
    """Use existing project vectors as locators only. Never inject stored vector text."""
    if budget <= 0 or limit <= 0 or not _thread(session, owner, project_id, thread_id):
        return []
    if (
        not _links(session, owner, project_id)
        .filter(
            ProjectDocumentLink.is_enabled.is_(True),
            UploadedDocument.embedding_status == Status.READY.value,
        )
        .first()
    ):
        return []
    scope = Scope(session, owner, project_id)
    hits = vector.search(
        query, k=limit * 4, namespace=f"project:{project_id}", user_id=owner
    )
    records = []
    seen = set()
    for hit in hits:
        if float(hit.get("score", 0)) < minimum_score:
            continue
        meta = hit.get("metadata") or {}
        key = meta.get("doc_id")
        if (
            not isinstance(key, str)
            or key in seen
            or not isinstance(meta.get("structured_path"), str)
            or meta.get("user_id") != owner
            or meta.get("project_id") != project_id
        ):
            continue
        try:
            projection = scope.project(key)
        except (OSError, ValueError):
            continue
        if projection.snapshot_id != meta.get("snapshot_id"):
            continue
        record = _record(projection, meta["structured_path"], project_id, owner, budget)
        if record:
            records.append(record)
            seen.add(key)
            if len(records) >= limit:
                break
    return records


def revalidate(session, records, *, owner, project_id, thread_id):
    """A retained result is evidence, never a grant. Drop changed or withdrawn passages."""
    if not _thread(session, owner, project_id, thread_id):
        return []
    scope = Scope(session, owner, project_id)
    current = []
    for record in records:
        try:
            projection = scope.project(record["id"])
            fresh = _record(
                projection,
                record["provenance"]["location"],
                project_id,
                owner,
                len(record["excerpt"]),
            )
        except (OSError, ValueError):
            continue
        if fresh == record:
            current.append(fresh)
    return current


class SelectionError(ValueError):
    """A bounded, public failure reason for a single selected request."""


UNAVAILABLE = "Selected structured document unavailable or ineligible."
EXCLUDED = "Selected structured document excluded by current policy."
INSUFFICIENT = "Insufficient relevant selected evidence within the document budget."
LOST = "Selected structured evidence lost during final revalidation."


def require_policy(provider, source_mode):
    # No new remote disclosure grant is implied by local document selection.
    from guardian.context.retrieval_router_policy import (
        SOURCE_MODE_PROJECT,
        SOURCE_MODE_WORKSPACE,
    )
    from guardian.core.provider_registry import LOCAL_ONLY_PROVIDERS

    if provider not in LOCAL_ONLY_PROVIDERS or source_mode not in (
        SOURCE_MODE_PROJECT,
        SOURCE_MODE_WORKSPACE,
    ):
        raise SelectionError(EXCLUDED)


def eligible_snapshot(session, owner, project_id, thread_id, document_id):
    """Check the current native binding, authorization, ready state and body."""
    if not project_id or not _thread(session, owner, project_id, thread_id):
        raise SelectionError(UNAVAILABLE)
    try:
        body, _ = Scope(session, owner, project_id).read(document_id)
    except (OSError, ValueError) as exc:
        raise SelectionError(UNAVAILABLE) from exc
    return body["snapshot_id"]


def selected_record(session, selection, *, owner, project_id, thread_id, query, budget):
    """Reserve one Project slot. Bound passage inspection independently of top K."""
    if selection.project_id != project_id or not _thread(
        session, owner, project_id, thread_id
    ):
        raise SelectionError(UNAVAILABLE)
    try:
        scope = Scope(session, owner, project_id)
        scope.read(selection.document_id, selection.snapshot_id)
        projection = scope.project(selection.document_id)
    except (OSError, ValueError) as exc:
        raise SelectionError(UNAVAILABLE) from exc

    def words(value):
        return set(re.findall(r"\w+", value.casefold()))

    terms = words(query) - {
        "a",
        "about",
        "an",
        "and",
        "are",
        "for",
        "in",
        "is",
        "of",
        "on",
        "the",
        "this",
        "what",
    }
    best = None
    best_score = (0, 0)
    for path, part in islice(projection.passages.items(), 128):
        # Match canonical labels and values, never vector payloads or JSON field
        # names. Prefer a named field over a coincidental match in a value.
        if path == "title":
            continue
        content = " ".join(
            _json(value)
            for field, value in part.items()
            if field not in {"database", "database_id", "parent", "parent_id"}
        )
        label = (
            part.get("property") or part.get("property_key") or part.get("column") or ""
        )
        score = (len(terms & words(content)), len(terms & words(label)))
        if score <= best_score:
            continue
        record = _record(projection, path, project_id, owner, budget)
        if record and "omitted" not in json.loads(record["excerpt"])["passage"]:
            best, best_score = record, score
    if not best:
        raise SelectionError(INSUFFICIENT)
    return best
