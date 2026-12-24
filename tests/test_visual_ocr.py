import pytest

from visual import ocr
from visual.corpus import files
from visual.lab import router
from visual.preview import router as previews


def lines(text="Signal 32 seconds.", confidence=0.96):
    return [
        {"x": 0.02, "y": 0.2, "height": 0.3, "width": 0.5, "text": text, "confidence": confidence}
    ]


def test_low_quality_or_conflicting_digits():
    assert ocr.assess([], []) is None
    assert ocr.assess(lines("    ..... "), []) is None
    assert ocr.assess(lines(confidence=0.31), lines()) is None
    assert ocr.assess(lines(), lines("Signal 37 seconds.")) is None
    assert ocr.assess(lines(), lines()) == ("Signal 32 seconds.", 0.96)


def test_timeout_and_safe_retry(monkeypatch):
    def unavailable(*args, **kwargs):
        raise ocr.subprocess.TimeoutExpired("vision", 3)

    monkeypatch.setattr(ocr.subprocess, "run", unavailable)
    with pytest.raises(TimeoutError):
        ocr.recognize(b"", False)


def test_upload_retries_and_deduplication(client, monkeypatch):
    client.app.include_router(router)
    client.app.include_router(previews)

    def upload():
        return client.post(
            "/visual/import", files={"file": ("guide-a.pdf", files()["guide-a.pdf"])}
        )

    def offline(*args):
        raise TimeoutError

    monkeypatch.setattr(ocr, "recognize", offline)
    assert upload().status_code == 503
    assert client.get("/documents").json() == []
    monkeypatch.setattr(ocr, "recognize", lambda *args: lines())
    doc = upload().raise_for_status().json()
    assert doc == upload().raise_for_status().json()
    root = f"/documents/{doc['id']}"
    chunks = client.get(root + "/chunks").json()
    assert len(chunks) == 6
    assert len(client.get(root + "/versions").json()) == 1
    assert sum(c["page"] == 4 for c in chunks) == 2
    passage = next(c for c in chunks if c["page"] == 1)
    assert passage["section"].startswith("OCR transcription | ")
    link = f"/visual/{doc['id']}/{doc['version_id']}/{passage['id']}"
    assert client.get(link).status_code == 200
    client.delete(root).raise_for_status()
    assert client.get(link).status_code == 410


def test_returned_regions_match_the_immutable_originals():
    import json

    from visual.corpus import manifest
    from visual.protocol import ROOT
    from visual.regions import preview

    pdfs = files()
    report = json.loads((ROOT / "ocr.json").read_text())
    for row in report["rows"]:
        case = manifest()["cases"][row["id"]]
        for c in row["response"]["citations"]:
            _, region = preview(pdfs[c["filename"]], c["page"], c["section"], c["excerpt"])
            assert c["filename"] == case["file"]
            assert region["page"] == case["page"]
            assert region["box"] == pytest.approx(case["box"], abs=0.01)


def test_only_workspace_owner_can_import_or_replace_lab_files(team):
    for member in (team.owner, team.editor, team.viewer):
        member.app.include_router(router)
    originals = files()
    first = {"file": ("leaf-a.pdf", originals["leaf-a.pdf"])}
    second = {"file": ("leaf-b.pdf", originals["leaf-b.pdf"])}
    url = "/visual/import"
    for member in (team.editor, team.viewer):
        assert member.post(url, files=first).status_code == 403
    assert team.owner.get("/documents").json() == []
    doc = team.owner.post(url, files=first).raise_for_status().json()
    for member in (team.editor, team.viewer):
        assert member.post(url, files=first).status_code == 403
        assert member.post(f"{url}?document_id={doc['id']}", files=second).status_code == 403
    assert team.owner.get("/documents").json() == [doc]
    assert team.editor.post("/documents", files=second).status_code == 200


def test_owner_downgrade_during_lab_indexing_keeps_previous_version(team, monkeypatch):
    for member in (team.owner, team.editor):
        member.app.include_router(router)
    first = {"file": ("leaf-a.pdf", files()["leaf-a.pdf"])}
    second = {"file": ("leaf-b.pdf", files()["leaf-b.pdf"])}
    doc = team.owner.post("/visual/import", files=first).raise_for_status().json()
    team.assign(1, "writer", "owner")
    models = team.editor.app.state.models
    embed = models.embed

    def downgrade(texts):
        team.assign(1, "writer", "editor")
        return embed(texts)

    monkeypatch.setattr(models, "embed", downgrade)
    path = f"/visual/import?document_id={doc['id']}"
    assert team.editor.post(path, files=second).status_code == 403
    assert team.owner.get("/documents").json() == [doc]
    updated = team.owner.post(path, files=second).raise_for_status().json()
    assert updated["number"] == 2 and updated["status"] == "indexed"


def test_disposable_lab_cannot_reindex_visual_versions_through_native_retry(team):
    from fastapi.testclient import TestClient

    from scripts.sandbox import authenticated
    from visual.lab import create_lab

    with TestClient(create_lab(team.settings)) as lab:
        lab.app.state.models = team.editor.app.state.models
        authenticated(lab, team.settings, "writer")
        team.owner.app.include_router(router)
        data = {"file": ("leaf-a.pdf", files()["leaf-a.pdf"])}
        doc = team.owner.post("/visual/import", files=data).raise_for_status().json()
        result = lab.post(f"/documents/{doc['id']}/index")
        assert result.status_code == 409
        assert "/visual/import" in result.json()["detail"]
