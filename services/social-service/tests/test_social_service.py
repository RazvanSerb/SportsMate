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
