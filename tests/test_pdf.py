import json
from uuid import uuid4

import pymupdf


def pdf_bytes(*pages: str) -> bytes:
    with pymupdf.open() as doc:
        for text in pages:
            page = doc.new_page()
            if text:
                space = page.insert_textbox((40, 40, 550, 800), text, fontsize=11)
                assert space >= 0, "The complete fixture must fit on its physical page."
        return doc.tobytes()


def upload(client, raw, route="/documents"):
    return client.post(route, files={"file": ("winds.pdf", raw, "application/pdf")})


def test_physical_pages_survive_retrieval_citation_and_revision(client, monkeypatch):
    first = "Breeze records 15 seconds of video."
    second = "Breeze records 65 seconds of video."
    raw = pdf_bytes(f"Printed page 9. {first}", f"Printed page 12. {second}")
    response = upload(client, raw)
    assert response.status_code == 200, response.text
    doc = response.json()
    assert doc["ocr_pages"] == []
    root = f"/documents/{doc['id']}"
    one, two = client.get(f"{root}/chunks").json()
    for page, chunk, label, expected, other in [
        (1, one, "Printed page 9", first, second),
        (2, two, "Printed page 12", second, first),
    ]:
        assert chunk["page"] == page and chunk["version_id"] == doc["version_id"]
        assert label in chunk["text"] and expected in chunk["text"]
        assert other not in chunk["text"]
        assert chunk["line_start"] is chunk["line_end"] is chunk["block"] is None

    query = "What duration appears on printed page 12?"
    hits = client.post("/search", json={"query": query}).json()
    assert {hit["chunk_id"]: hit["page"] for hit in hits} == {one["id"]: 1, two["id"]: 2}
    source = next(i for i, hit in enumerate(hits, 1) if hit["chunk_id"] == two["id"])
    claims = [{"source_id": source, "quote": second, "claim": second}]
    monkeypatch.setattr(
        client.app.state.models,
        "generate",
        lambda *_: json.dumps({"claims": claims}),
        raising=False,
    )
    answer = client.post("/ask", json={"question": query}).json()
    (cite,) = answer["citations"]
    assert cite["excerpt"] == two["text"] and cite["page"] == 2
    assert cite["version_id"] == doc["version_id"] and cite["chunk_id"] == two["id"]
    link = f"{root}/versions/{cite['version_id']}/chunks/{cite['chunk_id']}"
    changed = upload(client, pdf_bytes("Breeze records 70 seconds of video."), f"{root}/versions")
    assert changed.status_code == 200
    assert client.get(link).json() == two


def test_mixed_pdf_preserves_physical_gaps_and_reports_ocr_pages(client):
    raw = pdf_bytes("", "Breeze saves locally.", "", "Breeze supports USB export.")
    response = upload(client, raw)
    assert response.status_code == 200, response.text
    doc = response.json()
    assert doc["status"] == "indexed" and doc["ocr_pages"] == [1, 3]
    assert client.get("/documents").json() == [doc]
    chunks = client.get(f"/documents/{doc['id']}/chunks").json()
    assert [part["page"] for part in chunks] == [2, 4]


def test_textless_pdf_is_unsearchable_and_reports_all_pages(client):
    response = upload(client, pdf_bytes("", ""))
    assert response.status_code == 422
    assert response.json()["detail"] == {"code": "needs_ocr", "pages": [1, 2]}
    assert client.post("/search", json={"query": "Breeze"}).json() == []
    assert all(d["status"] != "indexed" for d in client.get("/documents").json())


def test_encrypted_broken_and_mislabeled_pdfs_are_rejected(client):
    with pymupdf.open(stream=pdf_bytes("Original sample."), filetype="pdf") as doc:
        locked = doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw=uuid4().hex,
            user_pw=uuid4().hex,
        )
    assert upload(client, locked).status_code == 422
    assert upload(client, b"%PDF-1.7\nnot a document\n%%EOF").status_code == 422
    assert upload(client, b"Plain text only").status_code == 415
    assert client.post("/search", json={"query": "sample"}).json() == []
