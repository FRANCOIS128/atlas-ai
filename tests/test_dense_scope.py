from sqlalchemy.orm import Session

from atlas.retrieval import Query, retrieve
from scripts.sandbox import retrieval_actor


def test_ties_and_document_filters_before_limit(client):
    def upload(name, text, suffix=""):
        return (
            client.post("/documents" + suffix, files={"file": (name, text)})
            .raise_for_status()
            .json()["id"]
        )

    z = upload("z.txt", "third")
    upload("a.txt", "first\n\nsecond")
    other = client.post("/collections", json={"name": "Other"}).json()["id"]
    hidden = upload("0.txt", "out", f"?collection_id={other}")

    def search(ids):
        return (
            client.post("/search", json={"query": "test", "top_k": 1, "document_ids": ids})
            .raise_for_status()
            .json()
        )

    assert search(None)[0]["text"] == "first"
    assert search([hidden, z])[0]["text"] == "third"
    assert search([]) == search([hidden]) == []


def test_persistent_labels_survive_database_id_changes(client, engine):
    from experiments.baseline import import_index

    client.post("/documents", files={"file": ("0.txt", "out of scope")}).raise_for_status()
    index = import_index(client)
    assert len(index.labels) == 57
    with Session(engine, info={"actor": retrieval_actor(client)}) as db:
        query = Query(query="test", document_ids=[index.documents["reed1"]])
        hits = retrieve(db, client.app.state.models, query)
    assert index.ranks(hits) == ["reed1:1", "reed1:3", "reed1:5", "reed1:7", "reed1:9"]
