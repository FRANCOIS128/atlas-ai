import csv

import pytest

from evaluation.data import admit, export, load, lock, validate


def test_review_is_bound_to_every_row_and_content(tmp_path):
    data = load("smoke")
    path = tmp_path / "review.csv"
    out = tmp_path / "lock.json"
    export(data, path)
    with pytest.raises(ValueError):
        lock(data, path, out)
    with pytest.raises(ValueError):
        admit(data, None)
    with path.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row.update(reviewer="synthetic-test-only", date="2026-01-01", decision="confirmed")

    def write(items):
        with path.open("w") as handle:
            writer = csv.DictWriter(handle, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(items)

    for bad in (rows[:-1], rows + [rows[0]], [{**rows[0], "question": "changed"}, *rows[1:]]):
        write(bad)
        with pytest.raises(ValueError):
            lock(data, path, out)
    write(rows)
    lock(data, path, out)
    assert admit(data, out)
    with pytest.raises(FileExistsError):
        lock(data, path, out)
    data.manuals["extra.txt"] = "different"
    with pytest.raises(ValueError):
        admit(data, out)


def test_malformed_locators_and_gold_rejected():
    data = load("smoke")
    q = data.cases[0]
    for patch in (
        {"evidence": [["unknown.txt:1"]]},
        {"answerable": False},
        {"facts": []},
        {"scope": []},
    ):
        with pytest.raises(ValueError):
            validate(data.manuals, [{**q, **patch}])


def test_locked_materials_are_disjoint_and_complete():
    from evaluation.data import manifest

    holdout = load("holdout")
    smoke = load("smoke")
    assert len(holdout.cases) == 96
    assert len({q["family"] for q in holdout.cases}) == 12
    assert not {q["family"] for q in holdout.cases} & {q["family"] for q in smoke.cases}
    assert not set(manifest("smoke")["files"].values()) & set(manifest("holdout")["files"].values())
    assert {q["lang"] for q in holdout.cases} == {"en", "zh"}
    assert {q["kind"] for q in holdout.cases} >= {
        "comparison",
        "conflict",
        "missing",
        "exact",
        "cross_language",
    }
    for data in (holdout, smoke):
        assert data.fingerprint == manifest(data.split)["fingerprint"]
        assert all(len(line) <= 800 for doc in data.manuals.values() for line in doc.splitlines())
        assert len({q["question"].casefold() for q in data.cases}) == len(data.cases)
