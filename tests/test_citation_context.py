"""Read the immutable source behind a citation, even after a later revision."""

import json

import pymupdf

from atlas.answers import Citation


def upload(client, content, name="ridge.md", route="/documents"):
    return client.post(route, files={"file": (name, content)}).raise_for_status().json()


def context_url(document, passage):
    return (
        f"/documents/{document['id']}/versions/{document['version_id']}"
        f"/chunks/{passage['id']}/context"
    )


def test_context_is_bounded_and_keeps_the_cited_revision(client):
    other = upload(client, "A separate manual.")
    doc = upload(client, "\n\n".join(f"Ridge mode {i}." for i in range(7)))
    root = f"/documents/{doc['id']}"
    chunks = client.get(root + "/chunks").raise_for_status().json()
    target = context_url(doc, chunks[3])
    updated = upload(client, "Ridge has a single mode.", route=root + "/versions")
    (current,) = client.get(root + "/chunks").raise_for_status().json()
    assert client.get(target).json() == {
        "number": 1,
        "focus_id": chunks[3]["id"],
        "passages": chunks[1:6],
    }
    assert client.get(context_url(updated, current)).json() == {
        "number": 2,
        "focus_id": current["id"],
        "passages": [current],
    }
    assert client.get(context_url(updated, chunks[3])).status_code == 404
    assert client.get(context_url(dict(doc, id=other["id"]), chunks[3])).status_code == 404
    client.delete(root).raise_for_status()
    assert client.get(target).status_code == 410


def test_pdf_context_stays_on_the_physical_page(client):
    with pymupdf.open() as source:
        for value in (17, 29, 53):
            source.new_page().insert_text((40, 60), f"Ridge stores {value} clips.")
        doc = upload(client, source.tobytes(), name="ridge.pdf")
    _, middle, _ = client.get(f"/documents/{doc['id']}/chunks").raise_for_status().json()
    assert middle["page"] == 2 and "29 clips" in middle["text"]
    assert client.get(context_url(doc, middle)).json()["passages"] == [middle]


def test_history_keeps_unique_exact_quotes_in_claim_order(client, monkeypatch):
    one = "Ridge stores 17 clips."
    two = "Ridge exports in 8 seconds."
    text = f"{one} Check the indicator. {two}"
    upload(client, text)
    claims = [
        {"source_id": 1, "quote": two, "claim": "导出需要 8 秒。"},
        {"source_id": 1, "quote": one, "claim": "可保存 17 片段。"},
        {"source_id": 1, "quote": two, "claim": "导出时长为 8 秒。"},
    ]
    monkeypatch.setattr(
        client.app.state.models,
        "generate",
        lambda *_: json.dumps({"claims": claims}),
        raising=False,
    )
    root = "/collections/1/conversations"
    thread = client.post(root, json={"title": "Ridge"}).raise_for_status().json()
    url = f"{root}/{thread['id']}/messages"
    client.post(url, json={"question": "导出速度和容量？"}).raise_for_status()
    (entry,) = client.get(url).raise_for_status().json()
    (citation,) = entry["citations"]
    assert citation["excerpt"] == text
    assert citation.pop("quotes") == [two, one]
    assert Citation.model_validate(citation).quotes == []
