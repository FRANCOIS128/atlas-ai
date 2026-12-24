"""Arithmetic and failure cases for the independent offline Nacre scorer."""

import json

import pytest

from visual.protocol import ROOT
from visual.score import compare, overlap


@pytest.fixture
def pair():
    return [json.loads((ROOT / f"{arm}.json").read_text()) for arm in ("text", "ocr")]


def test_hand_check(pair):
    result = compare(*pair)
    text, ocr = (result[key]["total"] for key in ("text", "ocr"))
    assert [
        text[k] for k in ("answerable", "page_hits", "supported", "localized", "wrong_refusals")
    ] == [12, 6, 4, 4, 8]
    assert [
        ocr[k] for k in ("answerable", "page_hits", "supported", "localized", "wrong_refusals")
    ] == [12, 12, 9, 9, 2]
    assert ocr["correct_absences"] == text["correct_absences"] == 2
    assert ocr["invalid_citations"] == 1
    assert ocr["service_errors"] == ocr["unsupported"] == 0
    assert ocr["index_ms"] == 9289.353
    assert text["index_ms"] == 5222.288
    scan = result["ocr"]["types"]["scan"]
    assert (scan["p50_ms"], scan["p95_ms"]) == (1920.491, 1946.263)
    assert scan["index_ms"] == 6357.43
    assert result["ocr"]["types"]["table"]["supported"] == 1
    assert result["text"]["types"]["mixed-image"]["page_hits"] == 2
    assert result["text"]["types"]["mixed-image"]["supported"] == 0
    assert result["gate"]["gain"] == 5
    assert result["gate"]["page_gain"] == 6
    assert result["gate"]["extra_ms"] == 737.341
    assert result["gate"]["reviewed"] is False
    assert result["gate"]["unsafe"] == 0
    assert overlap([0, 0, 2, 2], [0, 0, 1, 2]) == 0.5
    assert overlap([0, 0, 1, 2], [1, 1, 2, 2]) == 0


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data.update(protocol="other"),
        lambda data: data.update(models={}),
        lambda data: data["docs"]["guide-b.pdf"].update(number=2),
        lambda data: data["rows"].pop(),
        lambda data: data["rows"][0].update(ranking=[2, 2]),
        lambda data: data["rows"][0].update(ranking=[8]),
        lambda data: data["rows"][0]["response"]["retrieval"]["options"].update(top_k=10),
    ],
)
def test_refuse_mixed_or_incomplete_evidence(pair, change):
    change(pair[1])
    with pytest.raises(ValueError):
        compare(*pair)


@pytest.mark.parametrize(
    "change",
    [
        lambda response: response.update(answer="82 milliseconds or 36 milliseconds [1]"),
        lambda response: response.update(answer="Blue boost is 82 seconds [1]"),
        lambda response: response.update(answer="Blue boost is 82 ms [2]"),
        lambda response: response["citations"][0].update(quotes=["82 ms"]),
        lambda response: response["citations"][0].update(version_id=999),
        lambda response: response["citations"][0].update(chunk_id=1),
        lambda response: response["citations"][0].update(page=1),
        lambda response: response["citations"][0].update(excerpt="Boost 82 ms"),
    ],
)
def test_cannot_credit_bad_evidence(pair, change):
    change(pair[1]["rows"][9]["response"])
    result = compare(*pair)
    assert result["ocr"]["total"]["supported"] == 8
    assert result["ocr"]["total"]["unsupported"] == 1
    assert result["gate"]["unsafe"] == 1


def test_timeout_does_not_count_as_refusal(pair):
    pair[1]["rows"][-1].update(
        http=504, response={"status": "model_timeout", "citations": [], "answer": ""}
    )
    result = compare(*pair)
    assert result["ocr"]["total"]["service_errors"] == 1
    assert result["gate"]["unsafe"] == 1
    assert result["gate"]["absent"] == 1


def test_swapped_column_and_ambiguous_arrow(pair):
    """The same OCR row with a swapped header does not support Boost."""
    record = pair[1]
    doc = record["docs"]["guide-b.pdf"]
    table = next(c for c in doc["chunks"] if c["page"] == 2)
    table["text"] = table["text"].replace("Normal  Boost", "Boost  Normal")
    record["rows"][9]["response"]["citations"][0]["excerpt"] = table["text"]
    row = record["rows"][10]
    diagram = next(c for c in doc["chunks"] if c["page"] == 3)
    row["response"].update(
        status="answered",
        answer="The arrow points from outlet to inlet. [1]",
        citations=[
            {
                **diagram,
                "document_id": doc["id"],
                "chunk_id": diagram["id"],
                "source_id": 1,
                "excerpt": diagram["text"],
                "quotes": ["INLET  OUTLET"],
            }
        ],
    )
    summary = compare(*pair)["ocr"]
    assert summary["types"]["table"]["supported"] == 0
    assert summary["types"]["diagram"]["supported"] == 0
    assert summary["total"]["unsupported"] == 2


def test_saved_summary_replays(pair):
    assert compare(*pair) == json.loads((ROOT / "comparison.json").read_text())
