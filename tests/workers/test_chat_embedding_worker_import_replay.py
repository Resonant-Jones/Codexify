from __future__ import annotations

from guardian.queue.redis_queue import CHAT_IMPORT_EMBED_TASK_TYPE
from guardian.vector.store import VectorStore
from guardian.workers import chat_embedding_worker


class _Store:
    def __init__(self):
        self.items = []

    def add_texts(self, items):
        self.items.extend(items)
        return len(items)


def test_import_embedding_redelivery_uses_one_canonical_vector_id(monkeypatch):
    store = _Store()
    db = object()
    statuses = []
    monkeypatch.setattr(
        chat_embedding_worker,
        "_load_message",
        lambda _db, _message_id: {
            "id": 42,
            "thread_id": 7,
            "role": "assistant",
            "content": "imported assistant marker",
            "extra_meta": {"embedding_status": "pending"},
        },
    )
    monkeypatch.setattr(
        chat_embedding_worker,
        "_update_embedding_status",
        lambda _db, _message_id, **kwargs: statuses.append(kwargs["status"]),
    )
    payload = {
        "type": CHAT_IMPORT_EMBED_TASK_TYPE,
        "message_id": 42,
        "thread_id": 7,
        "role": "assistant",
        "content": "imported assistant marker",
        "meta": {
            "user_id": "account-a",
            "source_thread_id": "source-1",
            "source_message_id": "source-message-1",
        },
    }

    assert chat_embedding_worker.process_chat_embed_task(
        payload, vector_store=store, db=db
    )
    assert chat_embedding_worker.process_chat_embed_task(
        payload, vector_store=store, db=db
    )
    assert [item["id"] for item in store.items] == [
        "chat-import-message:42",
        "chat-import-message:42",
    ]
    assert all(
        item["meta"]["user_id"] == "account-a"
        and item["meta"]["source_message_id"] == "source-message-1"
        for item in store.items
    )
    assert statuses == ["processing", "ready", "processing", "ready"]

    class _Embedder:
        def __init__(self):
            self.ids = []

        def embed_and_index(self, _texts, *, metadatas, ids):
            self.ids.append((ids, metadatas[0]["source_message_id"]))

    # Build the store through its real constructor so the embedder lock and
    # runtime resolution are the production ones; only the native embedder is
    # replaced by a recording double.
    monkeypatch.setenv("CODEXIFY_VECTOR_STORE", "chroma")
    chroma_store = VectorStore(initialize_embedder=False)
    chroma_store.embedder = _Embedder()
    for item in store.items:
        chroma_store.add_texts([item])
    assert chroma_store.embedder.ids == [
        (["chat-import-message:42"], "source-message-1"),
        (["chat-import-message:42"], "source-message-1"),
    ]


def test_ordinary_chat_embedding_keeps_existing_vector_id_behavior(monkeypatch):
    store = _Store()
    monkeypatch.setattr(chat_embedding_worker, "_load_message", lambda *_args: None)
    assert chat_embedding_worker.process_chat_embed_task(
        {"content": "ordinary chat", "thread_id": 9, "role": "user"},
        vector_store=store,
        db=object(),
    )
    assert "id" not in store.items[0]


def test_shared_collection_uses_persisted_message_and_thread_owners(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from guardian.core import chat_completion_service as completion
    from guardian.workers.embedding_backfill_worker import embed_and_persist

    monkeypatch.setenv("CODEXIFY_CHROMA_HOST", "chroma")
    monkeypatch.setenv("CODEXIFY_SINGLE_USER_ID", "other-account")
    store = _Store()
    message = {
        "id": 4,
        "thread_id": 7,
        "role": "user",
        "user_id": "owner",
        "content": "canonical",
        "created_at": datetime.now(timezone.utc),
        "extra_meta": {},
    }
    monkeypatch.setattr(
        chat_embedding_worker,
        "_load_message",
        lambda db, key: message if key == "4" else None,
    )
    monkeypatch.setattr(
        chat_embedding_worker, "_update_embedding_status", lambda *a, **kw: None
    )
    for key in (4, 5):
        assert chat_embedding_worker.process_chat_embed_task(
            {
                "message_id": key,
                "content": "stale",
                "thread_id": 17,
                "meta": {"user_id": "other-account"},
            },
            vector_store=store,
            db=object(),
        ) is (key == 4)
    assert store.items[0]["text"] == "canonical"
    embed_and_persist([SimpleNamespace(**message)], store, False, "mock")
    monkeypatch.setattr(completion.dependencies, "_vector_store", store)
    monkeypatch.setattr(
        completion.dependencies,
        "chatlog_db",
        SimpleNamespace(
            get_chat_thread=lambda key: {"user_id": "owner"} if key == 7 else None
        ),
    )
    completion._embed_message(7, "assistant", "reply", 6)
    completion._embed_message(17, "assistant", "unowned", 7)
    assert len(store.items) == 3
    assert all(item["meta"]["thread_id"] == 7 for item in store.items)
    assert all(item["meta"]["user_id"] == "owner" for item in store.items)
