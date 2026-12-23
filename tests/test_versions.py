import json


def upload(client, body, route="/documents", name="manual.md"):
    result = client.post(route, files={"file": (name, body)})
    assert result.status_code == 200, result.text
    return result.json()


def test_matching_filenames_do_not_join_unrelated_manuals(client):
    first = upload(client, "Kite holds 20 files.")
    second = upload(client, "Kestrel holds 60 files.")
    assert first["id"] != second["id"]
    assert first["number"] == second["number"] == 1
    assert upload(client, "Kite holds 20 files.") == first
    for doc in [first, second]:
        assert client.get(f"/documents/{doc['id']}/versions").json() == [doc]
    (part,) = client.get(f"/documents/{first['id']}/chunks").json()
    wrong = f"/documents/{second['id']}/versions/{first['version_id']}/chunks/{part['id']}"
    assert client.get(wrong).status_code == 404


def test_retrying_a_previous_version_keeps_the_current_source(client):
    first = upload(client, "Kite holds 20 files.")
    root = f"/documents/{first['id']}"
    (original,) = client.get(f"{root}/chunks").json()
    second = upload(client, "Kite holds 45 files.", f"{root}/versions", "new.md")
    assert second["id"] == first["id"] and second["number"] == 2
    assert second["version_id"] != first["version_id"]
    assert second["status"] == "indexed"
    assert upload(client, "Kite holds 45 files.", f"{root}/versions", "again.md") == second
    assert upload(client, "Kite holds 20 files.", f"{root}/versions") == first
    assert client.get(f"{root}/versions").json() == [first, second]
    assert client.get("/documents").json() == [second]
    (current,) = client.get(f"{root}/chunks").json()
    assert current["version_id"] == second["version_id"]
    assert current["text"] == "Kite holds 45 files." and current["filename"] == "new.md"
    assert current["id"] != original["id"]
    old = f"{root}/versions/{first['version_id']}/chunks"
    assert client.get(f"{old}/{original['id']}").json() == original
    assert client.get(f"{old}/{current['id']}").status_code == 404


def test_search_and_answer_reference_the_same_version_and_lines(client, monkeypatch):
    first = upload(client, "# Kite\n\nKite holds 20 files.")
    root = f"/documents/{first['id']}"
    fact = "Kite holds 45 files."
    version = upload(client, f"# Kite\n\n{fact}", f"{root}/versions")
    question = "How many files does Kite hold?"
    (hit,) = client.post("/search", json={"query": question}).json()
    assert hit["text"] == fact
    claims = [{"source_id": 1, "quote": fact, "claim": fact}]
    monkeypatch.setattr(
        client.app.state.models,
        "generate",
        lambda *_: json.dumps({"claims": claims}),
        raising=False,
    )
    answer = client.post("/ask", json={"question": question}).json()
    (cite,) = answer["citations"]
    assert cite["excerpt"] == fact
    assert hit["chunk_id"] == cite["chunk_id"]
    for source in (hit, cite):
        assert source["document_id"] == first["id"]
        assert source["version_id"] == version["version_id"]
        assert source["page"] is None and source["block"] is None
        assert source["section"] == "Kite"
        assert source["line_start"] == source["line_end"] == 3
    link = f"{root}/versions/{cite['version_id']}/chunks/{cite['chunk_id']}"
    upload(client, "Kite holds 90 files.", f"{root}/versions")
    assert client.get(link).json()["text"] == fact
