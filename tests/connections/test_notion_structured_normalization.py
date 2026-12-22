"""Offline composition proof for native structured content."""

from copy import deepcopy
from dataclasses import asdict

import pytest

from guardian.connections.notion.normalization import normalize
from guardian.services.structured_content import (
    AssetOccurrence,
    Cell,
    Choice,
    DocumentRef,
    Finding,
    TextRun,
)


def text(value, *, bold=False, href=None):
    return {
        "type": "text",
        "plain_text": value,
        "text": {"content": value, "link": {"url": href} if href else None},
        "annotations": {"bold": bold},
        "href": href,
    }


def prop(key, kind, value):
    return {"id": key, "type": kind, kind: value}


def page(key, title, parent=None):
    return {
        "object": "page",
        "id": key,
        "parent": parent,
        "properties": {"Title": prop("title", "title", [text(title)])},
    }


def block(key, kind, payload, *, children=False):
    return {
        "object": "block",
        "id": key,
        "type": kind,
        kind: payload,
        "has_children": children,
    }


def listing(items, size):
    batches = [items[i : i + size] for i in range(0, len(items), size)] or [[]]
    return [
        {
            "results": batch,
            "has_more": i + 1 < len(batches),
            "next_cursor": str(i + 1) if i + 1 < len(batches) else None,
        }
        for i, batch in enumerate(batches)
    ]


def workspace(batch_size=100):
    """Acquired detail, children and query responses from one logical workspace."""
    source = {"type": "data_source_id", "data_source_id": "tasks"}
    parent = {"type": "page_id", "page_id": "manual"}
    record = page("task-a", "Review", source)
    record["properties"].update(
        {
            "Effort": prop("hours", "number", 0),
            "Done": prop("done", "checkbox", False),
            "Estimate": prop("estimate", "number", None),
            "Labels": prop("labels", "multi_select", []),
            "Score": prop("score", "formula", {"type": "number", "number": 17}),
            "Related": prop("links", "relation", [{"id": "absent"}]),
        }
    )
    fields = {
        name: prop(item["id"], item["type"], {})
        for name, item in record["properties"].items()
    }
    fields["Score"]["formula"] = {"expression": "2 + 2"}
    fields["Labels"]["multi_select"] = {
        "options": [{"id": "q", "name": "QA", "color": "green"}]
    }
    fields["Withheld"] = prop("cost", "number", {})
    source_objects = [
        page("manual", "Operations"),
        page("alpha", "Notes", parent),
        page("beta", "Notes", parent),
        {
            "object": "database",
            "id": "db",
            "title": [text("Work")],
            "parent": parent,
            "data_sources": [{"id": "tasks", "name": "Active"}],
        },
        {
            "object": "data_source",
            "id": "tasks",
            "properties": fields,
            "future_view": {"sort": ["hours"]},
        },
    ]
    mention = {
        "type": "mention",
        "plain_text": "Notes",
        "annotations": {"italic": True},
        "mention": {"type": "page", "page": {"id": "beta"}},
    }
    bodies = {
        "manual": [
            block(
                "intro",
                "paragraph",
                {
                    "rich_text": [
                        text("  See ", bold=True),
                        mention,
                        text(" guide\n", href="https://example.org/guide"),
                    ]
                },
            ),
            block("alpha", "child_page", {"title": "Notes"}, children=True),
            block("beta", "child_page", {"title": "Notes"}),
            block(
                "grid",
                "table",
                {"table_width": 2, "has_column_header": True, "has_row_header": False},
                children=True,
            ),
            block("db", "child_database", {"title": "Work"}),
        ],
        "alpha": [
            block(
                "check",
                "to_do",
                {"checked": False, "rich_text": [text(" Inspect ")]},
                children=True,
            )
        ],
        "check": [
            block("sub", "to_do", {"checked": True, "rich_text": [text("Done")]})
        ],
        "beta": [],
        "grid": [
            block("r1", "table_row", {"cells": [[text("Item")], [text("State")]]}),
            block("r2", "table_row", {"cells": [[text("Rotor", bold=True)], []]}),
        ],
        "task-a": [
            block(
                "sample",
                "code",
                {"language": "python", "rich_text": [text("  1 + 1\n")]},
            ),
            block("opaque", "future_diagram", {"layers": [3, 1], "caption": "☄"}),
            block(
                "file1",
                "file",
                {
                    "type": "file",
                    "name": "diagram.pdf",
                    "caption": [text("Fig. 1")],
                    "file": {
                        "url": "https://storage.example/object?X-Amz-Signature=private",
                        "expiry_time": "2030-01-01",
                    },
                },
            ),
        ],
        "task-b": [],
    }
    return {
        "namespace": "selected-workspace",
        "acquired_at": "2026-11-29T12:00:00Z",
        "objects": source_objects,
        "children": {k: listing(v, batch_size) for k, v in bodies.items()},
        "records": {
            "tasks": listing([record, page("task-b", "Publish", source)], batch_size)
        },
    }


def test_workspace_composes_without_losing_order_identity_or_types():
    result = normalize(**workspace())
    docs = result.documents
    assert set(docs) == {"manual", "alpha", "beta", "db", "task-a", "task-b"}
    intro, left, right, grid, database = docs["manual"].body
    assert intro.runs == [
        TextRun("  See ", ("bold",)),
        TextRun("Notes", ("italic",), target=DocumentRef("beta")),
        TextRun(" guide\n", (), href="https://example.org/guide"),
    ]
    assert [left.target, right.target] == [DocumentRef("alpha"), DocumentRef("beta")]
    assert docs["alpha"].title == docs["beta"].title
    (check,) = docs[left.target.source_id].body
    assert check.attributes["checked"] is False
    assert check.children[0].attributes["checked"] is True
    assert docs[right.target.source_id].body == []
    assert grid.attributes == {
        "table_width": 2,
        "has_column_header": True,
        "has_row_header": False,
    }
    assert [row.cells for row in grid.children] == [
        [[TextRun("Item", ())], [TextRun("State", ())]],
        [[TextRun("Rotor", ("bold",))], []],
    ]
    (schema,) = docs[database.target.source_id].schemas
    assert schema.source_id == "tasks"
    assert schema.records == [DocumentRef("task-a"), DocumentRef("task-b")]
    assert [p.key for p in schema.properties] == [
        "title",
        "hours",
        "done",
        "estimate",
        "labels",
        "score",
        "links",
        "cost",
    ]
    assert schema.properties[4].options == (Choice("q", "QA"),)
    row = docs[schema.records[0].source_id]
    assert row.kind == "page"
    assert row.values["hours"] == Cell("number", 0)
    assert type(row.values["hours"].value) is int
    assert row.values["done"].kind == "boolean" and row.values["done"].value is False
    assert row.values["estimate"] == Cell("number", None)
    assert row.values["labels"] == Cell("choices", [])
    assert "cost" not in row.values
    assert row.values["score"] == Cell("computed", Cell("number", 17))
    assert row.values["links"] == Cell("references", [DocumentRef("absent")])
    code, unknown, attachment = row.body
    assert code.runs == [TextRun("  1 + 1\n", ())]
    assert code.attributes["language"] == "python"
    assert unknown.kind == "opaque"
    assert attachment.asset == AssetOccurrence("diagram.pdf", [TextRun("Fig. 1", ())])
    assert result.evidence.namespace == "selected-workspace"
    assert result.evidence.acquired_at == "2026-11-29T12:00:00Z"
    kept = {f.path: f.value for f in result.evidence.preserved}
    assert kept[("objects", "tasks", "properties", "Score", "formula")] == {
        "expression": "2 + 2"
    }
    assert kept[("objects", "tasks", "future_view")] == {"sort": ["hours"]}
    assert kept[(*unknown.path, "future_diagram")] == {"layers": [3, 1], "caption": "☄"}
    assert (
        Finding(
            ("objects", "task-a", "values", "cost"),
            "Declared property absent from record",
        )
        in result.evidence.unavailable
    )
    assert any(
        f.path[-3:] == ("relation", 0, "id") for f in result.evidence.unavailable
    )
    assert (
        Finding((*attachment.path, "file"), "Asset bytes were not acquired")
        in result.evidence.unavailable
    )
    assert any(
        f.path == (*attachment.path, "file", "file", "url")
        for f in result.evidence.excluded
    )
    assert "X-Amz-Signature" not in repr(asdict(result))


def test_replay_and_repagination_produce_identical_native_content_and_evidence():
    capture = workspace()
    original = deepcopy(capture)
    first = normalize(**capture)
    assert capture == original
    assert asdict(first) == asdict(normalize(**capture))
    for size in (1, 2, 3):
        other = workspace(size)
        other["objects"].reverse()
        assert asdict(first) == asdict(normalize(**other))


def test_missing_body_and_truncated_listing_are_distinct_from_empty():
    capture = workspace()
    del capture["children"]["beta"]
    capture["children"]["manual"][-1]["has_more"] = True
    result = normalize(**capture)
    assert result.documents["beta"].body is None
    assert result.documents["task-b"].body == []
    assert (
        Finding(("objects", "manual", "body"), "Listing ends before its terminal page")
        in result.evidence.unavailable
    )
    assert (
        Finding(("objects", "beta", "body"), "Listing was not acquired")
        in result.evidence.unavailable
    )


def test_future_field_keeps_location_and_excludes_credentials_before_preservation():
    capture = workspace()
    payload = capture["children"]["task-a"][0]["results"][1]["future_diagram"]
    payload["nested"] = {
        "data": ["ok"],
        "Authorization": "private-canary",
        "src": "https://files.example/a?access_token=private-canary",
    }
    result = normalize(**capture)
    kept = {f.path: f.value for f in result.evidence.preserved}
    location = ("objects", "task-a", "body", 1, "future_diagram")
    assert kept[location]["nested"] == {"data": ["ok"]}
    assert {f.path for f in result.evidence.excluded} >= {
        (*location, "nested", "Authorization"),
        (*location, "nested", "src"),
    }
    assert "private-canary" not in repr(result)


def test_conflicting_document_identity_fails_before_any_result_is_returned():
    capture = workspace()
    capture["objects"].append(page("task-a", "The wrong record"))
    with pytest.raises(ValueError, match="Conflicting acquired objects"):
        normalize(**capture)


def test_missing_identities_remain_evidence_and_never_create_document_ids():
    capture = workspace()
    row = capture["records"]["tasks"][0]["results"][0]
    del row["id"]
    del capture["children"]["task-a"]
    result = normalize(**capture)
    assert "task-a" not in result.documents
    assert result.documents["db"].schemas[0].records == [DocumentRef("task-b")]
    path = ("schemas", "tasks", "records", 0)
    assert Finding(path, "Document identity unavailable") in result.evidence.unavailable
    assert any(
        f.path == path and f.value["object"] == "page"
        for f in result.evidence.preserved
    )


def test_contradictory_parent_is_not_translated_into_table_membership():
    capture = workspace()
    capture["records"]["tasks"][0]["results"][0]["parent"]["data_source_id"] = "other"
    with pytest.raises(ValueError, match="parent disagrees"):
        normalize(**capture)


def test_withheld_formula_result_retains_definition_and_classifies_behavior():
    capture = workspace()
    score = capture["records"]["tasks"][0]["results"][0]["properties"]["Score"]
    del score["formula"]["number"]
    result = normalize(**capture)
    assert "score" not in result.documents["task-a"].values
    path = ("objects", "tasks", "properties", "Score", "formula")
    assert Finding(path, "Computation is not executed") in result.evidence.unsupported
    assert any(
        f.path == path and f.value == {"expression": "2 + 2"}
        for f in result.evidence.preserved
    )
    assert any(
        f.path[-2:] == ("formula", "number") for f in result.evidence.unavailable
    )


def test_overlapping_page_detail_and_query_reuse_one_record_document():
    capture = workspace()
    row = capture["records"]["tasks"][0]["results"][0]
    capture["objects"].append(dict(reversed(list(deepcopy(row).items()))))
    result = normalize(**capture)
    assert result.documents["db"].schemas[0].records.count(DocumentRef("task-a")) == 1
    assert result.documents["task-a"].body[0].source_id == "sample"
    row["properties"]["Effort"]["number"] = False
    with pytest.raises(ValueError, match="Conflicting acquired objects"):
        normalize(**capture)
