import pytest

from evaluation.protocol import digest, frozen, product, verify


def test_frozen_trace_and_drift():
    cfg = frozen()
    assert cfg["k"] == 5 and cfg["strategy"] == "dense" and cfg["depth"] == 10
    assert len(cfg["models"]) == 2
    verify(cfg, product(), cfg["models"], cfg["machine"])
    with pytest.raises(ValueError):
        verify(cfg, "changed", cfg["models"], cfg["machine"])
    with pytest.raises(ValueError):
        verify(cfg, product(), {"tag": "changed"}, cfg["machine"])
    assert digest({"b": 1, "a": 2}) == digest({"a": 2, "b": 1})
    assert digest(cfg) != digest({**cfg, "k": 10})
