"""Only synthetic reviewer choices on a synthetic answer."""

import csv
import json

import pytest

from evaluation.blind import export, review
from evaluation.data import Dataset

DATA = Dataset(
    "smoke",
    {"f.txt": "Firefly stores 51 clips.", "m.txt": "Moth flies."},
    [
        {
            "id": "Q89",
            "scope": ["f.txt", "m.txt"],
            "question": "=UNSAFE()",
            "facts": [["secret-gold"]],
        }
    ],
)
META = {
    "dataset": DATA.fingerprint,
    "run_id": "named-model",
    "config_id": "hidden-config",
    "ids": ["Q89"],
}
ROWS = [
    {
        "query_id": "Q89",
        "run_id": "named-model",
        "config_id": "hidden-config",
        "status": "answered",
        "answer": "Firefly stores 51 clips. [1]\n@uncited\nAbsent [4]",
        "citations": [
            {
                "source_id": 1,
                "filename": "f.txt",
                "line_start": 1,
                "excerpt": "Firefly stores 51 clips.",
                "quotes": ["51 clips"],
            }
        ],
    }
]


def read_sheet(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_sheet(path, items):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=items[0])
        w.writeheader()
        w.writerows(items)


def test_blind_export_preserves_uncited_and_masks_identity(tmp_path):
    path = tmp_path / "a.csv"
    export(DATA, META, ROWS, path)
    with pytest.raises(FileExistsError):
        export(DATA, META, ROWS, path)
    sheet = read_sheet(path)
    assert len(sheet) == 3 and len({r["id"] for r in sheet}) == 3
    assert all(r["question"].startswith("'=") and "Moth flies." in r["sources"] for r in sheet)
    assert sorted(r["claim"] for r in sheet) == ["'@uncited", "Absent", "Firefly stores 51 clips."]
    assert [r["quotes"] for r in sheet if r["passage"]] == ["51 clips"]
    assert all(
        v not in path.read_text() for v in ("named-model", "hidden-config", "Q89", "secret-gold")
    )
    missing = review(DATA, META, ROWS)
    assert review(DATA, META, ROWS, [path]) == missing
    assert missing["n"] == 3 and missing["support"]["positive"]["value"] is None
    assert missing["correctness"]["pending"] == 3


def test_partial_decisions_and_independent_reviewers(tmp_path):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    export(DATA, META, ROWS, a)
    items = read_sheet(a)
    items[0].update(correctness="yes", support="no", reviewer="sample1", date="2025-01-01")
    write_sheet(a, items)
    with pytest.raises(ValueError):
        review(DATA, META, ROWS, [a, a])
    items[0].update(correctness="no", support="pending", reviewer="sample2")
    write_sheet(b, list(reversed(items)))
    result = review(DATA, META, ROWS, [a, b])
    assert "sample" not in json.dumps(result)
    assert result["correctness"]["positive"]["value"] == 1
    assert result["correctness"]["coverage"]["value"] == 1 / 3
    assert result["correctness"]["disagreement"]["value"] == 1
    assert result["support"]["disagreement"]["denominator"] == 0
    assert result["support"]["positive"]["value"] == 0


@pytest.mark.parametrize(
    "change",
    [
        {"claim": "edited"},
        {"correctness": "yes"},
        {"support": "true"},
        {"reviewer": "alias", "date": "2200-01-01", "support": "yes"},
    ],
)
def test_reject_modified_review(tmp_path, change):
    path = tmp_path / "sheet.csv"
    export(DATA, META, ROWS, path)
    items = read_sheet(path)
    items[0].update(change)
    write_sheet(path, items)
    with pytest.raises(ValueError):
        review(DATA, META, ROWS, [path])
    write_sheet(path, items[1:])
    with pytest.raises(ValueError):
        review(DATA, META, ROWS, [path])
