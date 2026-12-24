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
