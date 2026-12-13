import app as app_module


class _FakeResp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.content = b"x"

    def json(self):
        return self._payload


def test_friendship_request_requires_auth(client):
    resp = client.post("/friendships/request", json={"addressee_id": 2})
    assert resp.status_code == 401


def test_friendships_list_requires_auth(client):
    resp = client.get("/friendships")
    assert resp.status_code == 401


def test_messages_post_requires_auth(client):
    resp = client.post("/messages", json={"event_id": 1, "content": "hi"})
    assert resp.status_code == 401


def test_friendships_list_with_auth_proxies_to_io(client, auth_headers, monkeypatch):
    monkeypatch.setattr(
        app_module.requests, "get",
        lambda url, timeout=None, **kw: _FakeResp(200, {"data": [
            {"id": 1, "status": "accepted", "requester_id": 1, "addressee_id": 2},
            {"id": 2, "status": "pending", "requester_id": 3, "addressee_id": 1},
        ]}),
    )
    resp = client.get("/friendships", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True


def test_unknown_route_returns_json_404(client):
    resp = client.get("/this-route-does-not-exist")
    assert resp.status_code == 404
    body = resp.get_json()
    assert body == {"success": False, "error": "resource not found"}


def test_method_not_allowed_returns_json_405(client):
    # /friendships/request is POST-only
    resp = client.get("/friendships/request")
    assert resp.status_code == 405
    assert resp.get_json()["success"] is False


def _fake_io(url, timeout=None, **kw):
    if "/friendships/" in url:
        return _FakeResp(200, {"data": [
            {"id": 1, "status": "accepted", "requester_id": 1, "addressee_id": 2},
            {"id": 2, "status": "pending", "requester_id": 3, "addressee_id": 1},
        ]})
    uid = int(url.rsplit("/", 1)[1])
    return _FakeResp(200, {"data": {"id": uid, "username": f"user{uid}", "email": "x@e.st", "favourite_sport": "Golf"}})


def test_user_id_header_is_not_authentication(client):
    resp = client.get("/friendships", headers={"X-User-Id": "1"})
    assert resp.status_code == 401


def test_friendships_list_ignores_user_id_param(client, auth_headers, monkeypatch):
    state = {}

    def fake_get(url, timeout=None, **kw):
        state["url"] = url
        return _FakeResp(200, {"data": []})

    monkeypatch.setattr(app_module.requests, "get", fake_get)
    resp = client.get("/friendships?user_id=2", headers=auth_headers)
    assert resp.status_code == 200
    assert state["url"].endswith("/friendships/1")


def test_friend_request_requires_username(client, auth_headers):
    resp = client.post("/friendships/request", json={"addressee_id": 2}, headers=auth_headers)
    assert resp.status_code == 400


def test_profile_visible_to_friend_without_email(client, auth_headers, monkeypatch):
    monkeypatch.setattr(app_module.requests, "get", _fake_io)
    resp = client.get("/users/2", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"] == {"id": 2, "username": "user2", "favourite_sport": "Golf"}


def test_pending_request_reveals_name_only(client, auth_headers, monkeypatch):
    monkeypatch.setattr(app_module.requests, "get", _fake_io)
    resp = client.get("/users/3", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"] == {"id": 3, "username": "user3"}


def test_profile_and_feedback_hidden_from_strangers(client, auth_headers, monkeypatch):
    monkeypatch.setattr(app_module.requests, "get", _fake_io)
    assert client.get("/users/4", headers=auth_headers).status_code == 403
    assert client.get("/users/4/feedback", headers=auth_headers).status_code == 403
    assert client.get("/users/3/feedback", headers=auth_headers).status_code == 403


def test_cannot_edit_another_users_profile(client, auth_headers):
    resp = client.put("/users/2", json={"username": "x"}, headers=auth_headers)
    assert resp.status_code == 403


def test_profile_edit_forwards_only_profile_fields(client, auth_headers, monkeypatch):
    state = {}

    def fake_put(url, json=None, timeout=None, **kw):
        state["payload"] = json
        return _FakeResp(200, {"data": {"id": 1}})

    monkeypatch.setattr(app_module.requests, "put", fake_put)
    resp = client.put(
        "/users/1",
        json={"favourite_sport": "Golf", "pass_hash": "x", "email": "evil@e.st"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert state["payload"] == {"favourite_sport": "Golf"}


def _fake_io_with_events(url, timeout=None, **kw):
    # event 5: organized by user 1; event 6: organized by user 8, user 1 takes part
    for event_id, owner_id, members in ((5, 1, [1, 4, 6]), (6, 8, [8, 1, 9])):
        if url.endswith(f"/events/{event_id}/participants"):
            return _FakeResp(200, {"data": [{"user_id": uid} for uid in members]})
        if url.endswith(f"/events/{event_id}"):
            return _FakeResp(200, {"data": {"id": event_id, "owner_id": owner_id}})
    return _fake_io(url)


def test_organizer_sees_participant_name_only(client, auth_headers, monkeypatch):
    monkeypatch.setattr(app_module.requests, "get", _fake_io_with_events)
    resp = client.get("/users/4?event_id=5", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"] == {"id": 4, "username": "user4"}
    assert client.get("/users/4", headers=auth_headers).status_code == 403
    assert client.get("/users/4?event_id=6", headers=auth_headers).status_code == 403
    assert client.get("/users/7?event_id=5", headers=auth_headers).status_code == 403


def test_participant_sees_organizer_but_not_other_participants(client, auth_headers, monkeypatch):
    monkeypatch.setattr(app_module.requests, "get", _fake_io_with_events)
    resp = client.get("/users/8?event_id=6", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"] == {"id": 8, "username": "user8"}
    assert client.get("/users/9?event_id=6", headers=auth_headers).status_code == 403
