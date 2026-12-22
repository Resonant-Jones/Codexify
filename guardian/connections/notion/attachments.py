"""Private Notion file acquisition. Temporary locators live only in this adapter."""

from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import struct
import threading
import time
import zlib
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from queue import Empty, Queue
from urllib.parse import urlsplit

from guardian.connections.notion import service
from guardian.protocol_tokens import AttachmentCustodyReason as Reason
from guardian.protocol_tokens import AttachmentCustodyState as State

# Add only live-qualified exact (TLS hostname, private bucket/path prefix) pairs.
QUALIFIED_ORIGINS = ()
FILE_LIMIT = 16 * 1024 * 1024
OPERATION_LIMIT = 64 * 1024 * 1024
_RESOLVERS = threading.BoundedSemaphore(8)


class Refusal(Exception):
    def __init__(self, reason, state=State.FAILED, *, retryable=False):
        self.reason, self.state, self.retryable = reason, state, retryable
        super().__init__(reason.value)


@dataclass
class Budget:
    deadline: float = field(default_factory=lambda: time.monotonic() + 60)
    consumed: int = 0
    attempts: int = 0

    def remaining(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Refusal(Reason.LIMIT, retryable=True)
        return left

    def begin(self):
        self.remaining()
        if self.attempts >= 32 or self.consumed >= OPERATION_LIMIT:
            raise Refusal(Reason.LIMIT, retryable=True)
        self.attempts += 1

    def charge(self, size):
        self.consumed += size
        self.remaining()
        if self.consumed > OPERATION_LIMIT:
            raise Refusal(Reason.LIMIT, retryable=True)


def _origin(locator, origins):
    try:
        if (
            not isinstance(locator, str)
            or not locator.isascii()
            or any(ord(c) <= 32 or ord(c) == 127 for c in locator)
        ):
            raise ValueError
        url = urlsplit(locator)
        host = url.hostname
        if (
            url.scheme != "https"
            or not host
            or url.netloc not in (host, host + ":443")
            or url.fragment
            or "\\" in locator
            or not re.fullmatch(r"/[A-Za-z0-9._/-]+", url.path)
            or any(part in ("", ".", "..") for part in url.path.split("/")[1:])
        ):
            raise ValueError
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError
        if not any(
            host == name
            and prefix != "/"
            and prefix.startswith("/")
            and prefix.endswith("/")
            and url.path.startswith(prefix)
            for name, prefix in origins
        ):
            raise ValueError
        return host, url.path, url.path + ("?" + url.query if url.query else "")
    except (TypeError, ValueError):
        raise Refusal(Reason.ORIGIN, State.POLICY_EXCLUDED) from None


def _addresses(host, budget):
    budget.remaining()
    result = Queue(1)
    if not _RESOLVERS.acquire(blocking=False):
        raise Refusal(Reason.LIMIT, retryable=True)

    def resolve():
        try:
            result.put(
                socket.getaddrinfo(
                    host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
                )
            )
        except OSError:
            result.put([])
        finally:
            _RESOLVERS.release()

    threading.Thread(target=resolve, daemon=True).start()
    try:
        addresses = result.get(timeout=budget.remaining())
    except Empty:
        raise Refusal(Reason.LIMIT, retryable=True) from None
    if not addresses:
        raise Refusal(Reason.TRANSPORT, retryable=True)
    for family, _, _, _, address in addresses:
        ip = ipaddress.ip_address(address[0])
        if (
            family not in (socket.AF_INET, socket.AF_INET6)
            or not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or getattr(ip, "is_site_local", False)
            or getattr(ip, "ipv4_mapped", None)
            or getattr(ip, "sixtofour", None)
            or getattr(ip, "teredo", None)
        ):
            raise Refusal(Reason.ORIGIN, State.POLICY_EXCLUDED)
    return addresses


@contextmanager
def _tls(host, budget):
    family, kind, proto, _, address = _addresses(host, budget)[0]
    # Never pass a hostname to connect() after validating the DNS answer.
    with socket.socket(family, kind, proto) as raw:
        raw.settimeout(budget.remaining())
        raw.connect(address)
        context = ssl.create_default_context()
        with context.wrap_socket(
            raw, server_hostname=host, do_handshake_on_connect=False
        ) as tls:

            def expire():
                try:
                    tls.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            timer = threading.Timer(budget.remaining(), expire)
            timer.daemon = True
            timer.start()
            try:
                tls.settimeout(budget.remaining())
                tls.do_handshake()
                yield tls
            finally:
                timer.cancel()


@contextmanager
def _open(host, target, budget):
    # The binary transport has no credential parameter, session or redirects.
    with _tls(host, budget) as tls:
        tls.sendall(
            f"GET {target} HTTP/1.1\r\nHost: {host}\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n".encode(
                "ascii"
            )
        )
        with http.client.HTTPResponse(tls) as response:
            response.begin()
            yield response


@dataclass(frozen=True, repr=False)
class Candidate:
    read: service.SourceRead
    descriptor: dict
    revision: tuple
    kind: str
    index: int | None = None

    def evidence(self):
        # Only validated digest evidence is retained for source identity.
        data = self.descriptor.get("file")
        data = data if isinstance(data, dict) else {}
        identity = data.get("id") or self.descriptor.get("id")
        if identity is None and self.descriptor.get("type") == "file":
            try:
                identity = _origin(data.get("url"), QUALIFIED_ORIGINS)[:2]
            except Refusal:
                pass
        return {
            "object_id": self.read.object_id,
            "property_id": self.read.property_id,
            "revision_hash": _hash(self.revision),
            "file_identity_hash": _hash(identity),
            **_assertions(self.descriptor),
        }


def _hash(value):
    if value is None:
        return None
    return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def _revision(obj):
    return (obj.get("revision", obj.get("version")), obj.get("last_edited_time"))


def candidates(raw):
    """Index only original, authorized object/child reads by native document path."""
    result = {}

    def blocks(doc_id, parent, base):
        index = 0
        for batch in raw.children.get(parent, []):
            for block in batch["results"]:
                path = (*base, index)
                index += 1
                kind = block["type"]
                if kind in ("image", "file"):
                    result[doc_id, (*path, "asset")] = Candidate(
                        service.SourceRead("block", block["id"]),
                        block[kind],
                        _revision(block),
                        kind,
                    )
                if block.get("has_children") and kind not in (
                    "child_page",
                    "child_database",
                ):
                    blocks(doc_id, block["id"], (*path, "children"))

    for key, obj in raw.objects.items():
        if obj["object"] != "page":
            continue
        blocks(key, key, ("body",))
        if (obj.get("parent") or {}).get("type") not in (
            "database_id",
            "data_source_id",
        ):
            continue
        for prop in obj.get("properties", {}).values():
            if prop["type"] == "files":
                for index, descriptor in enumerate(prop.get("files") or []):
                    result[key, ("values", prop["id"], "value", index)] = Candidate(
                        service.SourceRead("page", key, prop["id"]),
                        descriptor,
                        _revision(obj),
                        "files",
                        index,
                    )
    return result


def _assertions(descriptor):
    nested = descriptor.get("file")
    nested = nested if isinstance(nested, dict) else {}
    result = {}
    for key in ("size", "sha256", "mime_type"):
        values = [obj[key] for obj in (descriptor, nested) if key in obj]
        if not values:
            continue
        value = values[0]
        valid = {
            "size": type(value) is int and value >= 0,
            "sha256": isinstance(value, str)
            and bool(re.fullmatch("[a-fA-F0-9]{64}", value)),
            "mime_type": isinstance(value, str)
            and bool(re.fullmatch("[a-zA-Z0-9.+-]{1,55}/[a-zA-Z0-9.+-]{1,55}", value)),
        }
        if not valid[key] or any(v != value for v in values):
            raise Refusal(Reason.INTEGRITY)
        result[key] = value.lower() if isinstance(value, str) else value
    return result


def _provider_file(candidate):
    desc = candidate.descriptor
    if desc.get("type") == "external":
        raise Refusal(Reason.EXTERNAL, State.POLICY_EXCLUDED)
    data = desc.get("file")
    if desc.get("type") != "file" or not isinstance(data, dict) or not data.get("url"):
        raise Refusal(Reason.SOURCE, State.UNAVAILABLE)
    return data


def _renew(candidate, authorize, budget, origins):
    token = authorize()
    try:
        payload = service.NotionClient(token).read_attachment_owner(
            candidate.read, budget, open_tls=_tls
        )
    except service.SourceHTTPError as exc:
        raise _status(exc.status) from None
    except (service.NotionError, TimeoutError, ValueError):
        raise Refusal(Reason.TRANSPORT, retryable=True) from None
    authorize()
    mismatch = Refusal(Reason.CONTINUITY, State.UNAVAILABLE)
    if (
        payload.get("object") != candidate.read.kind
        or payload.get("id") != candidate.read.object_id
        or _revision(payload) != candidate.revision
    ):
        raise mismatch
    if candidate.kind == "files":
        properties = payload.get("properties")
        if not isinstance(properties, dict):
            raise mismatch
        props = [
            p
            for p in properties.values()
            if isinstance(p, dict)
            and p.get("id") == candidate.read.property_id
            and p.get("type") == "files"
        ]
        if (
            len(props) != 1
            or not isinstance(props[0].get("files"), list)
            or len(props[0]["files"]) <= candidate.index
        ):
            raise mismatch
        desc = props[0]["files"][candidate.index]
    elif payload.get("type") == candidate.kind:
        desc = payload.get(candidate.kind)
    else:
        raise mismatch
    if (
        not isinstance(desc, dict)
        or desc.get("type") != "file"
        or not isinstance(desc.get("file"), dict)
    ):
        raise mismatch
    old = _provider_file(candidate)
    new = desc["file"]
    old_key = _origin(old["url"], origins)[:2]
    new_key = _origin(new.get("url"), origins)[:2]
    old_id = old.get("id") or candidate.descriptor.get("id")
    new_id = new.get("id") or desc.get("id")
    # A filename or array position alone cannot renew a lease. Without a file
    # ID require matching revision and a content digest or stable object UUID.
    assertions = _assertions(candidate.descriptor)
    object_key = re.search(
        r"(?:^|/)[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}(?:/|$)",
        old_key[1],
    )
    stable_id = isinstance(old_id, str) and 0 < len(old_id) <= 255
    equivalent = any(value is not None for value in candidate.revision) and (
        "sha256" in assertions or (old_key == new_key and object_key)
    )
    if (
        old_id != new_id
        or desc.get("name") != candidate.descriptor.get("name")
        or desc.get("caption") != candidate.descriptor.get("caption")
        or not (stable_id or equivalent)
        or _assertions(desc) != assertions
    ):
        raise mismatch
    return new["url"]


def _status(status):
    if status in (401, 403, 404, 410):
        return Refusal(Reason.DENIED, State.UNAVAILABLE)
    if status == 429:
        return Refusal(Reason.THROTTLED, retryable=True)
    return Refusal(Reason.TRANSPORT, retryable=status >= 500)


@dataclass(frozen=True)
class Verified:
    digest: str
    size: int
    mime: str


def inspect_file(path):
    """Verify bounded file framing without decoding, rendering or extracting content."""
    size = path.stat().st_size
    if not 0 < size <= FILE_LIMIT:
        raise Refusal(Reason.INTEGRITY)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        prefix = stream.read(8)
        if prefix == b"\x89PNG\r\n\x1a\n":
            # Check chunk CRCs and require a complete, terminated image.
            first, has_data = True, False
            while True:
                header = stream.read(8)
                if len(header) != 8:
                    raise Refusal(Reason.INTEGRITY)
                length, kind = struct.unpack(">I4s", header)
                if length > size - stream.tell() - 4 or (
                    first and (kind != b"IHDR" or length != 13)
                ):
                    raise Refusal(Reason.INTEGRITY)
                first = False
                data = stream.read(length)
                if stream.read(4) != struct.pack(
                    ">I", zlib.crc32(data, zlib.crc32(kind))
                ):
                    raise Refusal(Reason.INTEGRITY)
                has_data |= kind == b"IDAT" and length > 0
                if kind == b"IEND":
                    if length or not has_data or stream.read(1):
                        raise Refusal(Reason.INTEGRITY)
                    break
            mime = "image/png"
        elif re.fullmatch(rb"%PDF-[12]\.\d", prefix):
            stream.seek(max(0, size - 1024))
            if not stream.read().rstrip().endswith(b"%%EOF"):
                raise Refusal(Reason.INTEGRITY)
            mime = "application/pdf"
        else:
            raise Refusal(Reason.MEDIA, State.UNAVAILABLE)
    return Verified(digest, size, mime)


def _transfer(locator, path, budget, origins):
    host, _, target = _origin(locator, origins)
    with _open(host, target, budget) as response:
        if response.status != 200:
            raise _status(response.status)
        headers = response.headers
        lengths = headers.get_all("Content-Length", [])
        encodings = headers.get_all("Transfer-Encoding", [])
        if (
            headers.get_all("Content-Encoding", []) not in ([], ["identity"])
            or "Content-Range" in headers
            or len(lengths) > 1
            or (lengths and encodings)
            or (not lengths and encodings != ["chunked"])
        ):
            raise Refusal(Reason.INTEGRITY)
        length = None
        if lengths:
            if not re.fullmatch(r"[0-9]{1,18}", lengths[0]):
                raise Refusal(Reason.INTEGRITY)
            length = int(lengths[0])
            if length > min(FILE_LIMIT, OPERATION_LIMIT - budget.consumed):
                raise Refusal(Reason.LIMIT)
        size = 0
        digest = hashlib.sha256()
        with path.open("wb") as dest:
            while True:
                allowance = min(FILE_LIMIT - size, OPERATION_LIMIT - budget.consumed)
                try:
                    chunk = response.read(min(64 * 1024, allowance + 1))
                except http.client.IncompleteRead as exc:
                    budget.charge(len(exc.partial))
                    raise Refusal(Reason.TRANSPORT, retryable=True) from None
                if not chunk:
                    break
                budget.charge(len(chunk))
                size += len(chunk)
                if size > FILE_LIMIT or (length is not None and size > length):
                    raise Refusal(Reason.LIMIT)
                digest.update(chunk)
                dest.write(chunk)
        if length is not None and size != length:
            raise Refusal(Reason.INTEGRITY)
        declared = headers.get_all("Content-Type", [])
        if len(declared) > 1:
            raise Refusal(Reason.INTEGRITY)
        mime = declared[0].partition(";")[0].strip().lower() if declared else None
        return mime, size, digest.hexdigest()


def acquire(candidate, path: Path, authorize, budget):
    """Return original file facts. Errors and evidence never carry locators."""
    origins = QUALIFIED_ORIGINS
    budget.remaining()
    data = _provider_file(candidate)
    locator = data["url"]
    _origin(locator, origins)
    asserted = _assertions(candidate.descriptor)
    expiry = data.get("expiry_time")
    try:
        expired = expiry is not None and datetime.fromisoformat(expiry) <= (
            datetime.now(timezone.utc)
        )
    except (ValueError, TypeError):
        raise Refusal(Reason.SOURCE, State.UNAVAILABLE) from None
    try:
        if expired:
            locator = _renew(candidate, authorize, budget, origins)
        authorize()
        try:
            declared, received_size, received_digest = _transfer(
                locator, path, budget, origins
            )
        except Refusal as exc:
            if expired or exc.reason != Reason.DENIED:
                raise
            locator = _renew(candidate, authorize, budget, origins)
            authorize()
            declared, received_size, received_digest = _transfer(
                locator, path, budget, origins
            )
        authorize()
        facts = inspect_file(path)
        if (facts.size, facts.digest) != (received_size, received_digest):
            raise Refusal(Reason.INTEGRITY)
        if candidate.kind == "image" and not facts.mime.startswith("image/"):
            raise Refusal(Reason.INTEGRITY)
        for mime in (declared, asserted.get("mime_type")):
            if mime not in (None, "application/octet-stream", facts.mime):
                raise Refusal(Reason.INTEGRITY)
        if (
            asserted.get("size", facts.size) != facts.size
            or asserted.get("sha256", facts.digest) != facts.digest
        ):
            raise Refusal(Reason.INTEGRITY)
        budget.remaining()
        return facts
    except PermissionError:
        raise
    except (http.client.HTTPException, OSError):
        raise Refusal(Reason.TRANSPORT, retryable=True) from None
