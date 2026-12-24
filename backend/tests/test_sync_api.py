"""The endpoints the phone calls, and the book API's soft delete, through HTTP."""

import base64
import hashlib

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.sync import session as sync_session

client = TestClient(app)


@pytest.fixture
def token():
    s = sync_session.start(port=8000, serial="TEST", adb="/nonexistent/adb")
    yield s.token
    sync_session._current = None


def headers(token):
    return {"X-Sync-Token": token}


def test_endpoints_need_the_session_token(token):
    body = {"device_id": "p", "books": [], "covers": []}
    assert client.post("/api/sync/exchange", json=body).status_code == 401
    assert client.post("/api/sync/exchange", json=body, headers=headers("wrong")).status_code == 401
    assert client.post("/api/sync/exchange", json=body, headers=headers(token)).status_code == 200


def test_no_session_no_access():
    sync_session._current = None
    r = client.post("/api/sync/exchange", json={"device_id": "p", "books": []}, headers=headers("x"))
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "sync_bad_token"


def test_exchange_merges_and_reports(token):
    created = client.post("/api/books", json={"title": "Mac book", "author": "A"}).json()
    r = client.post(
        "/api/sync/exchange",
        headers=headers(token),
        json={
            "device_id": "phone-1",
            "covers": [],
            "books": [{
                "uid": "phone-uid", "title": "Phone book", "author": "B", "status": "available",
                "created_at": "2026-01-01T00:00:00.000Z", "updated_at": "2026-01-01T00:00:00.000Z",
            }],
        },
    )
    assert r.status_code == 200
    uids = {b["uid"] for b in r.json()["books"]}
    assert {created["uid"], "phone-uid"} <= uids
    assert r.json()["summary"]["here"]["added"] == 1
    assert any(b["title"] == "Phone book" for b in client.get("/api/books").json())


def b64(data: bytes) -> dict:
    return {"data": base64.b64encode(data).decode()}


def test_cover_upload_checks_the_hash_and_download_round_trips(token):
    data = b"\xff\xd8\xff" + b"cover bytes" * 200
    name = hashlib.sha256(data).hexdigest() + ".jpg"
    assert client.put(f"/api/sync/covers/{'0' * 64}.jpg", json=b64(data), headers=headers(token)).status_code == 400
    assert client.put(f"/api/sync/covers/{name}", json={"data": "not base64!"}, headers=headers(token)).status_code == 400
    assert client.put("/api/sync/covers/..%2Fx.jpg", json=b64(data), headers=headers(token)).status_code in (400, 404)
    assert client.put(f"/api/sync/covers/{name}", json=b64(data), headers=headers(token)).status_code == 204
    got = client.get(f"/api/sync/covers/{name}", headers=headers(token))
    assert got.status_code == 200 and base64.b64decode(got.json()["data"]) == data


def test_exchange_asks_for_the_covers_each_side_lacks(token):
    mac_cover = b"\xff\xd8\xff" + b"mac" * 500
    mac_name = hashlib.sha256(mac_cover).hexdigest() + ".jpg"
    phone_name = hashlib.sha256(b"phone" * 500).hexdigest() + ".jpg"
    client.put(f"/api/sync/covers/{mac_name}", json=b64(mac_cover), headers=headers(token))
    book = lambda uid, name: {
        "uid": uid, "title": uid, "author": "x", "status": "available",
        "cover_image_path": f"covers/{name}",
        "created_at": "2026-01-01T00:00:00.000Z", "updated_at": "2026-01-01T00:00:00.000Z",
    }
    r = client.post(
        "/api/sync/exchange",
        headers=headers(token),
        json={"device_id": "p2", "covers": [phone_name], "books": [book("has-phone-cover", phone_name), book("has-mac-cover", mac_name)]},
    ).json()
    assert r["upload_covers"] == [phone_name]  # the phone has it, the Mac does not
    assert r["download_covers"] == [mac_name]  # the Mac has it, the phone does not


def test_finish_records_the_peer_and_closes_the_session(token):
    assert client.post("/api/sync/finish", json={"device_id": "phone-9"}, headers=headers(token)).status_code == 200
    assert client.post("/api/sync/finish", json={"device_id": "phone-9"}, headers=headers(token)).status_code == 401
    status = client.get("/api/sync/phone/status").json()
    assert status["state"] == "done" and status["last_sync_at"]


def test_delete_is_soft_and_hidden_everywhere():
    book = client.post("/api/books", json={"title": "Doomed", "author": "A"}).json()
    assert client.delete(f"/api/books/{book['id']}").status_code == 204
    assert client.get(f"/api/books/{book['id']}").status_code == 404
    assert client.delete(f"/api/books/{book['id']}").status_code == 404
    assert all(b["id"] != book["id"] for b in client.get("/api/books").json())
    assert client.get("/api/books/stats").json()["total"] == len(client.get("/api/books").json())
    assert all(b["id"] != book["id"] for b in client.get("/api/data/export?format=json").json())


def test_cover_upload_is_stored_under_its_hash():
    book = client.post("/api/books", json={"title": "Pic", "author": "A"}).json()
    png = b"\x89PNG\r\n\x1a\n" + b"x" * 1500
    r = client.post(f"/api/books/{book['id']}/cover", files={"file": ("a.png", png, "image/png")})
    assert r.json()["cover_image_path"] == f"covers/{hashlib.sha256(png).hexdigest()}.png"
    assert client.get("/uploads/" + r.json()["cover_image_path"]).content == png


def test_start_without_adb_explains(monkeypatch):
    monkeypatch.setattr("app.sync.adb.find_adb", lambda: None)
    r = client.post("/api/sync/phone/start")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "sync_adb_missing"
