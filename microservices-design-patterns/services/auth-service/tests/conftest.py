import os
import sys
import pathlib

SERVICE_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

os.environ.setdefault("JWT_SECRET", "test_jwt_secret")
os.environ.setdefault("REFRESH_SECRET", "test_refresh_secret")

import pytest
import app as app_module


class _FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class FakeIO:
    """Minimal in-memory stand-in for io-service used by tests."""

    def __init__(self):
        self.users = {}  # id -> dict
        self._next_id = 1

    def post(self, url, json=None, timeout=None):
        if url.endswith("/users"):
            if any(u["username"] == json["username"] for u in self.users.values()):
                return _FakeResponse(409, {"success": False, "error": "username already exists"})
            uid = self._next_id
            self._next_id += 1
            user = {
                "id": uid,
                "username": json["username"],
                "email": json["email"],
                "pass_hash": json["pass_hash"],
                "avatar_url": None,
            }
            self.users[uid] = user
            public = {k: v for k, v in user.items() if k != "pass_hash"}
            return _FakeResponse(201, {"success": True, "data": public})
        return _FakeResponse(404, {"success": False, "error": "not found"})

    def get(self, url, timeout=None):
        if "/users/by-username/" in url:
            username = url.rsplit("/", 1)[-1]
            for u in self.users.values():
                if u["username"].lower() == username.lower():
                    return _FakeResponse(200, {"success": True, "data": u})
            return _FakeResponse(404, {"success": False, "error": "not found"})
        if "/users/" in url:
            uid = int(url.rsplit("/", 1)[-1])
            if uid in self.users:
                public = {k: v for k, v in self.users[uid].items() if k != "pass_hash"}
                return _FakeResponse(200, {"success": True, "data": public})
            return _FakeResponse(404, {"success": False, "error": "not found"})
        return _FakeResponse(404, {"success": False, "error": "not found"})


@pytest.fixture()
def fake_io(monkeypatch):
    fake = FakeIO()
    monkeypatch.setattr(app_module.requests, "post", fake.post)
    monkeypatch.setattr(app_module.requests, "get", fake.get)
    return fake


@pytest.fixture()
def client(fake_io):
    app = app_module.create_app()
    app.config["TESTING"] = True
    return app.test_client()
