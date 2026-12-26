import pytest

from evaluation.protocol import digest, frozen, product, verify
from evaluation.replay import replay_source


def test_frozen_trace_and_drift():
    cfg = frozen()
    assert cfg["k"] == 5 and cfg["strategy"] == "dense" and cfg["depth"] == 10
    assert len(cfg["models"]) == 2
    verify(cfg, cfg["product_hash"], cfg["models"], cfg["machine"])
    assert replay_source(product())
    assert replay_source(cfg["product_hash"])
    assert not replay_source("changed")
    # The bilingual API can replay old journals, never pose as the frozen runtime.
    with pytest.raises(ValueError, match="product_hash"):
        verify(cfg, product(), cfg["models"], cfg["machine"])
    with pytest.raises(ValueError):
        verify(cfg, "changed", cfg["models"], cfg["machine"])
    with pytest.raises(ValueError):
        verify(cfg, cfg["product_hash"], {"tag": "changed"}, cfg["machine"])
    assert digest({"b": 1, "a": 2}) == digest({"a": 2, "b": 1})
    assert digest(cfg) != digest({**cfg, "k": 10})
