import subprocess

import pytest
from fastapi import HTTPException


def test_extractor_timeout_is_bounded_and_safe(monkeypatch):
    from atlas.extraction import extract_binary

    def timeout(*args, **kwargs):
        assert kwargs["timeout"] <= 15
        raise subprocess.TimeoutExpired("parser", 15, output=b"private input")

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(HTTPException) as exc:
        extract_binary("pdf", b"%PDF-1.7\n%%EOF")
    assert exc.value.status_code == 408 and "private" not in exc.value.detail


def test_word_reader_avoids_duplicate_merged_cells_and_rejects_nested_tables():
    from io import BytesIO

    from docx import Document

    from atlas.extraction import extract_binary

    body = Document()
    body.add_heading("Controls", 1)
    table = body.add_table(rows=1, cols=2)
    cell = table.cell(0, 0).merge(table.cell(0, 1))
    cell.text = "一次"
    stream = BytesIO()
    body.save(stream)
    parts, missing = extract_binary("docx", stream.getvalue())
    assert not missing
    assert parts == [{"text": "一次", "section": "Controls", "block": 2}]
    cell.add_table(1, 1)
    stream = BytesIO()
    body.save(stream)
    with pytest.raises(HTTPException) as exc:
        extract_binary("docx", stream.getvalue())
    assert exc.value.status_code == 422 and "nested" in exc.value.detail.lower()
