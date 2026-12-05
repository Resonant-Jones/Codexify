import io
import re
import zlib
from typing import Iterable, List, Optional


class PdfTextExtractionError(RuntimeError):
    """Raised when PDF text extraction fails."""


class PdfResourceLimitError(PdfTextExtractionError):
    """Raised when a PDF exceeds a parser resource budget."""


_Tj_PATTERN = re.compile(r"\((.*?)\)\s*Tj", re.DOTALL)
_TJ_PATTERN = re.compile(r"\[(.*?)\]\s*TJ", re.DOTALL)
_STREAM_START_PATTERN = re.compile(rb"\bstream(?:\r\n|\n|\r)")
_DIRECT_LENGTH_PATTERN = re.compile(rb"/Length\s+(\d+)\b(?!\s+\d+\s+R)")
MAX_PDF_INPUT_BYTES = 24 * 1024 * 1024
_MAX_PDF_STREAMS = 512
_MAX_PDF_STREAM_BYTES = 16 * 1024 * 1024
_MAX_PDF_EXPANDED_BYTES = 32 * 1024 * 1024
_MAX_PDF_COMPRESSION_RATIO = 200
_MAX_PDF_PAGES = 500
_MAX_PDF_TEXT_CHARS = 4 * 1024 * 1024


def extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract plain text from PDF bytes."""
    if not pdf_bytes:
        raise PdfTextExtractionError("PDF data is empty.")
    if len(pdf_bytes) > MAX_PDF_INPUT_BYTES:
        raise PdfResourceLimitError("PDF input exceeds the byte limit.")

    _validate_pdf_streams(pdf_bytes)

    reader = _load_pdf_reader()
    if reader is not None:
        try:
            return _extract_with_reader(reader, pdf_bytes)
        except PdfResourceLimitError:
            raise
        except Exception as exc:  # pragma: no cover - fallback handles parsing
            raise PdfTextExtractionError(f"PDF parsing failed: {exc}") from exc

    text = _extract_with_fallback(pdf_bytes)
    if not text.strip():
        raise PdfTextExtractionError("No text could be extracted from PDF.")
    return text


def _load_pdf_reader():
    try:
        from pypdf import PdfReader  # type: ignore

        return PdfReader
    except Exception:
        pass

    try:
        from PyPDF2 import PdfReader  # type: ignore

        return PdfReader
    except Exception:
        return None


def _extract_with_reader(reader, pdf_bytes: bytes) -> str:
    pages_text: List[str] = []
    text_chars = 0
    pdf = reader(io.BytesIO(pdf_bytes))
    if len(pdf.pages) > _MAX_PDF_PAGES:
        raise PdfResourceLimitError("PDF page count exceeds the parser limit.")
    for page in pdf.pages:
        page_text = page.extract_text() or ""
        page_text = page_text.strip()
        if page_text:
            text_chars += len(page_text)
            if text_chars > _MAX_PDF_TEXT_CHARS:
                raise PdfResourceLimitError(
                    "PDF extracted text exceeds the character limit."
                )
            pages_text.append(page_text)
    if not pages_text:
        raise PdfTextExtractionError("No text could be extracted from PDF.")
    return "\n".join(pages_text)


def _extract_with_fallback(pdf_bytes: bytes) -> str:
    fragments: List[str] = []
    expanded_bytes = 0
    text_chars = 0
    for stream_bytes in _iter_pdf_streams(pdf_bytes):
        try:
            remaining_bytes = _MAX_PDF_EXPANDED_BYTES - expanded_bytes
            content = _maybe_decompress_stream(
                stream_bytes,
                max_output_bytes=min(_MAX_PDF_STREAM_BYTES, remaining_bytes),
            )
        except PdfResourceLimitError:
            raise
        except Exception:
            continue
        expanded_bytes += len(content)
        if expanded_bytes > _MAX_PDF_EXPANDED_BYTES:
            raise PdfResourceLimitError(
                "PDF streams exceed the total expanded byte limit."
            )
        for fragment in _extract_text_fragments(content):
            text_chars += len(fragment)
            if text_chars > _MAX_PDF_TEXT_CHARS:
                raise PdfResourceLimitError(
                    "PDF extracted text exceeds the character limit."
                )
            fragments.append(fragment)
    return "\n".join([frag.strip() for frag in fragments if frag.strip()])


def _iter_pdf_streams(pdf_bytes: bytes) -> Iterable[bytes]:
    end_marker = b"endstream"
    start = 0
    while True:
        match = _STREAM_START_PATTERN.search(pdf_bytes, start)
        if match is None:
            break
        stream_start = match.end()
        declared_length = _direct_stream_length(
            pdf_bytes[max(0, match.start() - 4096) : match.start()]
        )
        if declared_length is not None:
            stream_end = stream_start + declared_length
            if stream_end <= len(pdf_bytes):
                yield pdf_bytes[stream_start:stream_end]
                start = stream_end
                continue
        stream_end = pdf_bytes.find(end_marker, stream_start)
        if stream_end == -1:
            break
        content = pdf_bytes[stream_start:stream_end]
        if content.endswith(b"\r\n"):
            content = content[:-2]
        elif content.endswith((b"\r", b"\n")):
            content = content[:-1]
        yield content
        start = stream_end + len(end_marker)


def _direct_stream_length(prefix: bytes) -> Optional[int]:
    dictionary_start = prefix.rfind(b"<<")
    if dictionary_start == -1:
        return None
    matches = list(_DIRECT_LENGTH_PATTERN.finditer(prefix[dictionary_start:]))
    if not matches:
        return None
    return int(matches[-1].group(1))


def _looks_like_zlib_stream(stream_bytes: bytes) -> bool:
    if len(stream_bytes) < 2:
        return False
    compression_method, flags = stream_bytes[0], stream_bytes[1]
    return (
        compression_method & 0x0F == 8
        and compression_method >> 4 <= 7
        and (compression_method * 256 + flags) % 31 == 0
    )


def _bounded_decompress(
    stream_bytes: bytes, *, max_output_bytes: int
) -> Optional[bytes]:
    if max_output_bytes <= 0:
        raise PdfResourceLimitError(
            "PDF streams exceed the total expanded byte limit."
        )
    decompressor = zlib.decompressobj()
    try:
        output = decompressor.decompress(
            stream_bytes, max_output_bytes + 1
        )
    except zlib.error:
        return None
    if len(output) > max_output_bytes or decompressor.unconsumed_tail:
        raise PdfResourceLimitError(
            "PDF stream exceeds the expanded byte limit."
        )
    if not decompressor.eof:
        return None
    if (
        len(output) > 1024 * 1024
        and len(output)
        > max(len(stream_bytes), 1) * _MAX_PDF_COMPRESSION_RATIO
    ):
        raise PdfResourceLimitError(
            "PDF stream exceeds the compression ratio limit."
        )
    return output


def _maybe_decompress_stream(
    stream_bytes: bytes, *, max_output_bytes: int
) -> str:
    if len(stream_bytes) > _MAX_PDF_STREAM_BYTES:
        raise PdfResourceLimitError(
            "PDF stream exceeds the expanded byte limit."
        )
    if _looks_like_zlib_stream(stream_bytes):
        decompressed = _bounded_decompress(
            stream_bytes, max_output_bytes=max_output_bytes
        )
        if decompressed is not None:
            stream_bytes = decompressed
    return stream_bytes.decode("latin-1", errors="ignore")


def _validate_pdf_streams(pdf_bytes: bytes) -> None:
    stream_count = 0
    expanded_bytes = 0
    for stream_bytes in _iter_pdf_streams(pdf_bytes):
        stream_count += 1
        if stream_count > _MAX_PDF_STREAMS:
            raise PdfResourceLimitError(
                "PDF contains too many content streams."
            )
        remaining_bytes = _MAX_PDF_EXPANDED_BYTES - expanded_bytes
        if len(stream_bytes) > _MAX_PDF_STREAM_BYTES:
            raise PdfResourceLimitError(
                "PDF stream exceeds the expanded byte limit."
            )
        if _looks_like_zlib_stream(stream_bytes):
            decompressed = _bounded_decompress(
                stream_bytes,
                max_output_bytes=min(
                    _MAX_PDF_STREAM_BYTES, remaining_bytes
                ),
            )
            stream_size = (
                len(decompressed)
                if decompressed is not None
                else len(stream_bytes)
            )
        else:
            stream_size = len(stream_bytes)
        expanded_bytes += stream_size
        if expanded_bytes > _MAX_PDF_EXPANDED_BYTES:
            raise PdfResourceLimitError(
                "PDF streams exceed the total expanded byte limit."
            )


def _extract_text_fragments(content: str) -> List[str]:
    fragments: List[str] = []
    for match in _Tj_PATTERN.finditer(content):
        fragments.append(_decode_pdf_literal_string(match.group(1)))
    for match in _TJ_PATTERN.finditer(content):
        fragments.extend(_extract_tj_array(match.group(1)))
    return fragments


def _extract_tj_array(array_content: str) -> List[str]:
    fragments: List[str] = []
    for match in re.finditer(r"\((.*?)\)", array_content, re.DOTALL):
        fragments.append(_decode_pdf_literal_string(match.group(1)))
    return fragments


def _decode_pdf_literal_string(value: str) -> str:
    output: List[str] = []
    i = 0
    length = len(value)
    while i < length:
        char = value[i]
        if char != "\\":
            output.append(char)
            i += 1
            continue
        i += 1
        if i >= length:
            break
        esc = value[i]
        if esc in "nrtbf":
            output.append(
                {
                    "n": "\n",
                    "r": "\r",
                    "t": "\t",
                    "b": "\b",
                    "f": "\f",
                }[esc]
            )
            i += 1
        elif esc in ("\\", "(", ")"):
            output.append(esc)
            i += 1
        elif esc.isdigit():
            digits = esc
            i += 1
            for _ in range(2):
                if i < length and value[i].isdigit():
                    digits += value[i]
                    i += 1
                else:
                    break
            output.append(chr(int(digits, 8)))
        elif esc in ("\n", "\r"):
            if esc == "\r" and i + 1 < length and value[i + 1] == "\n":
                i += 1
            i += 1
        else:
            output.append(esc)
            i += 1
    return "".join(output)
