import os

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute
from pydantic import ValidationError

import guardian.embedding_engine as embedding_engine
from guardian.core import dependencies as core_dependencies
from guardian.core.dependencies import (
    get_account_user_scope,
    require_account_session,
)
from guardian.routes import embeddings as embeddings_route

VALID_KEY = os.environ["GUARDIAN_API_KEY"]


class _FakeEmbedding:
    def tolist(self) -> list[float]:
        return [0.125, 0.875]


class _FakeLocalModel:
    def encode(self, text: str, normalize_embeddings: bool = True):
        assert normalize_embeddings is True
        assert text
        return _FakeEmbedding()


class _RecordingVectorStore:
    created: list["_RecordingVectorStore"] = []

    def __init__(self) -> None:
        self.items: list[dict[str, object]] = []
        self.__class__.created.append(self)

    def add_texts(self, items):
        self.items.extend(items)
        return len(items)


def test_embeddings_endpoint_contract(client):
    payload = {
        "texts": ["hello embeddings"],
        "embedder": "dummy",
        "model": "unit",
    }
    response = client.post(
        "/api/embeddings",
        headers={"X-API-Key": VALID_KEY},
        json=payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "dummy"
    assert data["model"] == "unit"
    assert isinstance(data["vectors"], list)
    assert len(data["vectors"]) == 1
    assert isinstance(data["vectors"][0], list)
    assert len(data["vectors"][0]) > 0
    assert isinstance(data["vectors"][0][0], float)


def test_embeddings_endpoint_minimal_payload(client, monkeypatch):
    monkeypatch.delenv("CODEXIFY_ALLOW_EMBEDDINGS_FALLBACK", raising=False)
    monkeypatch.delenv("CODEXIFY_EMBEDDINGS_BACKEND", raising=False)
    monkeypatch.delenv("EMBEDDING_BACKEND", raising=False)
    monkeypatch.delenv("EMBEDDER", raising=False)
    payload = {"texts": ["hello embeddings"]}
    response = client.post(
        "/api/embeddings",
        headers={"X-API-Key": VALID_KEY},
        json=payload,
    )
    assert response.status_code == 503
    assert "Embeddings backend is not configured" in response.json()["detail"]


def test_embeddings_endpoint_allows_dummy_fallback(client, monkeypatch):
    monkeypatch.setenv("CODEXIFY_ALLOW_EMBEDDINGS_FALLBACK", "1")
    monkeypatch.delenv("CODEXIFY_EMBEDDINGS_BACKEND", raising=False)
    monkeypatch.delenv("EMBEDDING_BACKEND", raising=False)
    monkeypatch.delenv("EMBEDDER", raising=False)
    payload = {"texts": ["hello embeddings"]}
    response = client.post(
        "/api/embeddings",
        headers={"X-API-Key": VALID_KEY},
        json=payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "dummy"
    assert data["model"] is None
    assert isinstance(data["vectors"], list)
    assert len(data["vectors"]) == 1


def test_embeddings_endpoint_allows_stub_alias(client, monkeypatch):
    monkeypatch.delenv("CODEXIFY_ALLOW_EMBEDDINGS_FALLBACK", raising=False)
    monkeypatch.delenv("CODEXIFY_EMBEDDINGS_BACKEND", raising=False)
    monkeypatch.setenv("EMBEDDING_BACKEND", "stub")
    monkeypatch.delenv("EMBEDDER", raising=False)
    payload = {"texts": ["hello embeddings"]}
    response = client.post(
        "/api/embeddings",
        headers={"X-API-Key": VALID_KEY},
        json=payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "dummy"


@pytest.mark.parametrize("backend_value", ["local", "local_api"])
def test_embeddings_endpoint_accepts_local_backends(
    client,
    monkeypatch,
    backend_value,
):
    monkeypatch.setattr(_RecordingVectorStore, "created", [])
    monkeypatch.delenv("CODEXIFY_ALLOW_EMBEDDINGS_FALLBACK", raising=False)
    monkeypatch.delenv("CODEXIFY_EMBEDDINGS_BACKEND", raising=False)
    monkeypatch.delenv("EMBEDDER", raising=False)
    monkeypatch.setenv("EMBEDDING_BACKEND", backend_value)
    monkeypatch.setenv("LOCAL_EMBED_MODEL", "/models/bge-large-en-v1.5")
    monkeypatch.setattr(
        embedding_engine,
        "_get_bge_model",
        lambda *args, **kwargs: _FakeLocalModel(),
    )
    # get_vector_store uses the dependencies module's cached instance and constructor.
    monkeypatch.setattr(core_dependencies, "_vector_store", None)
    monkeypatch.setattr(core_dependencies, "VectorStore", _RecordingVectorStore)

    payload = {"texts": ["hello embeddings"], "model": "unit"}
    response = client.post(
        "/api/embeddings",
        headers={"X-API-Key": VALID_KEY},
        json=payload,
    )

    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == backend_value
    assert data["model"] == "unit"
    assert data["vectors"] == [[0.125, 0.875]]
    assert len(_RecordingVectorStore.created) == 1
    assert _RecordingVectorStore.created[0].items == [
        {
            "text": "hello embeddings",
            "meta": {
                "source": "api/embeddings",
                "user_id": "local",
            },
        }
    ]


def test_embeddings_route_requires_account_scope():
    route = next(
        route
        for route in embeddings_route.router.routes
        if isinstance(route, APIRoute) and route.path == "/api/embeddings"
    )
    dependencies = {dependency.call for dependency in route.dependant.dependencies}

    assert require_account_session in dependencies
    assert get_account_user_scope in dependencies


@pytest.mark.parametrize(
    "texts",
    [
        ["item"] * (embeddings_route.MAX_EMBEDDING_ITEMS + 1),
        ["x" * (embeddings_route.MAX_EMBEDDING_TEXT_CHARS + 1)],
        [
            "x" * embeddings_route.MAX_EMBEDDING_TEXT_CHARS
            for _ in range(
                embeddings_route.MAX_EMBEDDING_AGGREGATE_CHARS
                // embeddings_route.MAX_EMBEDDING_TEXT_CHARS
                + 1
            )
        ],
    ],
    ids=["item-count", "item-length", "aggregate-length"],
)
def test_embeddings_request_rejects_resource_excess(texts):
    with pytest.raises(ValidationError):
        embeddings_route.EmbeddingsRequest(texts=texts, embedder="dummy")


def test_embeddings_rate_limit_is_per_account(monkeypatch):
    embeddings_route._rate_buckets.clear()
    monkeypatch.setattr(embeddings_route.time, "monotonic", lambda: 100.0)

    for _ in range(embeddings_route.EMBEDDING_RATE_LIMIT):
        embeddings_route._enforce_embeddings_rate_limit("account-a")
    embeddings_route._enforce_embeddings_rate_limit("account-b")

    with pytest.raises(HTTPException) as error:
        embeddings_route._enforce_embeddings_rate_limit("account-a")

    assert error.value.status_code == 429
    assert error.value.headers == {"Retry-After": "60"}
    embeddings_route._rate_buckets.clear()
