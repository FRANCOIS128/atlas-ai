import pytest

from visual.protocol import decision, lock


def test_locked_reference():
    spec = lock()
    assert len(spec["questions"]) == 14
    assert spec["baseline"] == "d1e0a7338b587a97b8cdbcc0e0fed0f4811b7dfb"
    assert spec["k"] == 5
    with pytest.raises(ValueError):
        lock(dict(spec, k=1))


def test_gate_boundaries():
    values = {
        "gain": 3,
        "page_gain": 3,
        "regions": 3,
        "lost": 0,
        "unsafe": 0,
        "absent": 2,
        "extra_ms": 3000,
        "build_ms": 60000,
        "extra_bytes": 131072,
        "reviewed": False,
    }
    assert decision(**values) == "on-demand"
    for key, n in {
        "gain": 2,
        "page_gain": 2,
        "regions": 2,
        "lost": 1,
        "unsafe": 1,
        "absent": 1,
        "extra_ms": 3001,
        "build_ms": 60001,
        "extra_bytes": 131073,
    }.items():
        assert decision(**(values | {key: n})) == "off"
    high = values | {
        "gain": 6,
        "page_gain": 6,
        "regions": 6,
        "reviewed": True,
        "extra_ms": 500,
        "build_ms": 15000,
    }
    assert decision(**high) == "default-eligible"
    assert decision(**(high | {"reviewed": False})) == "on-demand"
