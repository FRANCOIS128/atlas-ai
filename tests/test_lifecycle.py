import os
from io import BytesIO

import pymupdf
import pytest
from docx import Document


def test_lifecycle_facts_and_coordinates_are_in_the_originals():
    from scripts.lifecycle import pdf_manual, word_manual

    for seconds in (24, 58):
        with pymupdf.open(stream=pdf_manual(seconds), filetype="pdf") as pdf:
            assert len(pdf) == 2
            assert f"{seconds} seconds" in pdf[1].get_text()
            assert "Replay" not in pdf[0].get_text()
    word = Document(BytesIO(word_manual()))
    assert [p.text for p in word.paragraphs[:2]] == ["Robin Console", "Offline storage"]
    assert "73 reports" in word.paragraphs[2].text


def test_lifecycle_rejects_right_excerpt_from_the_wrong_version():
    from scripts.lifecycle import verify_answer

    job = {"document_id": 1, "version_id": 2}
    wrong = {
        "document_id": 1,
        "version_id": 1,
        "chunk_id": 3,
        "page": 2,
        "source_id": 1,
        "excerpt": "24 seconds",
    }
    result = {"status": "answered", "answer": "保存 24 秒。 [1]", "citations": [wrong]}
    with pytest.raises(AssertionError):
        verify_answer(result, job, "24", {"page": 2})


@pytest.mark.skipif(
    os.getenv("ATLAS_REAL") != "1", reason="requires live Ollama and local services"
)
def test_real_document_lifecycle():
    from scripts.lifecycle import demonstrate

    demonstrate()
