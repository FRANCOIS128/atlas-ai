import json

import pymupdf
import pytest

from visual import preview
from visual.corpus import files


def publish(owner, name="leaf-a.pdf", document=None):
    path = "/documents" if document is None else f"/documents/{document}/versions"
    info = owner.post(path, files={"file": (name, files()[name])}).raise_for_status().json()
    root = f"/documents/{info['id']}"
    chunk = owner.get(root + "/chunks").raise_for_status().json()[0]
    return info["id"], info["version_id"], chunk["id"]


def path(doc, version, chunk):
    return f"/visual/{doc}/{version}/{chunk}"


def test_visual_links_pin_a_single_original(team):
    for client in (team.owner, team.viewer, team.editor):
        client.app.include_router(preview.router)
    doc, version, chunk = publish(team.owner)
    url = path(doc, version, chunk)
    first = team.viewer.get(url).raise_for_status()
    assert first.headers["cache-control"] == "no-store"
    assert first.headers["content-type"] == "image/png"
    meta = json.loads(first.headers["x-atlas-region"])
    assert (meta["document_id"], meta["version_id"], meta["chunk_id"]) == (doc, version, chunk)
    assert meta["method"] == "native" and meta["page"] == 1
    image = pymupdf.Pixmap(first.content)
    assert (image.width, image.height) == (meta["width"], meta["height"])
    _, new_version, new_chunk = publish(team.owner, "leaf-b.pdf", doc)
    assert team.viewer.get(url).content == first.content
    assert (
        team.viewer.get(path(doc, new_version, new_chunk)).raise_for_status().content
        != first.content
    )
    assert team.viewer.get(path(doc, new_version, chunk)).status_code == 404
    assert team.viewer.get(path(doc, version, new_chunk)).status_code == 404
    assert team.editor.get(url, headers=team.header).status_code == 404
    team.owner.delete(f"/documents/{doc}").raise_for_status()
    assert team.viewer.get(url).status_code == 410


@pytest.mark.parametrize("event,code", [("restrict", 404), ("logout", 401)])
def test_withhold_after_render(team, monkeypatch, event, code):
    team.viewer.app.include_router(preview.router)
    doc, version, chunk = publish(team.owner)
    render = preview.regions.preview

    def revoke(*args):
        result = render(*args)
        if event == "logout":
            team.viewer.post("/auth/logout").raise_for_status()
        else:
            team.owner.post(
                f"/documents/{doc}/permissions", json={"restricted": True, "grants": []}
            ).raise_for_status()
        return result

    monkeypatch.setattr(preview.regions, "preview", revoke)
    for _ in range(2):
        response = team.viewer.get(path(doc, version, chunk))
        assert response.status_code == code
        assert "x-atlas-region" not in response.headers
        assert response.headers["cache-control"] == "no-store"
        assert not response.content.startswith(b"\x89PNG")
