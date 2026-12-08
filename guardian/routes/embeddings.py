"""
Embeddings endpoint for frontend usage.
"""

import hashlib
import logging
import math
import os
import time
from collections import OrderedDict
from threading import Lock
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator

from guardian.core.dependencies import (
    RequestUserScope,
    get_account_user_scope,
    get_vector_store,
    require_account_session,
)
from guardian.embedding_engine import get_embedding

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api",
    tags=["Embeddings"],
    dependencies=[Depends(require_account_session)],
)

MAX_EMBEDDING_ITEMS = 64
MAX_EMBEDDING_TEXT_CHARS = 20_000
MAX_EMBEDDING_AGGREGATE_CHARS = 100_000
EMBEDDING_RATE_LIMIT = 60
EMBEDDING_RATE_WINDOW_SECONDS = 60
_MAX_RATE_BUCKETS = 4_096
_rate_buckets: OrderedDict[str, tuple[int, float]] = OrderedDict()
_rate_buckets_lock = Lock()


class EmbeddingsRequest(BaseModel):
    texts: List[str]
    embedder: Optional[str] = None
    model: Optional[str] = None

    @field_validator("texts")
    @classmethod
    def validate_text_bounds(cls, texts: List[str]) -> List[str]:
        if len(texts) > MAX_EMBEDDING_ITEMS:
            raise ValueError(
                f"texts must contain at most {MAX_EMBEDDING_ITEMS} items"
            )
        if any(len(text) > MAX_EMBEDDING_TEXT_CHARS for text in texts):
            raise ValueError(
                "each text must contain at most "
                f"{MAX_EMBEDDING_TEXT_CHARS} characters"
            )
        if sum(len(text) for text in texts) > MAX_EMBEDDING_AGGREGATE_CHARS:
            raise ValueError(
                "texts must contain at most "
                f"{MAX_EMBEDDING_AGGREGATE_CHARS} aggregate characters"
            )
        return texts


class EmbeddingsResponse(BaseModel):
    provider: str
    model: Optional[str]
    vectors: List[List[float]]


def _enforce_embeddings_rate_limit(owner_user_id: str) -> None:
    """Apply a bounded per-account fixed-window limit before embedding work."""
    normalized_owner = (owner_user_id or "").strip()
    if not normalized_owner:
        raise HTTPException(status_code=401, detail="Account session required")

    bucket_key = hashlib.sha256(normalized_owner.encode("utf-8")).hexdigest()
    now = time.monotonic()
    with _rate_buckets_lock:
        previous = _rate_buckets.pop(bucket_key, None)
        if previous is None:
            count = 0
            window_started = now
        else:
            count, window_started = previous
            if now - window_started >= EMBEDDING_RATE_WINDOW_SECONDS:
                count = 0
                window_started = now

        if count >= EMBEDDING_RATE_LIMIT:
            _rate_buckets[bucket_key] = (count, window_started)
            retry_after = max(
                1,
                math.ceil(
                    EMBEDDING_RATE_WINDOW_SECONDS - (now - window_started)
                ),
            )
            raise HTTPException(
                status_code=429,
                detail="Embeddings request rate limit exceeded",
                headers={"Retry-After": str(retry_after)},
            )

        if previous is None and len(_rate_buckets) >= _MAX_RATE_BUCKETS:
            expired = [
                key
                for key, (_, started) in _rate_buckets.items()
                if now - started >= EMBEDDING_RATE_WINDOW_SECONDS
            ]
            for key in expired:
                _rate_buckets.pop(key, None)
            if len(_rate_buckets) >= _MAX_RATE_BUCKETS:
                raise HTTPException(
                    status_code=503,
                    detail="Embeddings rate limiter unavailable",
                    headers={"Retry-After": str(EMBEDDING_RATE_WINDOW_SECONDS)},
                )

        _rate_buckets[bucket_key] = (count + 1, window_started)


@router.post("/embeddings", response_model=EmbeddingsResponse)
def embeddings(
    body: EmbeddingsRequest,
    account_scope: RequestUserScope = Depends(get_account_user_scope),
) -> EmbeddingsResponse:
    if not body.texts:
        raise HTTPException(status_code=400, detail="texts must not be empty")
    owner_user_id = str(
        account_scope.account_id or account_scope.user_id or ""
    ).strip()
    _enforce_embeddings_rate_limit(owner_user_id)
    raw_embedder = (body.embedder or "").strip()
    provider = raw_embedder.lower()
    env_provider = ""
    allow_dummy = os.getenv(
        "CODEXIFY_ALLOW_EMBEDDINGS_FALLBACK", "0"
    ).lower() in (
        "1",
        "true",
        "yes",
    )
    if not provider:
        env_provider = (
            os.getenv("CODEXIFY_EMBEDDINGS_BACKEND")
            or os.getenv("EMBEDDING_BACKEND")
            or os.getenv("EMBEDDER")
            or ""
        ).strip()
        provider = env_provider.lower()

    if provider in ("", "dummy", "mock", "stub"):
        if not raw_embedder and not allow_dummy and not env_provider:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Embeddings backend is not configured. "
                    "Set embedder=dummy explicitly for mock vectors, or configure a real backend."
                ),
            )
        provider = "dummy"

    try:
        vectors = [
            get_embedding(text, embedder=provider) for text in body.texts
        ]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        items = [
            {
                "text": text,
                "meta": {
                    "source": "api/embeddings",
                    "user_id": owner_user_id,
                },
            }
            for text in body.texts
        ]
        vector_store = get_vector_store()
        vector_store.add_texts(items)
    except Exception as exc:
        logger.warning("[embeddings] vector store ingest failed: %s", str(exc))
    return EmbeddingsResponse(
        provider=provider, model=body.model, vectors=vectors
    )
