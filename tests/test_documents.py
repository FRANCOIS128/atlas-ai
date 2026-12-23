import pytest
from fastapi.testclient import TestClient

from atlas.main import create_app
from scripts.sandbox import authenticated


def upload(client, name, data):
    return client.post("/documents", files={"file": (name, data)})


def test_persistent_source_locations_and_duplicates(client, test_settings):
    guide = "# Guide\r\n## Setup\r\nStart here.\r\nKeep going.\r\n\r\nLast line."
    first = upload(client, "guide.md", guide)
    assert first.status_code == 200
    doc_id = first.json()["id"]
    assert upload(client, "guide.md", guide).json()["id"] == doc_id
    assert upload(client, "faq.txt", "# Plain text").json()["id"] != doc_id
    route = f"/documents/{doc_id}/chunks"
    original = client.get(route).json()
    assert original[0]["filename"] == "guide.md"
    assert [
        (c["position"], c["section"], c["line_start"], c["line_end"], c["text"]) for c in original
    ] == [
        (1, "Guide / Setup", 3, 4, "Start here.\nKeep going."),
        (2, "Guide / Setup", 6, 6, "Last line."),
    ]
    with TestClient(create_app(test_settings)) as restarted:
        authenticated(restarted, test_settings)
        docs = restarted.get("/documents").json()
        assert [d["filename"] for d in docs] == ["guide.md", "faq.txt"]
        assert restarted.get(route).json() == original
        plain = restarted.get(f"/documents/{docs[1]['id']}/chunks").json()
        assert plain[0]["text"] == "# Plain text"
        assert restarted.get("/documents/999999/chunks").status_code == 404
    assert upload(client, "guide.md", guide + " Changed.").json()["id"] != doc_id


def test_unicode_splits_and_lines(client):
    text = "猫" * 799 + "\n" + "测试😀" * 300
    doc_id = upload(client, "中文.md", text).json()["id"]
    parts = client.get(f"/documents/{doc_id}/chunks").json()
    assert [c["line_start"] for c in parts] == [1, 2, 2]
    assert [c["line_end"] for c in parts] == [1, 2, 2]
    assert all(len(c["text"]) <= 800 for c in parts)
    assert "".join(c["text"] for c in parts) == text.replace("\n", "")


@pytest.mark.parametrize(
    "name,raw,status",
    [
        ("x.pdf", b"hello", 415),
        ("../bad.txt", b"hi", 400),
        ("x.txt", b"\xff", 422),
        ("x.md", b"\x00", 422),
        ("x.md", b"", 422),
        ("x.md", b"# Heading\n  ", 422),
        ("x.txt", b"a" * 1_048_577, 413),
    ],
)
def test_invalid_input(client, name, raw, status):
    assert upload(client, name, raw).status_code == status
    assert client.get("/documents").json() == []


def test_disguised_binary_is_rejected_before_import(client):
    response = upload(client, "guide.txt", b"%PDF-1.5\n%%EOF")
    assert response.status_code == 415
    assert not client.get("/documents").json()
