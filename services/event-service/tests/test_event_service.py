import app as app_module


class _FakeResp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.content = b"x"

    def json(self):
        return self._payload


def test_create_event_requires_auth(client):
    resp = client.post("/events", json={"name": "x"})
    assert resp.status_code == 401
    body = resp.get_json()
    assert body["success"] is False


def test_create_event_rejects_invalid_token(client):
    resp = client.post(
        "/events",
        json={"name": "x"},
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    assert resp.status_code == 401


def test_list_events_with_valid_jwt(client, auth_headers, monkeypatch):
    sample = {
        "data": [
            {
                "id": 1,
                "name": "Now",
                "sport": "Tennis",
                "start_time": "2099-01-01T10:00:00+00:00",
                "end_time": "2099-01-01T12:00:00+00:00",
                "private_code": "secret",
            },
            {
                "id": 2,
                "name": "Past",
                "sport": "Tennis",
                "start_time": "2000-01-01T10:00:00+00:00",
                "end_time": "2000-01-01T12:00:00+00:00",
            },
        ]
    }
    monkeypatch.setattr(
        app_module.requests, "get",
        lambda url, timeout=None, params=None, **kw: _FakeResp(200, sample),
    )

    resp = client.get("/events", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert [e["id"] for e in data] == [1]
    assert "private_code" not in data[0]


def test_unknown_route_returns_json_404(client):
    resp = client.get("/this-route-does-not-exist")
    assert resp.status_code == 404
    body = resp.get_json()
    assert body == {"success": False, "error": "resource not found"}


def test_method_not_allowed_returns_json_405(client):
    resp = client.delete("/events")
    assert resp.status_code == 405
    assert resp.get_json()["success"] is False
