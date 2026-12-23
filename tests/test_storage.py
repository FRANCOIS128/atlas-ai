"""Store and recover original bytes in the private local MinIO bucket."""

from hashlib import sha256

import httpx2 as http
from sqlalchemy.orm import Session

from atlas.database import DocumentVersion
from atlas.storage import StorageError

NAME = "Shared product guide.md"
FIRST = b"\xef\xbb\xbf# Cedar\r\n\r\nCedar holds 31 clips.\r\n"
SECOND = b"# Cedar\n\nCedar holds 48 clips.\n"


def upload(client, data, route="/documents"):
    response = client.post(route, files={"file": (NAME, data)})
    assert response.status_code == 200, response.text
    return response.json()


def test_private_originals_are_version_specific_and_idempotent(client, engine, test_settings):
    first = upload(client, FIRST)
    assert upload(client, FIRST) == first
    route = f"/documents/{first['id']}/versions"
    second = upload(client, SECOND, route)
    assert upload(client, SECOND, route) == second
    assert client.get(route).json() == [first, second]

    store = client.app.state.storage
    prefix = f"{test_settings.db_name}/{first['id']}/"
    keys = set()
    with Session(engine) as db:
        for info, raw in [(first, FIRST), (second, SECOND)]:
            version = db.get(DocumentVersion, info["version_id"])
            key = store.key(version)
            assert key.startswith(prefix) and NAME not in key
            assert sha256(raw).hexdigest() in key
            assert store.get(version) == raw
            response = client.get(f"{route}/{version.id}/file")
            assert response.status_code == 200 and response.content == raw
            keys.add(key)
    assert len(keys) == 2
    objects = store.client.list_objects(store.bucket, prefix=prefix, recursive=True)
    assert {item.object_name for item in objects} == keys

    endpoint = f"http://127.0.0.1:{test_settings.minio_port}/{store.bucket}"
    with http.Client(trust_env=False, timeout=5) as anonymous:
        assert anonymous.get(endpoint).status_code == 403
        for key in keys:
            assert anonymous.get(f"{endpoint}/{key}").status_code == 403

    other = upload(client, b"# Heron\nHeron holds 25 clips.")
    wrong = f"/documents/{other['id']}/versions/{first['version_id']}/file"
    assert client.get(wrong).status_code == 404


def test_failed_write_preserves_the_previous_version_and_reupload_recovers(client, monkeypatch):
    first = upload(client, FIRST)
    route = f"/documents/{first['id']}/versions"
    original = f"{route}/{first['version_id']}/file"

    def unavailable(version, raw):
        raise StorageError()

    with monkeypatch.context() as patch:
        patch.setattr(client.app.state.storage, "put", unavailable)
        response = client.post(route, files={"file": (NAME, SECOND)})
        assert response.status_code == 503
        assert client.get("/documents").json() == [first]
        assert client.get(original).content == FIRST
        (hit,) = client.post("/search", json={"query": "How many clips?"}).json()
        assert hit["version_id"] == first["version_id"] and hit["text"] == "Cedar holds 31 clips."

    recovered = upload(client, SECOND, route)
    assert recovered["status"] == "indexed"
    assert client.get("/documents").json() == [recovered]
    assert client.get(route).json() == [first, recovered]
    assert client.get(f"{route}/{recovered['version_id']}/file").content == SECOND
    assert client.get(original).content == FIRST
