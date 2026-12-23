import json
from io import BytesIO

from docx import Document


def docx_bytes(document):
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def upload(client, document, route="/documents"):
    result = client.post(route, files={"file": ("guide.docx", docx_bytes(document))})
    assert result.status_code == 200, result.text
    return result.json()


def test_interleaved_word_blocks_and_historical_table_citation(client, monkeypatch):
    manual = Document()
    manual.add_heading("Swallow", level=1)
    manual.add_heading("存储", level=2)
    manual.add_paragraph("First release.")
    manual.add_paragraph()
    table = manual.add_table(rows=2, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Mode"
    table.cell(0, 2).text = "Capacity"
    table.cell(1, 0).text = "离线"
    table.cell(1, 2).text = "35 files"
    manual.add_paragraph("Files stay on this machine.")
    manual.add_heading("存储", level=2)
    manual.add_paragraph("新版支持 68 个文件。")
    manual.add_heading("Export", level=1)
    manual.add_paragraph("Use USB.")
    doc = upload(client, manual)
    root = f"/documents/{doc['id']}"
    chunks = client.get(f"{root}/chunks").json()
    assert [(c["block"], c["section"], c["text"]) for c in chunks] == [
        (3, "Swallow / 存储", "First release."),
        (5, "Swallow / 存储", "Mode | Capacity"),
        (6, "Swallow / 存储", "离线 | 35 files"),
        (7, "Swallow / 存储", "Files stay on this machine."),
        (9, "Swallow / 存储", "新版支持 68 个文件。"),
        (11, "Export", "Use USB."),
    ]
    question = "首版离线支持几个文件？"
    hits = client.post("/search", json={"query": question, "top_k": 10}).json()
    rank, hit = next((i, h) for i, h in enumerate(hits, 1) if h["block"] == 6)
    quote = "离线 | 35 files"
    claims = [{"source_id": rank, "quote": quote, "claim": "首版离线支持 35 个文件。"}]
    monkeypatch.setattr(
        client.app.state.models,
        "generate",
        lambda *_: json.dumps({"claims": claims}),
        raising=False,
    )
    result = client.post("/ask", json={"question": question, "top_k": 10}).json()
    (cite,) = result["citations"]
    assert cite["excerpt"] == hit["text"] == quote
    assert hit["chunk_id"] == cite["chunk_id"] == chunks[2]["id"]
    for item in [chunks[2], hit, cite]:
        assert item["version_id"] == doc["version_id"]
        assert item["block"] == 6 and item["section"] == "Swallow / 存储"
        assert item["page"] is item["line_start"] is item["line_end"] is None
    link = f"{root}/versions/{cite['version_id']}/chunks/{cite['chunk_id']}"
    table.cell(1, 2).text = "45 files"
    upload(client, manual, f"{root}/versions")
    assert client.get(link).json() == chunks[2]


def test_long_word_paragraph_keeps_its_original_block(client):
    manual = Document()
    original = "测" * 799 + "试😀" * 405
    manual.add_paragraph(original)
    manual.add_paragraph("Next block.")
    doc = upload(client, manual)
    chunks = client.get(f"/documents/{doc['id']}/chunks").json()
    assert [c["block"] for c in chunks] == [1, 1, 1, 2]
    assert all(len(c["text"]) <= 800 for c in chunks)
    assert "".join(c["text"] for c in chunks[:-1]) == original
    assert chunks[-1]["text"] == "Next block."


def test_empty_damaged_and_unsupported_word_files(client):
    doc = Document()
    doc.add_heading("Only a heading", level=1)
    doc.add_paragraph()
    raw = docx_bytes(doc)
    for name, data, status in [
        ("heading.docx", raw, 422),
        ("broken.docx", raw[:-12], 422),
        ("legacy.doc", raw, 415),
        ("macro.docm", raw, 415),
    ]:
        response = client.post("/documents", files={"file": (name, data)})
        assert response.status_code == status, response.text
    assert client.post("/search", json={"query": "heading"}).json() == []
