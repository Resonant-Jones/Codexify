from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from guardian.core import media_signing


def _signed_parts(url: str) -> tuple[str, str]:
    query = parse_qs(urlsplit(url).query)
    return query[media_signing.MEDIA_SIG_QUERY_KEY][0], query[
        media_signing.MEDIA_EXP_QUERY_KEY
    ][0]


def test_media_signature_is_valid_only_before_signed_expiry(monkeypatch):
    issued_at = 2_000_000_000
    monkeypatch.setenv("GUARDIAN_MEDIA_URL_SECRET", "test-media-secret")
    monkeypatch.setattr(media_signing.time, "time", lambda: issued_at)

    signed_url = media_signing.sign_media_url("/media/images/fresh.png")
    signature, expires_at = _signed_parts(signed_url)

    assert int(expires_at) == issued_at + media_signing.MEDIA_URL_TTL_SECONDS
    assert media_signing.verify_media_signature(
        "/media/images/fresh.png", signature, expires_at
    )

    monkeypatch.setattr(media_signing.time, "time", lambda: int(expires_at))
    assert not media_signing.verify_media_signature(
        "/media/images/fresh.png", signature, expires_at
    )


def test_media_signature_binds_path_and_expiry(monkeypatch):
    monkeypatch.setenv("GUARDIAN_MEDIA_URL_SECRET", "test-media-secret")
    monkeypatch.setattr(media_signing.time, "time", lambda: 2_000_000_000)
    signed_url = media_signing.sign_media_url("/media/audio/message.wav")
    signature, expires_at = _signed_parts(signed_url)

    assert not media_signing.verify_media_signature(
        "/media/audio/other.wav", signature, expires_at
    )
    assert not media_signing.verify_media_signature(
        "/media/audio/message.wav", signature, str(int(expires_at) + 1)
    )
    assert not media_signing.verify_media_signature(
        "/media/audio/message.wav", signature, None
    )


def test_media_signing_preserves_unrelated_url_parts(monkeypatch):
    monkeypatch.setenv("GUARDIAN_MEDIA_URL_SECRET", "test-media-secret")
    monkeypatch.setattr(media_signing.time, "time", lambda: 2_000_000_000)

    signed_url = media_signing.sign_media_url(
        "https://assets.example.test/media/images/photo.png"
        "?download=1&sig=stale&exp=1#preview"
    )
    parsed = urlsplit(signed_url)
    query = parse_qs(parsed.query)

    assert parsed.fragment == "preview"
    assert query["download"] == ["1"]
    assert query[media_signing.MEDIA_SIG_QUERY_KEY] != ["stale"]
    assert query[media_signing.MEDIA_EXP_QUERY_KEY] == ["2000000900"]
