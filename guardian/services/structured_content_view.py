"""Read-only view over verified v1 bodies. Never return opaque source evidence."""

from urllib.parse import urlsplit

from pydantic import BaseModel

from guardian.db.models import StructuredSnapshot
from guardian.protocol_tokens import AttachmentCustodyState
from guardian.services import structured_attachment_store as custody
from guardian.services import structured_content_store as store

PAGE_SIZE = 25


class Target(BaseModel):
    id: str
    title: str


class Run(BaseModel):
    text: str | None
    marks: list[str]
    href: str | None
    link: bool
    target: Target | None


class Attachment(BaseModel):
    document_id: str
    key: str
    name: str
    caption: list[Run]
    state: AttachmentCustodyState
    mime: str | None


class Block(BaseModel):
    kind: str
    runs: list[Run]
    target: Target | None
    label: str | None
    level: int | None
    checked: bool | None
    column_header: bool
    row_header: bool
    asset: Attachment | None
    cells: list[list[Run]]
    children: list["Block"]


class Cell(BaseModel):
    kind: str
    value: str | bool | float | int | None = None
    runs: list[Run] | None = None
    links: list[Target | None] | None = None
    files: list[Attachment] | None = None


class Column(BaseModel):
    name: str
    kind: str


class Record(BaseModel):
    page: Target | None
    cells: list[Cell]


class Table(BaseModel):
    columns: list[Column]
    total: int | None
    records: list[Record]


class DocumentView(Target):
    kind: str
    blocks: list[Block] | None
    tables: list[Table]
    provider: str
    captured: str
    complete: bool
    preserved: int
    unavailable: int
    unsupported: int
    page_size: int


def title(body):
    doc = body["document"]
    name = "".join(run["text"] or "" for run in doc["title"] or [])
    return name.strip() or f"Untitled {doc['kind']}"


def external_url(url):
    if isinstance(url, str):
        try:
            parts = urlsplit(url)
            if (
                parts.scheme in ("http", "https")
                and parts.hostname
                and parts.username is None
            ):
                return url
        except ValueError:
            pass
    return None


def view(request, db, storage, document_id, offset):
    body = store.read_document(request, db, document_id, storage=storage)
    owner = store.authenticated_owner(request)
    with db.get_session() as session:
        snapshot = session.get(StructuredSnapshot, body["snapshot_id"])
        if snapshot is None or snapshot.user_id != owner:
            raise PermissionError
        receipt = snapshot.receipt
    doc = body["document"]
    evidence = body["evidence"]
    cache = {document_id: body}

    def resolve(ref):
        key = ref and ref["document_id"]
        if not key:
            return None
        if key not in cache:
            try:
                other = store.read_document(request, db, key, storage=storage)
                cache[key] = (
                    other if other["snapshot_id"] == body["snapshot_id"] else None
                )
            except (PermissionError, ValueError, OSError):
                cache[key] = None
        resolved = cache[key]
        if resolved is None or resolved["document"]["source_id"] != ref["source_id"]:
            return None
        return Target(id=key, title=title(resolved))

    def runs(items):
        return [
            Run(
                text=item["text"],
                marks=item["marks"],
                href=external_url(item["href"]) if not item["target"] else None,
                link=item["target"] is not None,
                target=resolve(item["target"]),
            )
            for item in items or []
        ]

    def asset(parent, item):
        occurrence, state, mime = custody.describe_occurrence(
            request, db, parent, tuple(item["occurrence_path"])
        )
        return Attachment(
            document_id=parent["document_id"],
            key=occurrence.path_hash,
            state=state,
            mime=mime,
            name=item["filename"] or "Attachment",
            caption=runs(item["caption"]),
        )

    def block(item):
        attrs = item["attributes"]
        return Block(
            kind=item["kind"],
            runs=runs(item["runs"]),
            target=resolve(item["target"]),
            label=attrs.get("title") or attrs.get("language"),
            level=attrs.get("level"),
            checked=attrs.get("checked"),
            column_header=bool(attrs.get("has_column_header")),
            row_header=bool(attrs.get("has_row_header")),
            asset=asset(body, item["asset"]) if item["asset"] else None,
            cells=[runs(c) for c in item["cells"] or []],
            children=[block(c) for c in item["children"] or []],
        )

    def cell(parent, item):
        if item is None:
            return Cell(kind="unavailable")
        kind, value = item["kind"], item["value"]
        if value is None:
            return Cell(kind=kind)
        if kind in ("computed", "aggregate"):
            return cell(parent, value)
        if kind in ("title", "text") and isinstance(value, list):
            return Cell(kind=kind, runs=runs(value))
        if kind == "references":
            return Cell(kind=kind, links=[resolve(ref) for ref in value])
        if kind == "files":
            return Cell(kind=kind, files=[asset(parent, f) for f in value])
        if kind in ("choice", "choices"):
            options = [value] if kind == "choice" else value
            value = ", ".join(o["label"] or o["key"] or "Unavailable" for o in options)
        if kind == "date_range":
            dates = " – ".join(v for v in (value["start"], value["end"]) if v)
            value = f"{dates} ({value['timezone']})" if value["timezone"] else dates
        return Cell(kind=kind, value=value)

    tables = []
    for schema in doc["schemas"]:
        props = schema["properties"]
        refs = schema["records"]
        rows = []
        for ref in (refs or [])[offset : offset + PAGE_SIZE]:
            page = resolve(ref)
            cells = []
            if page:
                parent = cache[page.id]
                cells = [
                    cell(parent, parent["document"]["values"].get(p["key"]))
                    for p in props
                ]
            rows.append(Record(page=page, cells=cells))
        tables.append(
            Table(
                columns=[Column(**p) for p in props],
                records=rows,
                total=None if refs is None else len(refs),
            )
        )
    return DocumentView(
        id=document_id,
        title=title(body),
        kind=doc["kind"],
        blocks=None if doc["body"] is None else [block(b) for b in doc["body"]],
        tables=tables,
        provider=receipt["provider"],
        captured=receipt["acquired_at"],
        complete=body["coverage"]["capture_complete"],
        page_size=PAGE_SIZE,
        preserved=len(evidence.get("preserved", [])),
        unavailable=len(evidence.get("unavailable", [])),
        unsupported=len(evidence.get("unsupported", [])),
    )


def attachment(request, db, storage, document_id, key):
    body = store.read_document(request, db, document_id, storage=storage)
    for path, _ in custody.occurrences(body["document"]):
        occurrence = custody.Occurrence(body["snapshot_id"], document_id, path)
        if occurrence.path_hash == key:
            _, _, mime = custody.describe_occurrence(request, db, body, path)
            if mime:
                return custody.read_attachment(request, db, storage, occurrence), mime
    raise PermissionError
