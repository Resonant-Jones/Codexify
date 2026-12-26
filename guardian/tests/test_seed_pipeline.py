from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

from guardian.runtime.ingest.seed_pipeline import seed_global_system_docs


class _FakeVectorStore:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add_texts(self, items: list[dict[str, Any]]) -> int:
        self.items.extend(items)
        return len(items)


class _FakeScalarResult:
    def __init__(self, docs: list[Any]) -> None:
        self._docs = docs

    def all(self) -> list[Any]:
        return list(self._docs)


class _FakeSession:
    def __init__(self, docs: list[Any]) -> None:
        self._docs = docs

    def scalars(self, _stmt: Any) -> _FakeScalarResult:
        return _FakeScalarResult(self._docs)

    def __enter__(self) -> _FakeSession:
        return self

    def __exit__(self, exc_type, exc, tb) -> Literal[False]:
        return False


class _FakeSessionFactory:
    def __init__(self, docs: list[Any]) -> None:
        self._docs = docs

    def __call__(self) -> _FakeSession:
        return _FakeSession(self._docs)


def test_seed_global_system_docs_indexes_global_docs() -> None:
    docs = [
        SimpleNamespace(
            id=1,
            scope="global",
            is_enabled=True,
            slug="builtin-help",
            title="Built-in Help",
            content="Use /help to inspect supported commands.",
            owner_user_id=None,
            project_id=None,
        )
    ]
    fake_store = _FakeVectorStore()

    summary = seed_global_system_docs(
        fake_store, session_factory=_FakeSessionFactory(docs)
    )

    assert summary["seeded"] == 1
    assert summary["candidate_count"] == 1
    assert fake_store.items == [
        {
            "id": "system-doc:1",
            "text": "Use /help to inspect supported commands.",
            "meta": {
                "namespace": "system_docs:global",
                "source": "system_doc",
                "scope": "global",
                "doc_id": 1,
                "slug": "builtin-help",
                "title": "Built-in Help",
                "owner_user_id": None,
                "project_id": None,
                "is_enabled": True,
            },
        }
    ]


def test_seed_global_system_docs_includes_backend_builtin_help_asset(
    tmp_path: Path,
) -> None:
    asset_path = tmp_path / "codexify-guide.md"
    asset_path.write_text("Builtin help content", encoding="utf-8")
    fake_store = _FakeVectorStore()

    summary = seed_global_system_docs(
        fake_store,
        session_factory=_FakeSessionFactory([]),
        builtin_help_path=asset_path,
    )

    assert summary["seeded"] == 1
    assert summary["candidate_count"] == 1
    assert fake_store.items == [
        {
            "id": "system-doc:builtin-help",
            "text": "Builtin help content",
            "meta": {
                "namespace": "system_docs:global",
                "source": "builtin_help_asset",
                "scope": "global",
                "doc_id": "builtin-help",
                "slug": "builtin-help",
                "title": "Codexify Guide",
                "asset_path": str(asset_path),
                "is_enabled": True,
            },
        }
    ]


def test_deferred_global_index_preserves_source_without_vector_access(monkeypatch, tmp_path):
    from guardian.runtime.ingest import seed_pipeline

    def forbidden():
        raise AssertionError("must not construct an embedder")

    monkeypatch.setattr(seed_pipeline, "get_vector_store", forbidden)
    doc = SimpleNamespace(id=2, scope="global", is_enabled=True, slug="independent",
                          title="Source", content="Canonical", owner_user_id=None, project_id=None)
    guide = tmp_path / "guide.md"
    guide.write_text("Help", encoding="utf-8")
    result = seed_global_system_docs(
        session_factory=_FakeSessionFactory([doc]), builtin_help_path=guide, defer_indexing=True,
    )
    assert result["seeded"] == 0 and result["candidate_count"] == 2
    assert result["indexing_deferred"] is True
    assert doc.content == "Canonical" and guide.read_text(encoding="utf-8") == "Help"
    store = _FakeVectorStore()
    seed_global_system_docs(store, session_factory=_FakeSessionFactory([doc]),
                            builtin_help_path=guide, defer_indexing=True)
    assert store.items == []
