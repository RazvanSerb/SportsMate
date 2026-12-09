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


def _fake_io(url, timeout=None, **kw):
    if url.endswith("/participants"):
        return _FakeResp(200, {"data": [{"user_id": 7, "status": "confirmed"}]})
    if "/friendships/" in url:
        return _FakeResp(200, {"data": []})
    return _FakeResp(200, {"data": {
        "id": 5, "owner_id": 9, "visibility": "private", "status": "open", "private_code": "123456",
    }})


def test_user_id_header_is_not_authentication(client):
    resp = client.get("/events?mine=true", headers={"X-User-Id": "1"})
    assert resp.status_code == 401


def test_private_event_hidden_from_non_members(client, auth_headers, monkeypatch):
    monkeypatch.setattr(app_module.requests, "get", _fake_io)
    assert client.get("/events/5", headers=auth_headers).status_code == 404


def test_private_event_visible_to_member_without_code(client, make_token, monkeypatch):
    monkeypatch.setattr(app_module.requests, "get", _fake_io)
    resp = client.get("/events/5", headers={"Authorization": f"Bearer {make_token(uid=7)}"})
    assert resp.status_code == 200
    assert "private_code" not in resp.get_json()["data"]


def test_private_event_cannot_be_joined_without_code(client, auth_headers, monkeypatch):
    monkeypatch.setattr(app_module.requests, "get", _fake_io)
    assert client.post("/events/5/join", headers=auth_headers).status_code == 403


def test_events_of_a_non_friend_are_forbidden(client, auth_headers, monkeypatch):
    monkeypatch.setattr(app_module.requests, "get", _fake_io)
    assert client.get("/events?mine=true&user_id=2", headers=auth_headers).status_code == 403


def test_private_event_requires_a_strong_code(client, auth_headers):
    event = {
        "sport": "Tennis", "location": "Court 1", "max_players": 4, "visibility": "private",
        "start_time": "2099-01-01T10:00:00+00:00", "end_time": "2099-01-01T11:00:00+00:00",
    }
    for weak in ("12", "12 34", "../../5"):
        resp = client.post("/events", json={**event, "private_code": weak}, headers=auth_headers)
        assert resp.status_code == 400


def test_code_that_is_not_letters_and_digits_never_reaches_io(client, auth_headers, monkeypatch):
    state = {"calls": 0}

    def fake_get(url, timeout=None, **kw):
        state["calls"] += 1
        return _fake_io(url)

    monkeypatch.setattr(app_module.requests, "get", fake_get)
    resp = client.post("/events/join-private", json={"private_code": "../5"}, headers=auth_headers)
    assert resp.status_code == 403
    assert state["calls"] == 0


def test_wrong_codes_are_throttled_per_user(client, auth_headers, make_token, monkeypatch):
    monkeypatch.setattr(
        app_module.requests, "get",
        lambda url, timeout=None, **kw: _FakeResp(404, {"error": "event not found"}),
    )
    for _ in range(5):
        resp = client.post("/events/join-private", json={"private_code": "AAAAAA"}, headers=auth_headers)
        assert resp.status_code == 403
    resp = client.post("/events/join-private", json={"private_code": "AAAAAA"}, headers=auth_headers)
    assert resp.status_code == 429
    resp = client.post("/events/5/join-private", json={"private_code": "AAAAAA"}, headers=auth_headers)
    assert resp.status_code == 429
    other = {"Authorization": f"Bearer {make_token(uid=2)}"}
    resp = client.post("/events/join-private", json={"private_code": "AAAAAA"}, headers=other)
    assert resp.status_code == 403
