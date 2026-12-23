import shutil
from collections import Counter

import pytest

from experiments.devset import ROOT, read_set


def test_frozen_bilingual_evidence():
    manifest, cases = read_set()
    assert manifest["version"] == "atlas-dev-v1"
    assert {q["language"] for q in cases} == {"en", "zh"}
    types = Counter(q["kind"] for q in cases)
    assert all(
        types[k] >= 2
        for k in ("code", "abbreviation", "paraphrase", "cross_language", "comparison", "conflict")
    )
    assert len(cases) - types["unanswerable"] >= 40
    assert types["unanswerable"] >= 3
    assert len({tuple(q["scope"]) for q in cases}) > 1
    for q in cases:
        if q["kind"] in ("comparison", "conflict"):
            assert len({ref.split(":")[0] for ref in q["evidence"]}) >= 2


@pytest.mark.parametrize("part", ["manuals/reed1.txt", "queries.jsonl", "protocol.md"])
def test_changed_inputs_rejected(tmp_path, part):
    path = tmp_path / "dev"
    shutil.copytree(ROOT, path)
    with (path / part).open("ab") as stream:
        stream.write(b"!")
    with pytest.raises(ValueError, match="digest"):
        read_set(path)
