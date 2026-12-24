"""Only visible manual content may influence the retrieval arms."""

import re
from hashlib import sha256

import pymupdf
import pytest

from visual.corpus import files, manifest
from visual.protocol import lock


@pytest.fixture(scope="module")
def corpus():
    return files()


def test_corpus_rebuild_and_integrity(corpus):
    assert corpus == files()
    data = manifest()
    assert set(data["cases"]) == set(lock()["questions"])
    assert data["files"] == {key: sha256(raw).hexdigest() for key, raw in corpus.items()}
    assert len(corpus) == 4


@pytest.mark.parametrize("edition", ["A", "B"])
def test_visible_layers_and_counterfactuals(corpus, edition):
    cases = manifest()["cases"]
    leaf, scan, table, arrow, left, right, absent = [cases[edition + str(i)] for i in range(1, 8)]
    assert leaf["fact"] == scan["fact"]
    assert len({case["file"] for case in (scan, table, arrow, left, right, absent)}) == 1
    assert absent["page"] == 5 and absent["box"] is None
    assert absent["fact"] is None and not absent["allowed"]
    assert all(cases["A" + i]["allowed"] != cases["B" + i]["allowed"] for i in "123456")

    for row in (leaf, scan):
        name = row["file"]
        raw = corpus[name]
        assert len(raw) <= 1024 * 1024
        assert re.fullmatch(r"(leaf|guide)-[ab]\.pdf", name)
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            assert not doc.is_repaired and not doc.get_toc() and not doc.embfile_count()
            assert not doc.get_xml_metadata()
            assert not any(value for key, value in doc.metadata.items() if key != "format")
            for xref in range(1, doc.xref_length()):
                assert not re.search(
                    r"/(Alt|ActualText|StructTreeRoot|OCProperties)\b", doc.xref_object(xref)
                )
            for page in doc:
                assert not page.first_annot and not page.first_widget
                assert all(
                    span["type"] == 0 and span["opacity"] == 1 for span in page.get_texttrace()
                )
            if row is leaf:
                assert len(doc) == 1
                assert doc[0].get_text().strip() == leaf["fact"]
                assert not doc[0].get_images()
                continue
            assert len(doc) == 5
            assert doc[0].rotation == (90 if edition == "B" else 0)
            assert [p.get_text().strip() for p in doc] == [
                "",
                "",
                "",
                left["fact"],
                "Store the Nacre case in a dry cabinet.",
            ]
            for case in (scan, table, arrow, right):
                page = doc[case["page"] - 1]
                (image,) = page.get_image_info()
                assert image["bbox"] == pytest.approx(case["box"], abs=0.01)
                assert pymupdf.Rect(case["box"]) in page.cropbox
            assert not pymupdf.Rect(left["box"]).intersects(pymupdf.Rect(right["box"]))
