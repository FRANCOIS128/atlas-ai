import pytest

from scripts.showcase import EDITIONS, verify


def result():
    return {
        "status": "answered",
        "answer": "Finch R1 为 20 秒。[2]\nFinch R2 为 47 秒。[1]",
        "citations": [
            {
                "source_id": i,
                "filename": name,
                "line_start": 5,
                "line_end": 5,
                "excerpt": body.splitlines()[4],
            }
            for i, (name, body) in zip((2, 1), EDITIONS.items(), strict=True)
        ],
    }


def test_demo_tracks_versions_even_when_citations_are_out_of_order():
    verify(result())
    answer = result()
    answer["answer"] = "Finch R1 为 47 秒。[1]\nFinch R2 为 20 秒。[2]"
    with pytest.raises(ValueError):
        verify(answer)


@pytest.mark.parametrize(
    "field,value",
    [("line_start", 2), ("line_end", 6), ("excerpt", "an unrelated fact"), ("source_id", 1)],
)
def test_demo_rejects_moved_or_unrelated_sources(field, value):
    answer = result()
    answer["citations"][0][field] = value
    with pytest.raises(ValueError):
        verify(answer)


def test_repeat_setup_preserves_the_team_and_rejects_other_libraries(team):
    from fastapi.testclient import TestClient

    from atlas.auth import provision
    from atlas.main import create_app
    from scripts.sandbox import authenticated, credentials
    from scripts.showcase import library

    with (
        TestClient(create_app(team.settings)) as owner,
        TestClient(create_app(team.settings)) as reader,
    ):
        for client, name in [(owner, "demo-owner"), (reader, "demo-reader")]:
            provision(team.settings, **credentials(team.settings, name))
            authenticated(client, team.settings, name)
        cid = library(owner, reader)
        assert library(owner, reader) == cid
        assert reader.get("/collections").json() == [{"id": cid, "name": "Library"}]
        assert reader.post("/collections", json={"name": "Blocked"}).status_code == 403
        original = team.owner.get("/workspaces").json()
        with pytest.raises(RuntimeError, match="Unexpected workspace"):
            library(team.owner, reader)
        assert team.owner.get("/workspaces").json() == original
