import pytest
from fastapi import HTTPException

from visual.gap import inventory, relationships


@pytest.mark.parametrize("error,reason", [(504, "timeout"), (503, "unavailable")])
def test_inventory_failure_preserves_ocr(error, reason):
    class Service:
        def request(self, *args, **kwargs):
            raise HTTPException(error)

    result = inventory(Service())
    assert result["status"] == reason and result["fallback"] == "ocr"
    assert "score" not in result


def test_capability_check_ignores_cloud():
    class Service:
        def request(self, route, **kwargs):
            if route == "tags":
                return {"models": [{"name": "local"}, {"name": "external"}]}
            assert route == "show"
            return {
                "capabilities": ["vision", "completion"],
                "remote_host": kwargs["model"] == "external",
            }

    assert inventory(Service())["count"] == 1


def test_table_and_arrow_gap():
    result = relationships()
    assert result["boost_ms"] == [36, 82]
    assert result["same_node_text"] and result["distinct_arrow_images"]
    assert result["direction"] == "unsupported"
