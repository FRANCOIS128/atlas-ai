from hashlib import sha256

from evaluation.citations import valid_citation, valid_hit
from evaluation.data import Dataset
from evaluation.protocol import digest

TEXT = "A green latch."
MANUAL = TEXT + "\n\nStop at dusk.\n"
DATA = Dataset("smoke", {"guide.txt": MANUAL}, [])
ROW = {
    "filename": "guide.txt",
    "section": "",
    "page": None,
    "block": None,
    "document_id": 1,
    "version_id": 2,
    "chunk_id": 3,
    "line_start": 1,
    "line_end": 1,
}
KEY = "guide.txt:1"
CAT = {KEY: {**ROW, "file_hash": sha256(MANUAL.encode()).hexdigest()}}
HIT = {**ROW, "locator": KEY, "text_hash": digest(TEXT)}
CITE = {**ROW, "source_id": 1, "excerpt": TEXT, "quotes": ["green latch"]}


def test_rank_identity_and_hash():
    assert valid_hit(DATA, CAT, HIT)
    assert not valid_hit(DATA, {}, HIT)
    assert not valid_hit(DATA, CAT, {**HIT, "locator": "guide.txt:3"})
    assert not valid_hit(DATA, CAT, {**HIT, "text_hash": digest("Stop at dusk.")})
    changed = Dataset("smoke", {"guide.txt": MANUAL + "New line."}, [])
    assert not valid_hit(changed, CAT, HIT)
    for key in ROW:
        assert not valid_hit(DATA, CAT, {k: v for k, v in HIT.items() if k != key})
        assert not valid_citation(DATA, CAT, [HIT], {k: v for k, v in CITE.items() if k != key})


def test_shared_invalid_ids_and_location():
    for field in ("document_id", "version_id", "chunk_id", "line_start", "line_end"):
        for bad in (True, False, 0, -1, 1.0):
            assert not valid_hit(DATA, {KEY: {**CAT[KEY], field: bad}}, {**HIT, field: bad})
        assert not valid_citation(DATA, CAT, [HIT], {**CITE, field: 9})


def test_citations_fail_independently():
    assert valid_citation(DATA, CAT, [HIT], CITE)
    assert valid_citation(DATA, CAT, [{}, HIT], {**CITE, "source_id": 2})
    for bad in [None, {}, {"source_id": 1}]:
        assert not valid_citation(DATA, CAT, [HIT], bad)
    for field, values in {
        "source_id": [0, True, 1.0, -1, 2],
        "quotes": [[], [" "], ["latch", "violet"], "green", [None]],
        "excerpt": ["green", "A blue latch."],
        "section": ["Other"],
        "page": [1],
        "document_id": [True],
    }.items():
        for value in values:
            assert not valid_citation(DATA, CAT, [HIT], {**CITE, field: value})
