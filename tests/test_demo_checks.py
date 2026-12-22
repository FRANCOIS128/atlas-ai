import pytest

from scripts.demo import check_claims


def test_verified_facts_must_appear_in_the_claim_with_the_correct_source():
    response = {
        "status": "answered",
        "answer": "Finch 保存 20 秒。 [1]\nHeron 保存 90 秒。 [2]",
        "citations": [
            {"source_id": 1, "filename": "finch.md", "excerpt": "Finch saves 20 seconds."},
            {"source_id": 2, "filename": "heron.md", "excerpt": "Heron saves 90 seconds."},
        ],
    }
    expected = {"Finch": 20, "Heron": 90}
    check_claims(response, expected)
    response["answer"] = "Finch 保存 20 秒。 [2]\nHeron 保存 90 秒。 [1]"
    with pytest.raises(AssertionError):
        check_claims(response, expected)
    response["answer"] = "Finch 保存 20 秒。 [1]"
    with pytest.raises(AssertionError):
        check_claims(response, expected)
