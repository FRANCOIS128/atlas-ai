from io import BytesIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import pytest
from fastapi import HTTPException

from atlas import validation

TYPES = b"""<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Override PartName="/word/document.xml"
ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
BODY = b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>'
PARTS = [("[Content_Types].xml", TYPES), ("word/document.xml", BODY)]


def package(parts=PARTS, compression=ZIP_DEFLATED):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=compression) as doc:
        for member, data in parts:
            doc.writestr(member, data)
    return stream.getvalue()


def rejected(name, raw, code):
    with pytest.raises(HTTPException) as exc:
        validation.validate_payload(name, raw)
    assert exc.value.status_code == code


def test_valid_text_pdf_and_word_containers():
    validation.validate_payload("guide.MD", b"# Offline guide")
    validation.validate_payload("sheet.PDF", b"%PDF-1.7\n1 0 obj\nendobj\n%%EOF\r\n")
    validation.validate_payload("guide.DOCX", package())
    validation.validate_payload("guide.docx", package(compression=ZIP_STORED))


@pytest.mark.parametrize(
    "name,raw",
    [
        ("guide.txt", b"%PDF-1.7\n%%EOF"),
        ("guide.md", package()),
        ("guide.txt", bytes.fromhex("d0cf11e0a1b11ae1")),
        ("guide.pdf", package()),
        ("guide.docx", b"plain text"),
        ("guide.docm", package()),
    ],
)
def test_mismatched_format(name, raw):
    rejected(name, raw, 415)


def test_incomplete_files_and_corrupt_zip_payload():
    rejected("guide.pdf", b"%PDF-1.7\ntruncated", 422)
    rejected("guide.docx", package()[:-12], 422)
    rejected("guide.docx", package(PARTS[:1]), 422)
    rejected("guide.docx", package(PARTS[1:]), 422)
    doc = package(PARTS + [("word/media/image.png", b"original")], ZIP_STORED)
    rejected("guide.docx", doc.replace(b"original", b"tampered"), 422)


@pytest.mark.parametrize("member", ["../secret", "/abs", "word/../a", "a\\b", "C:/a"])
def test_invalid_paths(member):
    rejected("guide.docx", package(PARTS + [(member, b"text")]), 422)


def test_encrypted_duplicate_and_macro_content():
    encrypted = bytearray(package())
    encrypted[encrypted.index(b"PK\x01\x02") + 8] |= 1
    rejected("guide.docx", bytes(encrypted), 422)
    with pytest.warns(UserWarning, match="Duplicate name"):
        duplicate = package(PARTS + PARTS[:1])
    rejected("guide.docx", duplicate, 422)
    rejected("guide.docx", package(PARTS + [("word/vbaProject.bin", b"macro")]), 415)
    macro = TYPES.replace(b"wordprocessingml.document", b"ms-word.document.macroEnabled")
    rejected("guide.docx", package([(PARTS[0][0], macro), PARTS[1]]), 415)


def test_entry_count_and_inflation_limits():
    rejected("guide.docx", package(PARTS + [(str(i), b"") for i in range(1023)]), 413)
    oversized = package(PARTS + [("word/media/item", b"a" * (32 * 1024 * 1024))])
    assert len(oversized) < 1024 * 1024
    rejected("guide.docx", oversized, 413)


def test_docx_validation_has_one_total_deadline(monkeypatch):
    clock = iter([0, 1, 2, 3, 4, 5, 6, 7, 8])
    monkeypatch.setattr(validation, "monotonic", lambda: next(clock, 9))
    rejected("guide.docx", package(PARTS + [("word/media/item", b"a" * 700_000)]), 408)


def test_underreported_member_size_cannot_bypass_total_limit(monkeypatch):
    payload = bytearray(package(PARTS + [("word/media/item", b"a" * 200_000)]))
    # The central directory claims this part costs one byte. The stream is much larger.
    offset = payload.rindex(b"PK\x01\x02") + 24
    payload[offset : offset + 4] = (1).to_bytes(4, "little")
    monkeypatch.setattr(validation, "MAX_EXPANDED", len(TYPES) + len(BODY) + 100_000)
    rejected("guide.docx", bytes(payload), 413)


def test_word_xml_with_document_type_is_outside_the_supported_subset():
    body = b"<!DOCTYPE document>" + BODY
    rejected("body.docx", package([PARTS[0], ("word/document.xml", body)]), 422)
