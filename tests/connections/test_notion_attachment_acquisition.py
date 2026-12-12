"""Scripted binary transport and fixed-API renewal; no public origin is qualified."""

from contextlib import contextmanager
from dataclasses import replace
from email.message import Message
from hashlib import sha256
from io import BytesIO
import json
from unittest.mock import Mock

import pytest

from guardian.connections.notion import attachments as files, service
from tests.connections import test_notion_structured_acquisition as notion

PDF = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
HOST = "objects.example.test"
URL = f"https://{HOST}/private/key.pdf?signature=temporary"
ORIGINS = ((HOST, "/private/"),)


def descriptor(name="manual.pdf", **fields):
    return {"name": name, "type": "file", "file": {"url": URL, **fields}}


def candidate(**fields):
    return files.Candidate(
        service.SourceRead("block", notion.BLOCK),
        descriptor(**fields),
        (None, notion.STAMP),
        "file",
    )


def transport(monkeypatch, *, status=200, data=PDF, headers=None, after=None):
    calls = []

    @contextmanager
    def scripted(host, target, budget):
        calls.append((host, target))
        response = BytesIO(data)
        response.status = status
        response.headers = Message()
        for key, value in (
            headers
            if headers is not None
            else [
                ("Content-Length", str(len(data))),
                ("Content-Type", "application/pdf"),
            ]
        ):
            response.headers[key] = value
        yield response
        if after:
            after()

    monkeypatch.setattr(files, "_open", scripted)
    monkeypatch.setattr(files, "QUALIFIED_ORIGINS", ORIGINS)
    return calls


@pytest.mark.parametrize(
    "url",
    [
        URL.replace("https:", "http:"),
        URL.replace(HOST, HOST + ".other.test"),
        URL.replace(HOST, "user@" + HOST),
        URL.replace(HOST, HOST + ":444"),
        URL.replace(HOST, "127.0.0.1"),
        URL.replace("private/", "another/"),
        URL.replace("private/", "private/../"),
        URL.replace("private/", "private/%2e%2e/"),
        URL + "#fragment",
        URL.replace(HOST, HOST + "\\@other.test"),
    ],
)
def test_disallowed_locator_never_opens_transport(monkeypatch, tmp_path, url):
    calls = transport(monkeypatch)
    with pytest.raises(files.Refusal) as exc:
        files.acquire(candidate(url=url), tmp_path / "file", Mock(), files.Budget())
    assert exc.value.reason == files.Reason.ORIGIN and not calls
    assert url not in str(exc.value)


def test_external_and_unqualified_host_never_retrieved(monkeypatch, tmp_path):
    assert files.QUALIFIED_ORIGINS == ()
    send = Mock(side_effect=AssertionError)
    monkeypatch.setattr(files, "_open", send)
    for desc, reason in (
        (descriptor(), files.Reason.ORIGIN),
        ({"type": "external", "external": {"url": URL}}, files.Reason.EXTERNAL),
    ):
        with pytest.raises(files.Refusal) as exc:
            files.acquire(
                replace(candidate(), descriptor=desc),
                tmp_path / "file",
                Mock(),
                files.Budget(),
            )
        assert exc.value.reason == reason
    send.assert_not_called()


@pytest.mark.parametrize(
    "status,data,headers,reason",
    [
        (302, b"", [("Location", URL)], files.Reason.TRANSPORT),
        (206, PDF, [], files.Reason.TRANSPORT),
        (429, b"", [], files.Reason.THROTTLED),
        (200, PDF, [("Content-Length", "999")], files.Reason.INTEGRITY),
        (
            200,
            PDF,
            [("Content-Length", "9"), ("Transfer-Encoding", "chunked")],
            files.Reason.INTEGRITY,
        ),
        (
            200,
            PDF,
            [("Content-Length", "99"), ("Content-Length", "99")],
            files.Reason.INTEGRITY,
        ),
        (200, PDF, [("Content-Encoding", "gzip")], files.Reason.INTEGRITY),
        (200, PDF, [("Content-Range", "partial")], files.Reason.INTEGRITY),
        (200, PDF, [("Content-Length", str(files.FILE_LIMIT + 1))], files.Reason.LIMIT),
        (200, PDF[:-8], None, files.Reason.INTEGRITY),
        (200, b"unknown", None, files.Reason.MEDIA),
        (
            200,
            PDF,
            [("Content-Length", str(len(PDF))), ("Content-Type", "image/png")],
            files.Reason.INTEGRITY,
        ),
    ],
)
def test_bounded_transfer_failures(
    monkeypatch, tmp_path, status, data, headers, reason
):
    calls = transport(monkeypatch, status=status, data=data, headers=headers)
    with pytest.raises(files.Refusal) as exc:
        files.acquire(candidate(), tmp_path / "file", Mock(), files.Budget())
    assert exc.value.reason == reason and len(calls) == 1


@pytest.mark.parametrize(
    "fields",
    [
        {"sha256": "0" * 64},
        {"sha256": "not-a-digest"},
        {"size": 0},
        {"mime_type": "image/png"},
    ],
)
def test_source_assertions_checked(monkeypatch, tmp_path, fields):
    transport(monkeypatch)
    with pytest.raises(files.Refusal) as exc:
        files.acquire(candidate(**fields), tmp_path / "file", Mock(), files.Budget())
    assert exc.value.reason == files.Reason.INTEGRITY


def metadata_transport(monkeypatch, expected_path, payload):
    calls = []

    @contextmanager
    def open_api(host, budget):
        assert host == "api.notion.com"
        status, body = (
            (payload, b"")
            if isinstance(payload, int)
            else (200, json.dumps(payload).encode())
        )
        reply = (
            f"HTTP/1.1 {status} scripted\r\nContent-Length: {len(body)}\r\n\r\n".encode()
            + body
        )
        tls = Mock()
        tls.makefile.return_value = BytesIO(reply)
        try:
            yield tls
        finally:
            record(tls)

    def record(tls):
        sent = tls.sendall.call_args.args[0]
        assert sent.startswith(
            f"GET /v1{expected_path} HTTP/1.1\r\nHost: api.notion.com\r\n".encode()
        )
        calls.append(sent)

    monkeypatch.setattr(files, "_tls", open_api)
    return calls


@pytest.mark.parametrize(
    "change", ["none", "id", "revision", "object", "type", "denied", "missing"]
)
def test_single_fixed_api_renewal(monkeypatch, tmp_path, change):
    original = candidate(expiry_time="2000-01-01T00:00:00Z", id="file-1")
    item = descriptor(
        id="different" if change == "id" else "file-1", url=URL + "&renewed=1"
    )
    block = notion.block(
        notion.OTHER if change == "object" else notion.BLOCK,
        "image" if change == "type" else "file",
        item,
        last_edited_time="later" if change == "revision" else notion.STAMP,
    )
    calls = metadata_transport(
        monkeypatch, f"/blocks/{notion.BLOCK}", 403 if change == "denied" else block
    )
    binary = transport(monkeypatch)
    if change == "missing":
        del item["file"]
    if change == "none":
        result = files.acquire(
            original, tmp_path / "file", lambda: "secret-token", files.Budget()
        )
        assert result == files.Verified(
            sha256(PDF).hexdigest(), len(PDF), "application/pdf"
        )
        assert (tmp_path / "file").read_bytes() == PDF
        assert binary == [(HOST, "/private/key.pdf?signature=temporary&renewed=1")]
    else:
        with pytest.raises(files.Refusal) as exc:
            files.acquire(
                original, tmp_path / "file", lambda: "secret-token", files.Budget()
            )
        assert exc.value.state == files.State.UNAVAILABLE and not binary
    assert len(calls) == 1 and b"Authorization: Bearer secret-token\r\n" in calls[0]
    assert "temporary" not in repr(original)


def test_files_property_reorder_cannot_bind_new_file(monkeypatch, tmp_path):
    original = replace(
        candidate(expiry_time="2000-01-01T00:00:00Z"),
        kind="files",
        index=0,
        read=service.SourceRead("page", notion.ROW, "files-id"),
    )
    page = notion.page(
        notion.ROW,
        properties={
            "Renamed": {
                "id": "files-id",
                "type": "files",
                "files": [descriptor(url=URL.replace("key", "other")), descriptor()],
            }
        },
    )
    metadata_transport(monkeypatch, f"/pages/{notion.ROW}", page)
    calls = transport(monkeypatch)
    with pytest.raises(files.Refusal) as exc:
        files.acquire(original, tmp_path / "file", lambda: "token", files.Budget())
    assert exc.value.reason == files.Reason.CONTINUITY and not calls


def test_all_dns_answers_checked_before_connect(monkeypatch):
    public = (files.socket.AF_INET, 1, 6, "", ("8.8.8.8", 443))
    local = (files.socket.AF_INET6, 1, 6, "", ("::1", 443, 0, 0))
    monkeypatch.setattr(files.socket, "getaddrinfo", lambda *a, **k: [public, local])
    sock = Mock(side_effect=AssertionError)
    monkeypatch.setattr(files.socket, "socket", sock)
    with (
        pytest.raises(files.Refusal) as exc,
        files._open(HOST, "/private/file", files.Budget()),
    ):
        pytest.fail("unsafe mixed answer accepted")
    assert exc.value.reason == files.Reason.ORIGIN
    sock.assert_not_called()


def test_pinned_socket_sni_and_credentialless_request(monkeypatch):
    from unittest.mock import MagicMock

    address = ("8.8.8.8", 443)
    resolver = Mock(
        side_effect=[
            [(files.socket.AF_INET, 1, 6, "", address)],
            AssertionError("second DNS lookup"),
        ]
    )
    monkeypatch.setattr(files.socket, "getaddrinfo", resolver)
    raw = MagicMock()
    monkeypatch.setattr(files.socket, "socket", lambda *a: raw)
    context = MagicMock()
    monkeypatch.setattr(files.ssl, "create_default_context", lambda: context)
    monkeypatch.setattr(files.http.client, "HTTPResponse", MagicMock())
    with files._open(HOST, "/private/file", files.Budget()):
        pass
    raw.__enter__.return_value.connect.assert_called_once_with(address)
    context.wrap_socket.assert_called_once_with(
        raw.__enter__.return_value, server_hostname=HOST, do_handshake_on_connect=False
    )
    tls = context.wrap_socket.return_value.__enter__.return_value
    tls.do_handshake.assert_called_once()
    assert (
        tls.sendall.call_args.args[0]
        == f"GET /private/file HTTP/1.1\r\nHost: {HOST}\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n".encode()
    )
    assert resolver.call_count == 1


def test_deadline_failed_bytes_and_occurrence_budgets(monkeypatch, tmp_path):
    calls = transport(monkeypatch)
    budget = files.Budget()
    with pytest.raises(files.Refusal):
        files.acquire(candidate(size=1), tmp_path / "file", Mock(), budget)
    assert budget.consumed == len(PDF)
    for exhausted in (
        files.Budget(deadline=0),
        files.Budget(attempts=32),
        files.Budget(consumed=files.OPERATION_LIMIT),
    ):
        with pytest.raises(files.Refusal) as exc:
            exhausted.begin()
            files.acquire(candidate(), tmp_path / "file", Mock(), exhausted)
        assert exc.value.reason == files.Reason.LIMIT
    assert len(calls) == 1


def test_complete_png_and_corrupt_png_checksum(monkeypatch, tmp_path):
    import struct
    import zlib

    def chunk(kind, body):
        return (
            struct.pack(">I", len(body))
            + kind
            + body
            + struct.pack(">I", zlib.crc32(kind + body))
        )

    data = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\0\xff"))
        + chunk(b"IEND", b"")
    )
    for broken in (False, True):
        sample = data if not broken else data[:-1] + bytes([data[-1] ^ 1])
        transport(
            monkeypatch,
            data=sample,
            headers=[
                ("Content-Length", str(len(sample))),
                ("Content-Type", "image/png"),
            ],
        )
        if broken:
            with pytest.raises(files.Refusal) as exc:
                files.acquire(
                    candidate(), tmp_path / "original", Mock(), files.Budget()
                )
            assert exc.value.reason == files.Reason.INTEGRITY
        else:
            assert (
                files.acquire(
                    candidate(), tmp_path / "original", Mock(), files.Budget()
                ).mime
                == "image/png"
            )


def test_interrupted_stream_is_charged_and_cannot_publish(monkeypatch, tmp_path):
    @contextmanager
    def broken(*args):
        response = Mock()
        response.status = 200
        response.headers = Message()
        response.headers["Transfer-Encoding"] = "chunked"
        response.read.side_effect = [b"%PDF-", files.http.client.IncompleteRead(b"")]
        yield response

    monkeypatch.setattr(files, "QUALIFIED_ORIGINS", ORIGINS)
    monkeypatch.setattr(files, "_open", broken)
    budget = files.Budget()
    with pytest.raises(files.Refusal) as exc:
        files.acquire(candidate(), tmp_path / "original", Mock(), budget)
    assert exc.value.reason == files.Reason.TRANSPORT and budget.consumed == 5


def test_expired_record_same_digest_can_renew(monkeypatch, tmp_path):
    digest = sha256(PDF).hexdigest()
    original = replace(
        candidate(sha256=digest, expiry_time="2000-01-01T00:00:00Z"),
        kind="files",
        index=0,
        read=service.SourceRead("page", notion.ROW, "files-id"),
    )
    page = notion.page(
        notion.ROW,
        properties={
            "Renamed": {
                "id": "files-id",
                "type": "files",
                "files": [descriptor(sha256=digest, url=URL + "&new")],
            }
        },
    )
    api = metadata_transport(monkeypatch, f"/pages/{notion.ROW}", page)
    binary = transport(monkeypatch)
    budget = files.Budget()
    assert (
        files.acquire(original, tmp_path / "original", lambda: "token", budget).digest
        == digest
    )
    assert len(api) == len(binary) == 1 and budget.consumed > len(PDF)


def test_tls_rejection_precedes_request(monkeypatch, tmp_path):
    from unittest.mock import MagicMock

    monkeypatch.setattr(files, "QUALIFIED_ORIGINS", ORIGINS)
    monkeypatch.setattr(
        files,
        "_addresses",
        lambda *_: [(files.socket.AF_INET, 1, 6, "", ("8.8.8.8", 443))],
    )
    monkeypatch.setattr(files.socket, "socket", lambda *args: MagicMock())
    context = MagicMock()
    monkeypatch.setattr(files.ssl, "create_default_context", lambda: context)
    tls = context.wrap_socket.return_value.__enter__.return_value
    tls.do_handshake.side_effect = files.ssl.SSLCertVerificationError("untrusted peer")
    with pytest.raises(files.Refusal) as exc:
        files.acquire(candidate(), tmp_path / "output", Mock(), files.Budget())
    assert exc.value.reason == files.Reason.TRANSPORT
    tls.sendall.assert_not_called()


def test_slow_dns_stops_at_operation_deadline(monkeypatch):
    import threading
    import time

    release = threading.Event()

    def wait_for_dns(*args, **kwargs):
        release.wait(2)
        return []

    monkeypatch.setattr(files.socket, "getaddrinfo", wait_for_dns)
    try:
        with pytest.raises(files.Refusal) as exc:
            files._addresses(HOST, files.Budget(deadline=time.monotonic() + 0.02))
        assert exc.value.reason == files.Reason.LIMIT
    finally:
        release.set()


def test_original_stream_hash_must_match_private_file(monkeypatch, tmp_path):
    path = tmp_path / "original"

    def change_local_copy():
        path.write_bytes(PDF.replace(b"Catalog", b"Changed"))

    transport(monkeypatch, after=change_local_copy)
    with pytest.raises(files.Refusal) as exc:
        files.acquire(candidate(), path, Mock(), files.Budget())
    assert exc.value.reason == files.Reason.INTEGRITY


def test_pdf_cannot_satisfy_an_image_occurrence(monkeypatch, tmp_path):
    transport(monkeypatch)
    with pytest.raises(files.Refusal) as exc:
        files.acquire(
            replace(candidate(), kind="image"),
            tmp_path / "original",
            Mock(),
            files.Budget(),
        )
    assert exc.value.reason == files.Reason.INTEGRITY
