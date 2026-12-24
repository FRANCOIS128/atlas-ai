from pathlib import Path

import pytest

from evaluation.report import ARCHIVE, SUMMARY, build, encode, main


def test_recompute_every_report_field(capsys):
    summary = build(ARCHIVE)
    assert encode(summary).encode() == SUMMARY.read_bytes()
    assert summary["status"] == "provisional" and summary["split"] == "smoke"
    assert summary["rules"]["n"] == summary["usage"]["all"]["n"] == 8
    assert summary["human"]["correctness"]["coverage"]["denominator"] == 6
    assert summary["human"]["support"]["positive"]["value"] is None
    assert summary["questions"]["S01"]["model"]["status"] == "invalid_citation"
    assert summary["questions"]["S01"]["rules"]["facts"] == [False]
    assert summary["questions"]["S01"]["event"] == "00000003.json"
    assert summary["usage"]["all"]["ms"]["first_answer"]["n"] == 4
    assert summary["usage"]["all"]["tokens"]["generated_tokens"] == {"sum": 524, "n": 8}
    main(["--check"])
    assert "Verified" in capsys.readouterr().out


def test_report_refuses_drift_or_partial_input(monkeypatch):
    for key in ("pilot-3", "pilot-5"):
        with pytest.raises(ValueError, match="incomplete"):
            build(ARCHIVE.parent / key)
    with pytest.raises(ValueError):
        build(ARCHIVE, labels=Path("unrelated.lock"))
    monkeypatch.setattr("evaluation.report.configuration", lambda *a: {"driver": "unknown"})
    with pytest.raises(ValueError, match="configuration"):
        build(ARCHIVE)


def test_changed_summary_fails_check(tmp_path, monkeypatch):
    other = tmp_path / "other.json"
    other.write_text("{}")
    monkeypatch.setattr("evaluation.report.SUMMARY", other)
    with pytest.raises(ValueError, match="summary"):
        main(["--check"])
    assert other.read_text() == "{}"
