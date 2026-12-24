from shutil import copytree

import pytest

from experiments import report
from scripts import replay_dev


def test_replay_development_evidence_offline(tmp_path):
    output = tmp_path / "development"
    original = report.OUTPUT
    source = replay_dev.RESULTS
    before = {file.name: file.read_bytes() for file in source.iterdir() if file.is_file()}

    assert replay_dev.replay_dev(output) == {
        "selected": "dense",
        "fingerprint": "00a7e58ed994ea0946e590f49c497f715cb6d1912be5a8589b0c0b476a304777",
        "observations": 876,
    }
    assert report.OUTPUT == original
    for name in ("rankings.md", "summary.json"):
        assert (output / name).read_bytes() == before[name]
    assert before == {file.name: file.read_bytes() for file in source.iterdir() if file.is_file()}


@pytest.mark.parametrize("name", ["rankings.md", "summary.json"])
def test_rejects_one_byte_drift_without_replacing_the_reference(tmp_path, monkeypatch, name):
    source = copytree(replay_dev.RESULTS, tmp_path / "reference")
    monkeypatch.setattr(replay_dev, "RESULTS", source)
    changed = (source / name).read_bytes() + b"\n"
    (source / name).write_bytes(changed)
    with pytest.raises(ValueError, match=name):
        replay_dev.replay_dev(tmp_path / "output")
    assert (source / name).read_bytes() == changed
    assert not (tmp_path / "output").exists()


def test_refuses_to_write_into_reference_directory(tmp_path, monkeypatch):
    source = copytree(replay_dev.RESULTS, tmp_path / "reference")
    monkeypatch.setattr(replay_dev, "RESULTS", source)
    with pytest.raises(ValueError, match="reference"):
        replay_dev.replay_dev(source)
