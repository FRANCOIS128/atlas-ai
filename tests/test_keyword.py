import pytest
from sqlalchemy.orm import Session

from atlas.retrieval import Query, retrieve
from scripts.sandbox import retrieval_actor


def lookup(client, engine, text, **kwargs):
    with Session(engine, info={"actor": retrieval_actor(client)}) as db:
        return retrieve(db, None, Query(query=text, **kwargs), strategy="keyword")


@pytest.fixture
def inventory(client):
    for name, content in [
        ("a", "R-170 RD-041S read_grade_deg() HPV\n\n铜杉电池"),
        ("b", "R-17 RD-041 read_grade() HPF\n\n铜杉离线测点缓存"),
    ]:
        client.post("/documents", files={"file": (name + ".txt", content)}).raise_for_status()
    return client.get("/documents").json()


@pytest.mark.parametrize("token", ["r-17", "RD-041", "Read_Grade()", "hpf", "离线测点"])
def test_exact_terms(client, engine, inventory, token):
    hits = lookup(client, engine, token)
    assert [h.filename for h in hits] == ["b.txt"]


def test_scope_version_and_hostile_terms(client, engine, inventory):
    a, b = inventory
    assert lookup(client, engine, "hpf", document_ids=[a["id"]]) == []
    assert lookup(client, engine, "hpf", document_ids=[]) == []
    assert lookup(client, engine, "' ; -- % _ !") == []
    other = client.post("/collections", json={"name": "Other"}).json()["id"]
    assert lookup(client, engine, "HPF", collection_id=other) == []
    root = f"/documents/{b['id']}"
    client.post(root + "/versions", files={"file": ("b.txt", "R-17 HPX")}).raise_for_status()
    assert not lookup(client, engine, "hpf")
    assert len(lookup(client, engine, "HPX")) == 1
    client.delete(root).raise_for_status()
    assert not lookup(client, engine, "HPX")
