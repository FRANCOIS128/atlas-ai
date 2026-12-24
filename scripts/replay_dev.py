"""Replay the historical development run without changing the tracked evidence."""

import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest.mock import patch

from experiments import report
from experiments.decision import choose

RESULTS = Path(__file__).resolve().parents[1] / "experiments" / "results"


def replay_dev(output: Path) -> dict:
    """Publish both reports to a new directory only after exact offline verification."""
    if output.resolve().is_relative_to(RESULTS.resolve()):
        raise ValueError("Keep replay output outside the reference directory")
    with TemporaryDirectory() as scratch:
        generated = Path(scratch)
        with patch.object(report, "OUTPUT", generated):
            summary = report.rebuild(RESULTS)
        for name in ("rankings.md", "summary.json"):
            if (generated / name).read_bytes() != (RESULTS / name).read_bytes():
                raise ValueError(f"Development replay differs from {name}")
        copytree(generated, output)
    return {
        "selected": choose(summary),
        "fingerprint": json.loads((RESULTS / "run.json").read_bytes())["fingerprint"],
        "observations": len((RESULTS / "requests.jsonl").read_bytes().splitlines()),
    }
