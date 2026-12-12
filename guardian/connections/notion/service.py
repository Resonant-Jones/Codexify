"""Small, bounded Notion read adapter.

Only provider translation belongs here. It never persists retrieved content,
creates embeddings, or calls the historical connector subsystem.
"""

from __future__ import annotations

import http.client
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal
from urllib.parse import quote, unquote
from uuid import UUID

import requests

from guardian.protocol_tokens import ConnectionCapability

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_API_VERSION = "2026-03-11"
REQUEST_TIMEOUT_SECONDS = 15
MAX_SEARCH_RESULTS = 50
MAX_BLOCKS = 200
MAX_BLOCK_DEPTH = 2
MAX_CONTENT_CHARS = 50_000
MAX_BLOCK_REQUESTS = 20


class NotionError(RuntimeError):
    error_code = "notion_provider_error"


class NotionNotConfiguredError(NotionError):
    error_code = "notion_not_configured"


class NotionAuthorizationError(NotionError):
    error_code = "notion_authorization_failed"


class NotionTransportError(NotionError):
    error_code = "notion_transport_error"


class NotionProviderError(NotionError):
    error_code = "notion_provider_error"


class NotionObjectNotFoundError(NotionProviderError):
    error_code = "notion_object_not_found"


def _retrieved_at() -> str:
    return datetime.now(timezone.utc).isoformat()


def _rich_text_text(value: Any) -> str:
    if not isinstance(value, list):
        return ""
    parts = [
        str(item.get("plain_text") or "") for item in value if isinstance(item, dict)
    ]
    return "".join(parts).strip()


def _page_title(page: dict[str, Any]) -> str:
    properties = page.get("properties")
    if isinstance(properties, dict):
        for property_value in properties.values():
            if not isinstance(property_value, dict):
                continue
            if property_value.get("type") == "title":
                title = _rich_text_text(property_value.get("title"))
                if title:
                    return title
    return "Untitled"


def _parent_metadata(page: dict[str, Any]) -> dict[str, Any] | None:
    parent = page.get("parent")
    if not isinstance(parent, dict):
        return None
    allowed = {
        key: str(value)
        for key, value in parent.items()
        if key in {"type", "page_id", "database_id", "data_source_id"}
        and isinstance(value, (str, int))
    }
    return allowed or None


def _provenance(page: dict[str, Any], retrieved_at: str) -> dict[str, Any]:
    return {
        "source_system": "notion",
        "provider": "notion",
        "external_object_id": str(page.get("id") or ""),
        "object_type": str(page.get("object") or "page"),
        "title": _page_title(page),
        "external_url": str(page.get("url") or "") or None,
        "retrieved_at": retrieved_at,
    }


def _normalize_search_page(page: dict[str, Any], retrieved_at: str) -> dict[str, Any]:
    provenance = _provenance(page, retrieved_at)
    return {
        **provenance,
        "parent": _parent_metadata(page),
        "created_at": page.get("created_time"),
        "last_edited_at": page.get("last_edited_time"),
        # Notion search does not guarantee a content snippet. A bounded title
        # is still enough to select the explicit object for content_read.
        "preview": provenance["title"][:512],
    }


def _block_text(block: dict[str, Any]) -> str:
    block_type = str(block.get("type") or "")
    payload = block.get(block_type)
    if not isinstance(payload, dict):
        return ""
    rich_text = _rich_text_text(payload.get("rich_text"))
    if rich_text:
        return rich_text
    if block_type in {"child_page", "child_database"}:
        return str(payload.get("title") or "").strip()
    if block_type == "bookmark":
        return str(payload.get("caption") or "").strip()
    return ""


@dataclass(frozen=True)
class SourceRead:
    """One fixed-host read. Cursors and property IDs never select a host."""

    kind: Literal[
        "page", "block", "database", "data_source", "children", "records", "property"
    ]
    object_id: str
    property_id: str | None = None


class SourceHTTPError(NotionError):
    def __init__(self, status: int):
        super().__init__("Notion source read failed")
        self.status = status


class NotionClient:
    """Thin client for the Notion read endpoints used by this connection."""

    def __init__(self, integration_token: str) -> None:
        self._integration_token = integration_token

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._integration_token}",
            "Notion-Version": NOTION_API_VERSION,
            "Content-Type": "application/json",
        }

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            response = requests.request(
                method,
                f"{NOTION_API_BASE}{path}",
                headers=self._headers,
                json=json,
                params=params,
                timeout=REQUEST_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise NotionTransportError("Notion request could not be completed") from exc

        if response.status_code in {401, 403}:
            raise NotionAuthorizationError("Notion rejected the configured credential")
        if response.status_code == 404:
            raise NotionObjectNotFoundError("Requested Notion object was not found")
        if response.status_code >= 300:
            raise NotionProviderError("Notion returned an unsuccessful response")
        try:
            payload = response.json()
        except ValueError as exc:
            raise NotionProviderError("Notion returned an invalid response") from exc
        if not isinstance(payload, dict):
            raise NotionProviderError("Notion returned an invalid response")
        return payload

    def read_source(
        self,
        read: SourceRead,
        cursor: str | None,
        *,
        deadline: float,
        charge_bytes: Callable[[int], None],
    ) -> dict[str, Any]:
        """Read one unflattened object or list page within the capture budget."""
        ident = str(UUID(read.object_id))
        paths = {
            "page": f"/pages/{ident}",
            "database": f"/databases/{ident}",
            "data_source": f"/data_sources/{ident}",
            "records": f"/data_sources/{ident}/query",
            "children": f"/blocks/{ident}/children",
        }
        if read.kind == "property":
            prop = unquote(read.property_id or "")
            if not prop or prop in (".", "..") or len(prop) > 512:
                raise ValueError("Invalid Notion property identity")
            path = f"/pages/{ident}/properties/{quote(prop, safe='')}"
        else:
            path = paths[read.kind]
        query = (
            {"page_size": 100}
            if read.kind in ("records", "children", "property")
            else {}
        )
        if cursor is not None:
            query["start_cursor"] = cursor
        post = read.kind == "records"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Acquisition deadline reached")
        body = bytearray()
        try:
            with requests.request(
                "POST" if post else "GET",
                NOTION_API_BASE + path,
                headers=self._headers,
                json=query if post else None,
                params=None if post else query,
                timeout=min(REQUEST_TIMEOUT_SECONDS, remaining),
                allow_redirects=False,
                stream=True,
            ) as response:
                if response.status_code != 200:
                    raise SourceHTTPError(response.status_code)
                for chunk in response.iter_content(8192):
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Acquisition deadline reached")
                    charge_bytes(len(chunk))
                    body.extend(chunk)
        except requests.RequestException:
            raise NotionTransportError("Notion source read failed") from None
        payload = json.loads(body)
        if not isinstance(payload, dict):
            raise ValueError("Invalid Notion response")
        return payload

    def read_attachment_owner(self, read: SourceRead, budget, *, open_tls) -> dict:
        """One authenticated renewal on the fixed API. No URL supplied by a document."""
        resources = {"page": "pages", "block": "blocks"}
        path = f"/v1/{resources[read.kind]}/{UUID(read.object_id)}"
        host = "api.notion.com"
        # Credentials are server-owned; reject any malformed header value.
        token = self._integration_token
        if (
            not token.isascii()
            or not token
            or any(not 33 <= ord(c) <= 126 for c in token)
        ):
            raise NotionAuthorizationError("Invalid Notion credential")
        message = (
            f"GET {path} HTTP/1.1\r\nHost: {host}\r\nAuthorization: Bearer {token}\r\n"
            f"Notion-Version: {NOTION_API_VERSION}\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n"
        )
        with open_tls(host, budget) as tls:
            tls.sendall(message.encode("ascii"))
            with http.client.HTTPResponse(tls) as response:
                response.begin()
                if response.status != 200:
                    raise SourceHTTPError(response.status)
                if response.getheader("Content-Encoding", "identity") != "identity":
                    raise NotionProviderError("Invalid renewal response")
                body = bytearray()
                while chunk := response.read(8192):
                    budget.charge(len(chunk))
                    if len(body) + len(chunk) > 1024 * 1024:
                        raise NotionProviderError("Renewal metadata exceeds limit")
                    body.extend(chunk)
                if response.length:
                    raise NotionProviderError("Incomplete renewal response")
        result = json.loads(body)
        if not isinstance(result, dict):
            raise NotionProviderError("Invalid renewal response")
        return result

    def validate(self) -> None:
        # Search is a low-cost, read-only request that validates the actual
        # integration scope without assuming a global database identifier.
        self._request_json("POST", "/search", json={"page_size": 1})

    @staticmethod
    def _import_roots(items: list) -> list[dict[str, str]]:
        # This API version discovers data sources. Only a provider-identified
        # containing database is selectable, never a guessed database ID.
        roots = {}
        for item in items:
            if (
                not isinstance(item, dict)
                or item.get("archived")
                or item.get("in_trash")
            ):
                continue
            kind = item.get("object")
            if kind == "page":
                ident, title = item.get("id"), _page_title(item)
            elif kind == "data_source":
                parent = item.get("parent")
                if not isinstance(parent, dict) or parent.get("type") != "database_id":
                    continue
                kind, ident = "database", parent.get("database_id")
                title = _rich_text_text(item.get("title")) or "Untitled source"
            else:
                continue
            try:
                key = str(UUID(str(ident)))
            except ValueError:
                continue
            roots.setdefault(
                (kind, key), {"kind": kind, "object_id": key, "title": title[:512]}
            )
        return list(roots.values())

    def search(
        self, *, query: str, cursor: str | None, limit: int, for_import: bool = False
    ) -> dict[str, Any]:
        page_size = min(max(int(limit), 1), MAX_SEARCH_RESULTS)
        payload: dict[str, Any] = {
            "query": query,
            "page_size": page_size,
        }
        if not for_import:
            payload["filter"] = {"property": "object", "value": "page"}
        if cursor:
            payload["start_cursor"] = cursor
        response = self._request_json("POST", "/search", json=payload)
        retrieved_at = _retrieved_at()
        raw_results = response.get("results")
        if not isinstance(raw_results, list):
            raise NotionProviderError("Notion returned invalid search results")
        results = (
            self._import_roots(raw_results[:page_size])
            if for_import
            else [
                _normalize_search_page(item, retrieved_at)
                for item in raw_results
                if isinstance(item, dict) and item.get("object") == "page"
            ][:page_size]
        )
        return {
            "connection_id": "notion",
            "capability": ConnectionCapability.CONTENT_SEARCH.value,
            "results": results,
            "next_cursor": (
                str(response.get("next_cursor"))
                if response.get("has_more") and response.get("next_cursor")
                else None
            ),
            "retrieved_at": retrieved_at,
        }

    def _block_children(
        self,
        block_id: str,
        *,
        depth: int,
        collected: list[dict[str, Any]],
        budget: list[int],
    ) -> bool:
        """Return whether any content was omitted by a bounded traversal."""
        truncated = False
        seen_cursors: set[str] = set()
        cursor: str | None = None
        while len(collected) < MAX_BLOCKS:
            if budget[0] <= 0:
                return True
            budget[0] -= 1
            params: dict[str, Any] = {
                "page_size": min(100, MAX_BLOCKS - len(collected)),
            }
            if cursor:
                params["start_cursor"] = cursor
            response = self._request_json(
                "GET", f"/blocks/{block_id}/children", params=params
            )
            rows = response.get("results")
            if not isinstance(rows, list):
                raise NotionProviderError("Notion returned invalid block content")
            for block in rows:
                if not isinstance(block, dict):
                    continue
                if len(collected) >= MAX_BLOCKS:
                    return True
                collected.append(block)
                if block.get("has_children"):
                    child_id = str(block.get("id") or "")
                    if depth >= MAX_BLOCK_DEPTH or not child_id:
                        truncated = True
                    else:
                        child_truncated = self._block_children(
                            child_id,
                            depth=depth + 1,
                            collected=collected,
                            budget=budget,
                        )
                        truncated = truncated or child_truncated
            if not response.get("has_more"):
                return truncated
            next_cursor = response.get("next_cursor")
            if (
                not isinstance(next_cursor, str)
                or not next_cursor
                or next_cursor in seen_cursors
            ):
                raise NotionProviderError("Notion returned invalid pagination")
            seen_cursors.add(next_cursor)
            cursor = next_cursor
        return True

    def read_page(self, object_id: str) -> dict[str, Any]:
        page = self._request_json("GET", f"/pages/{object_id}")
        if page.get("object") != "page":
            raise NotionProviderError("Selected Notion object is not a page")
        blocks: list[dict[str, Any]] = []
        traversal_truncated = self._block_children(
            object_id, depth=0, collected=blocks, budget=[MAX_BLOCK_REQUESTS]
        )
        lines = [text for block in blocks if (text := _block_text(block))]
        content = "\n".join(lines)[:MAX_CONTENT_CHARS]
        retrieved_at = _retrieved_at()
        provenance = _provenance(page, retrieved_at)
        return {
            "connection_id": "notion",
            "capability": ConnectionCapability.CONTENT_READ.value,
            "object": {
                **provenance,
                "parent": _parent_metadata(page),
                "created_at": page.get("created_time"),
                "last_edited_at": page.get("last_edited_time"),
            },
            "content": content,
            "content_truncated": traversal_truncated
            or len("\n".join(lines)) > len(content),
            "block_count": len(blocks),
            "retrieved_at": retrieved_at,
        }
