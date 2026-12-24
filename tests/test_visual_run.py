import pytest

from visual.run import check_hit, inputs


def test_request_excludes_annotations():
    case = {"file": "f.pdf", "page": 3, "fact": "gold", "box": [1, 2, 3, 4]}
    doc = {"id": 8, "version_id": 2, "filename": case["file"]}
    assert inputs("A3", doc) == {"document_ids": [8], "top_k": 5, "strategy": "dense"}
    hit = {"document_id": 8, "filename": "f.pdf", "version_id": 2, "page": 3}
    check_hit(hit, doc)
    for change in [{"filename": "x"}, {"document_id": 7}, {"version_id": 1}, {"page": None}]:
        with pytest.raises(ValueError):
            check_hit(hit | change, doc)


def test_control_contains_every_scoped_request():
    import json

    from evaluation.protocol import digest, frozen
    from visual.corpus import manifest
    from visual.protocol import ROOT, lock

    result = json.loads((ROOT / "text.json").read_text())
    assert result["protocol"] == digest(lock())
    assert result["corpus"] == digest(manifest())
    assert result["models"] == frozen()["models"]
    assert [r["id"] for r in result["rows"]] == list(lock()["questions"])
    for row in result["rows"]:
        doc = result["docs"][manifest()["cases"][row["id"]]["file"]]
        assert set(row["ranking"]) <= {c["id"] for c in doc["chunks"]}
        assert row["ms"] > 0
        assert all(c["page"] not in doc["ocr_pages"] for c in doc["chunks"])


@pytest.mark.parametrize("code,status", [(502, "invalid_citation"), (504, "model_timeout")])
def test_structured_failure_remains_a_measured_outcome(code, status):
    import httpx2 as http

    from visual.run import read_answer

    body = {"status": status, "answer": "", "citations": []}
    assert read_answer(http.Response(code, json=body)) == body


def test_recorded_answers_pass_the_live_response_check():
    import json

    import httpx2 as http

    from visual.protocol import ROOT
    from visual.run import read_answer

    for pair in (ROOT, ROOT / "recheck"):
        for arm in ("text", "ocr"):
            for row in json.loads((pair / f"{arm}.json").read_text())["rows"]:
                response = http.Response(row["http"], json=row["response"])
                assert read_answer(response) == row["response"]
