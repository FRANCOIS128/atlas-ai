from atlas import jobs

GUIDE = {"file": ("guide.txt", b"Maple stores 81 clips.")}
VERSION = {"file": ("guide.txt", b"Maple stores 91 clips.")}


def test_scope_and_document_caps(team, monkeypatch):
    owner, editor, viewer = team.owner, team.editor, team.viewer
    second = f"?collection_id={team.other_collection}"
    assert editor.post("/documents" + second, headers=team.header, files=GUIDE).status_code == 403
    other = (
        owner.post("/documents" + second, headers=team.header, files=VERSION)
        .raise_for_status()
        .json()
    )
    assert editor.get("/documents" + second, headers=team.header).json() == [other]
    assert viewer.get("/collections", headers=team.header).status_code == 403
    assert editor.get("/documents" + second).status_code == 404
    assert viewer.post("/collections", json={"name": "Denied"}).status_code == 403
    assert editor.post("/collections", json={"name": "Allowed"}).status_code == 201
    first = editor.post("/documents", files=GUIDE).raise_for_status().json()
    assert viewer.get("/documents").json() == [first]
    doc = first["id"]
    path = f"/documents/{doc}"
    acl = path + "/permissions"
    for client in (editor, viewer):
        assert client.post(acl, json={"restricted": True, "grants": []}).status_code == 403
    limited = {"restricted": True, "grants": [{"user_id": team.writer_id, "access": "read"}]}
    owner.post(acl, json=limited).raise_for_status()
    assert owner.get(acl).json() == limited
    assert editor.get("/documents").json() == [first]
    assert viewer.get("/documents").json() == []
    assert viewer.get(path + "/chunks").status_code == 404
    for client in (editor, viewer):
        for route, files in [
            (path + "/versions", VERSION),
            (path + "/index", None),
            (f"/imports?document_id={doc}", VERSION),
        ]:
            assert client.post(route, files=files).status_code in (403, 404)
        assert client.delete(path).status_code in (403, 404)
    assert editor.post("/documents", files=GUIDE).status_code in (403, 404)
    grants = [
        {"user_id": team.writer_id, "access": "write"},
        {"user_id": team.reader_id, "access": "read"},
    ]
    owner.post(acl, json={"restricted": True, "grants": grants}).raise_for_status()
    assert viewer.get(path + "/chunks").status_code == 200
    assert viewer.delete(path).status_code == 403
    assert viewer.post("/documents", files=GUIDE).status_code == 403
    monkeypatch.setattr(jobs, "publish", lambda *a: None)
    job = editor.post(f"/imports?document_id={doc}", files=VERSION).raise_for_status().json()
    assert viewer.post(f"/imports/{job['id']}/retry").status_code == 403
    assert editor.delete(path).status_code == 200


def test_private_threads_and_removal(team):
    path = "/collections/1/conversations"
    thread = team.viewer.post(path, json={"title": "Personal"}).raise_for_status().json()
    assert team.owner.get(path).json() == []
    assert team.editor.get(path + f"/{thread['id']}/messages").status_code == 404
    team.owner.delete(f"/workspaces/1/members/{team.reader_id}").raise_for_status()
    assert team.viewer.get(path).status_code == 403


def test_grant_never_promotes_or_survives_membership_removal(team):
    doc = team.owner.post("/documents", files=GUIDE).raise_for_status().json()["id"]
    path = f"/documents/{doc}"
    policy = path + "/permissions"
    for user_id in (999, team.reader_id):
        grant = {"user_id": user_id, "access": "write"}
        r = team.owner.post(policy, json={"restricted": True, "grants": [grant]})
        assert r.status_code == (422 if user_id == 999 else 200)
    assert team.viewer.get(path + "/chunks").status_code == 200
    assert team.viewer.post(path + "/versions", files=VERSION).status_code == 403
    team.owner.delete(f"/workspaces/1/members/{team.reader_id}").raise_for_status()
    team.assign(1, "reader", "viewer")
    assert team.owner.get(policy).json()["grants"] == []
    assert team.viewer.get(path + "/chunks").status_code == 404
    assert team.owner.post(policy, json={"restricted": False, "grants": []}).status_code == 200
    assert team.viewer.get(path + "/chunks").status_code == 200
