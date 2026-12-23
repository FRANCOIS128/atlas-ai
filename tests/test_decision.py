import json
from pathlib import Path

import pytest

from experiments.decision import choose


def test_default_is_derived_from_saved_run():
    from atlas.config import Settings

    summary = json.loads(Path("experiments/results/summary.json").read_bytes())
    assert choose(summary) == Settings.model_fields["retrieval_strategy"].default == "dense"


def row(recall=0.8, mrr=0.8, all_found=0.8, p95=200, errors=0, degraded=0):
    return {
        "metrics": {"recall@5": recall, "mrr@5": mrr, "all@5": all_found},
        "p95": p95,
        "errors": errors,
        "degraded": degraded,
        "setup_failures": 0,
    }


@pytest.mark.parametrize(
    "changed",
    [
        {"recall": 0.819999},
        {"p95": 350.001},
        {"mrr": 0.7799},
        {"all_found": 0.7999},
        {"degraded": 1},
        {"errors": 1},
    ],
)
def test_thresholds_and_excluded_diagnostics(changed):
    data = {"dense": row(), "rrf": row(**{"recall": 0.84, **changed}), "rrf20": row(1)}
    assert choose(data) == "dense"


def test_relative_latency_and_ties():
    data = {"dense": row(p95=50), "rrf": row(0.82, 0.78, p95=200), "rerank": row(0.85, p95=201)}
    assert choose(data) == "rrf"
    data["keyword"] = row(0.82, 0.78, p95=100)
    assert choose(data) == "keyword"
    data["dense"]["errors"] = 1
    with pytest.raises(ValueError):
        choose(data)
