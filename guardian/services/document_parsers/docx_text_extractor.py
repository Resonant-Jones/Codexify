import io
import struct
import zipfile
from typing import List, Optional
from xml.etree import ElementTree as StdlibElementTree

from defusedxml import ElementTree as DefusedElementTree
from defusedxml.common import DefusedXmlException


class DocxTextExtractionError(RuntimeError):
    """Raised when DOCX text extraction fails."""


class DocxResourceLimitError(DocxTextExtractionError):
    """Raised when a DOCX exceeds a parser resource budget."""


_WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_NAMESPACE_MAP = {"w": _WORD_NAMESPACE}
MAX_DOCX_INPUT_BYTES = 24 * 1024 * 1024
_MAX_DOCX_ARCHIVE_MEMBERS = 256
_MAX_DOCX_CENTRAL_DIRECTORY_BYTES = 2 * 1024 * 1024
_MAX_DOCX_EXPANDED_BYTES = 32 * 1024 * 1024
_MAX_DOCX_MEMBER_BYTES = 16 * 1024 * 1024
_MAX_DOCX_COMPRESSION_RATIO = 200
_MAX_DOCX_XML_NODES = 100_000
_MAX_DOCX_TEXT_CHARS = 4 * 1024 * 1024
_MAX_DOCX_PARAGRAPHS = 20_000
_ALLOWED_COMPRESSIONS = {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
_ZIP_EOCD_SIGNATURE = b"PK\x05\x06"
_ZIP_CENTRAL_ENTRY_SIGNATURE = b"PK\x01\x02"
_ZIP_EOCD = struct.Struct("<4s4H2LH")
_ZIP_CENTRAL_ENTRY = struct.Struct("<4s6H3L5H2L")


def extract_docx_text(docx_bytes: bytes) -> str:
    """Extract plain text from DOCX bytes."""
    if not docx_bytes:
        raise DocxTextExtractionError("DOCX data is empty.")
    if len(docx_bytes) > MAX_DOCX_INPUT_BYTES:
        raise DocxResourceLimitError("DOCX input exceeds the byte limit.")

    _validate_zip_directory(docx_bytes)
    _validate_docx_archive(docx_bytes)

    reader = _load_docx_reader()
    if reader is not None:
        try:
            return _extract_with_reader(reader, docx_bytes)
        except DocxResourceLimitError:
            raise
        except Exception as exc:
            try:
                return _extract_with_fallback(docx_bytes)
            except DocxResourceLimitError:
                raise
            except Exception as fallback_exc:
                raise DocxTextExtractionError(
                    f"DOCX parsing failed: {exc}"
                ) from fallback_exc

    text = _extract_with_fallback(docx_bytes)
    if not text.strip():
        raise DocxTextExtractionError("No text could be extracted from DOCX.")
    return text


def _load_docx_reader():
    try:
        from docx import Document  # type: ignore

        return Document
    except Exception:
        return None


def _extract_with_reader(reader, docx_bytes: bytes) -> str:
    paragraphs: List[str] = []
    text_chars = 0
    document = reader(io.BytesIO(docx_bytes))
    for paragraph_count, paragraph in enumerate(document.paragraphs, start=1):
        if paragraph_count > _MAX_DOCX_PARAGRAPHS:
            raise DocxResourceLimitError(
                "DOCX paragraph count exceeds the parser limit."
            )
        text = (paragraph.text or "").strip()
        if text:
            text_chars += len(text)
            if text_chars > _MAX_DOCX_TEXT_CHARS:
                raise DocxResourceLimitError(
                    "DOCX extracted text exceeds the character limit."
                )
            paragraphs.append(text)
    if not paragraphs:
        raise DocxTextExtractionError("No text could be extracted from DOCX.")
    return "\n".join(paragraphs)


def _extract_with_fallback(docx_bytes: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as archive:
            document_info = archive.getinfo("word/document.xml")
            document_xml = _read_archive_member(archive, document_info)
    except KeyError as exc:
        raise DocxTextExtractionError(
            "DOCX file missing word/document.xml."
        ) from exc
    except zipfile.BadZipFile as exc:
        raise DocxTextExtractionError(
            "DOCX file is not a valid zip archive."
        ) from exc

    try:
        root = DefusedElementTree.fromstring(document_xml)
    except (DefusedXmlException, StdlibElementTree.ParseError) as exc:
        raise DocxTextExtractionError(
            "DOCX document.xml could not be parsed."
        ) from exc

    paragraphs: List[str] = []
    text_chars = 0
    for paragraph_count, paragraph in enumerate(
        root.findall(".//w:p", _NAMESPACE_MAP), start=1
    ):
        if paragraph_count > _MAX_DOCX_PARAGRAPHS:
            raise DocxResourceLimitError(
                "DOCX paragraph count exceeds the parser limit."
            )
        text = _extract_paragraph_text(paragraph)
        if text:
            text_chars += len(text)
            if text_chars > _MAX_DOCX_TEXT_CHARS:
                raise DocxResourceLimitError(
                    "DOCX extracted text exceeds the character limit."
                )
            paragraphs.append(text)

    if not paragraphs:
        raise DocxTextExtractionError("No text could be extracted from DOCX.")
    return "\n".join(paragraphs)


def _extract_paragraph_text(
    paragraph: StdlibElementTree.Element,
) -> Optional[str]:
    chunks: List[str] = []
    for node in paragraph.findall(".//w:t", _NAMESPACE_MAP):
        if node.text:
            chunks.append(node.text)
    text = "".join(chunks).strip()
    return text or None


def _validate_docx_archive(docx_bytes: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as archive:
            members = [info for info in archive.infolist() if not info.is_dir()]
            if len(members) > _MAX_DOCX_ARCHIVE_MEMBERS:
                raise DocxResourceLimitError(
                    "DOCX archive contains too many members."
                )

            expanded_bytes = 0
            xml_nodes = 0
            text_chars = 0
            found_document_xml = False
            for info in members:
                if info.flag_bits & 0x1:
                    raise DocxResourceLimitError(
                        "Encrypted DOCX archive members are not supported."
                    )
                if info.compress_type not in _ALLOWED_COMPRESSIONS:
                    raise DocxResourceLimitError(
                        "DOCX archive uses an unsupported compression method."
                    )
                if info.file_size > _MAX_DOCX_MEMBER_BYTES:
                    raise DocxResourceLimitError(
                        "DOCX archive member exceeds the expanded byte limit."
                    )

                expanded_bytes += info.file_size
                if expanded_bytes > _MAX_DOCX_EXPANDED_BYTES:
                    raise DocxResourceLimitError(
                        "DOCX archive exceeds the total expanded byte limit."
                    )
                if (
                    info.file_size > 1024 * 1024
                    and info.file_size
                    > max(info.compress_size, 1) * _MAX_DOCX_COMPRESSION_RATIO
                ):
                    raise DocxResourceLimitError(
                        "DOCX archive member exceeds the compression ratio limit."
                    )

                normalized_name = info.filename.replace("\\", "/").lower()
                if normalized_name == "word/document.xml":
                    found_document_xml = True
                if not normalized_name.endswith((".xml", ".rels")):
                    continue

                xml_bytes = _read_archive_member(archive, info)
                member_nodes, member_text_chars = _inspect_xml(xml_bytes)
                xml_nodes += member_nodes
                text_chars += member_text_chars
                if xml_nodes > _MAX_DOCX_XML_NODES:
                    raise DocxResourceLimitError(
                        "DOCX XML exceeds the node limit."
                    )
                if text_chars > _MAX_DOCX_TEXT_CHARS:
                    raise DocxResourceLimitError(
                        "DOCX XML text exceeds the character limit."
                    )

            if not found_document_xml:
                raise DocxTextExtractionError(
                    "DOCX file missing word/document.xml."
                )
    except DocxTextExtractionError:
        raise
    except zipfile.BadZipFile as exc:
        raise DocxTextExtractionError(
            "DOCX file is not a valid zip archive."
        ) from exc


def _validate_zip_directory(docx_bytes: bytes) -> None:
    minimum_eocd_size = _ZIP_EOCD.size
    search_start = max(0, len(docx_bytes) - (65_535 + minimum_eocd_size))
    search_end = len(docx_bytes)
    eocd_offset = -1
    eocd = None
    while search_end > search_start:
        candidate_offset = docx_bytes.rfind(
            _ZIP_EOCD_SIGNATURE, search_start, search_end
        )
        if candidate_offset == -1:
            break
        if candidate_offset + minimum_eocd_size <= len(docx_bytes):
            candidate = _ZIP_EOCD.unpack_from(docx_bytes, candidate_offset)
            if (
                candidate_offset + minimum_eocd_size + candidate[7]
                == len(docx_bytes)
            ):
                eocd_offset = candidate_offset
                eocd = candidate
                break
        search_end = candidate_offset
    if eocd is None:
        raise DocxTextExtractionError(
            "DOCX file is not a valid zip archive."
        )

    (
        _,
        disk_number,
        directory_disk,
        disk_entries,
        total_entries,
        directory_size,
        directory_offset,
        comment_size,
    ) = eocd
    if eocd_offset + minimum_eocd_size + comment_size != len(docx_bytes):
        raise DocxTextExtractionError(
            "DOCX zip directory has an invalid end record."
        )
    if disk_number or directory_disk or disk_entries != total_entries:
        raise DocxResourceLimitError(
            "Multi-disk DOCX archives are not supported."
        )
    if total_entries == 0xFFFF:
        raise DocxResourceLimitError("ZIP64 DOCX archives are not supported.")
    if total_entries > _MAX_DOCX_ARCHIVE_MEMBERS:
        raise DocxResourceLimitError(
            "DOCX archive contains too many members."
        )
    if directory_size > _MAX_DOCX_CENTRAL_DIRECTORY_BYTES:
        raise DocxResourceLimitError(
            "DOCX central directory exceeds the byte limit."
        )
    directory_end = directory_offset + directory_size
    if directory_end != eocd_offset or directory_end > len(docx_bytes):
        raise DocxTextExtractionError(
            "DOCX zip directory has invalid bounds."
        )

    entry_offset = directory_offset
    entry_count = 0
    while entry_offset < directory_end:
        if entry_offset + _ZIP_CENTRAL_ENTRY.size > directory_end:
            raise DocxTextExtractionError(
                "DOCX zip directory entry is truncated."
            )
        entry = _ZIP_CENTRAL_ENTRY.unpack_from(docx_bytes, entry_offset)
        if entry[0] != _ZIP_CENTRAL_ENTRY_SIGNATURE:
            raise DocxTextExtractionError(
                "DOCX zip directory entry is invalid."
            )
        filename_size, extra_size, entry_comment_size = entry[10:13]
        entry_offset += (
            _ZIP_CENTRAL_ENTRY.size
            + filename_size
            + extra_size
            + entry_comment_size
        )
        entry_count += 1
        if entry_count > _MAX_DOCX_ARCHIVE_MEMBERS:
            raise DocxResourceLimitError(
                "DOCX archive contains too many members."
            )
    if entry_offset != directory_end or entry_count != total_entries:
        raise DocxTextExtractionError(
            "DOCX zip directory entry count is invalid."
        )


def _read_archive_member(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo
) -> bytes:
    with archive.open(info) as member:
        content = member.read(_MAX_DOCX_MEMBER_BYTES + 1)
    if len(content) > _MAX_DOCX_MEMBER_BYTES:
        raise DocxResourceLimitError(
            "DOCX archive member exceeds the expanded byte limit."
        )
    return content


def _inspect_xml(xml_bytes: bytes) -> tuple[int, int]:
    node_count = 0
    text_chars = 0
    try:
        for _, element in DefusedElementTree.iterparse(
            io.BytesIO(xml_bytes), events=("end",)
        ):
            node_count += 1
            if node_count > _MAX_DOCX_XML_NODES:
                raise DocxResourceLimitError(
                    "DOCX XML exceeds the node limit."
                )
            if element.text:
                text_chars += len(element.text)
            if element.tail:
                text_chars += len(element.tail)
            if text_chars > _MAX_DOCX_TEXT_CHARS:
                raise DocxResourceLimitError(
                    "DOCX XML text exceeds the character limit."
                )
            element.clear()
    except DocxResourceLimitError:
        raise
    except (DefusedXmlException, StdlibElementTree.ParseError) as exc:
        raise DocxTextExtractionError(
            "DOCX XML contains unsafe or invalid markup."
        ) from exc
    return node_count, text_chars
