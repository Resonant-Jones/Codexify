import zlib

import pytest

from guardian.services.document_parsers import (
    PdfResourceLimitError,
    PdfTextExtractionError,
    extract_pdf_text,
    pdf_text_extractor,
)


def _simple_pdf_bytes(text: str) -> bytes:
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
    header = b"%PDF-1.4\n1 0 obj\n<< /Length "
    footer = b" >>\nstream\n"
    return (
        header
        + str(len(content)).encode("ascii")
        + footer
        + content.encode("ascii")
        + b"\nendstream\nendobj\n%%EOF"
    )


def _compressed_pdf_bytes(content: bytes) -> bytes:
    compressed = zlib.compress(content)
    header = b"%PDF-1.4\n1 0 obj\n<< /Length "
    footer = b" /Filter /FlateDecode >>\nstream\n"
    return (
        header
        + str(len(compressed)).encode("ascii")
        + footer
        + compressed
        + b"\nendstream\nendobj\n%%EOF"
    )


def test_extract_pdf_text_simple_stream():
    pdf_bytes = _simple_pdf_bytes("Hello PDF")
    extracted = extract_pdf_text(pdf_bytes)
    assert "Hello PDF" in extracted


def test_extract_pdf_text_bounded_compressed_stream(monkeypatch):
    pdf_bytes = _compressed_pdf_bytes(b"BT (Hello compressed PDF) Tj ET")
    monkeypatch.setattr(pdf_text_extractor, "_load_pdf_reader", lambda: None)

    extracted = extract_pdf_text(pdf_bytes)

    assert "Hello compressed PDF" in extracted


def test_extract_pdf_text_empty_bytes():
    with pytest.raises(PdfTextExtractionError):
        extract_pdf_text(b"")


def test_extract_pdf_text_rejects_excessive_stream_expansion(monkeypatch):
    pdf_bytes = _compressed_pdf_bytes(b"A" * 4096)
    monkeypatch.setattr(pdf_text_extractor, "_MAX_PDF_STREAM_BYTES", 64)
    monkeypatch.setattr(pdf_text_extractor, "_MAX_PDF_EXPANDED_BYTES", 64)

    with pytest.raises(PdfResourceLimitError):
        extract_pdf_text(pdf_bytes)
