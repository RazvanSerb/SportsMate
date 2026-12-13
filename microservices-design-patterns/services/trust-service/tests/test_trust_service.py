import pytest

import app as app_module


class _FakeResp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.content = b"x"

    def json(self):
        return self._payload


def _participants(payload):
    return _FakeResp(200, {"data": payload})


def test_submit_feedback_requires_auth(client):
    resp = client.post("/trust-scores/feedback", json={
        "reviewee_id": 2, "event_id": 5, "score": 4,
    })
    assert resp.status_code == 401


def test_submit_feedback_validates_payload(client, auth_headers):
    resp = client.post("/trust-scores/feedback", json={"reviewee_id": 2}, headers=auth_headers)
    assert resp.status_code == 400


def test_submit_feedback_score_out_of_range(client, auth_headers):
    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": 5, "score": 9},
        headers=auth_headers,
    )
    assert resp.status_code == 400


def test_blocked_when_attendance_not_marked(client, auth_headers, monkeypatch):
    monkeypatch.setattr(
        app_module.requests, "get",
        lambda url, timeout=None, **kw: _participants([
            {"user_id": 2, "status": "confirmed"},
        ]),
    )
    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": 5, "score": 4},
        headers=auth_headers,
    )
    assert resp.status_code == 409
    assert "attendance" in resp.get_json()["error"].lower()


def test_blocked_when_reviewee_did_not_attend(client, auth_headers, monkeypatch):
    monkeypatch.setattr(
        app_module.requests, "get",
        lambda url, timeout=None, **kw: _participants([
            {"user_id": 2, "status": "no_show"},
            {"user_id": 3, "status": "attended"},
        ]),
    )
    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": 5, "score": 4},
        headers=auth_headers,
    )
    assert resp.status_code == 409
    assert "attended" in resp.get_json()["error"].lower()


def test_allowed_when_reviewee_attended(client, auth_headers, monkeypatch):
    state = {}

    def fake_get(url, timeout=None, **kw):
        if "/participants" in url:
            return _participants([
                {"user_id": 2, "status": "attended"},
                {"user_id": 3, "status": "attended"},
            ])
        return _FakeResp(200, {"data": []})

    def fake_post(url, json=None, timeout=None, **kw):
        if url.endswith("/feedback"):
            state["feedback_payload"] = json
            return _FakeResp(201, {"success": True, "data": {"id": 1, **json}})
        return _FakeResp(200, {"data": {"updated_at": "now"}})

    monkeypatch.setattr(app_module.requests, "get", fake_get)
    monkeypatch.setattr(app_module.requests, "post", fake_post)
    monkeypatch.setattr(app_module.requests, "put", fake_post, raising=False)

    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": 5, "score": 4},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["success"] is True
    assert state["feedback_payload"]["reviewer_id"] == 1
    assert state["feedback_payload"]["score"] == 4


def test_unknown_route_returns_json_404(client):
    resp = client.get("/this-route-does-not-exist")
    assert resp.status_code == 404
    body = resp.get_json()
    assert body == {"success": False, "error": "resource not found"}


def test_method_not_allowed_returns_json_405(client):
    # /trust-scores/feedback is POST-only
    resp = client.get("/trust-scores/feedback")
    assert resp.status_code == 405
    assert resp.get_json()["success"] is False


def test_organizer_can_be_rated_without_an_attendance_mark(client, auth_headers, monkeypatch):
    def fake_get(url, timeout=None, **kw):
        if "/participants" in url:
            return _participants([
                {"user_id": 2, "status": "confirmed", "role": "organizer"},
                {"user_id": 1, "status": "attended", "role": "player"},
            ])
        return _FakeResp(200, {"data": []})

    def fake_write(url, json=None, timeout=None, **kw):
        return _FakeResp(201, {"data": {"id": 1}})

    monkeypatch.setattr(app_module.requests, "get", fake_get)
    monkeypatch.setattr(app_module.requests, "post", fake_write)
    monkeypatch.setattr(app_module.requests, "put", fake_write)
    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": 5, "score": 4},
        headers=auth_headers,
    )
    assert resp.status_code == 201


def test_given_feedback_requires_auth(client):
    assert client.get("/trust-scores/feedback/given").status_code == 401


def test_given_feedback_is_always_the_callers_own(client, auth_headers, monkeypatch):
    state = {}

    def fake_get(url, timeout=None, **kw):
        state["url"] = url
        return _FakeResp(200, {"data": []})

    monkeypatch.setattr(app_module.requests, "get", fake_get)
    resp = client.get("/trust-scores/feedback/given?event_id=5", headers=auth_headers)
    assert resp.status_code == 200
    assert state["url"].endswith("/feedback/by-reviewer/1")


def test_rejected_or_waitlisted_events_do_not_count_as_absences(client, monkeypatch):
    def fake_get(url, timeout=None, **kw):
        if url.endswith("/events"):
            return _FakeResp(200, {"data": [
                {"id": 1, "status": "completed", "membership": "rejected"},
                {"id": 2, "status": "completed", "membership": "pending"},
            ]})
        return _FakeResp(200, {"data": []})

    monkeypatch.setattr(app_module.requests, "get", fake_get)
    monkeypatch.setattr(
        app_module.requests, "put",
        lambda url, json=None, timeout=None, **kw: _FakeResp(200, {"data": {}}),
    )
    resp = client.post("/trust-scores/7/recalculate")
    assert resp.get_json()["data"]["score"] == 5.0


def test_attendance_only_strategy_ignores_feedback(monkeypatch):
    def fake_get(url, timeout=None, **kw):
        if url.endswith("/events"):
            return _FakeResp(200, {"data": [{"id": 1, "status": "completed", "membership": "attended"}]})
        return _FakeResp(200, {"data": [{"score": 1}]})

    monkeypatch.setenv("TRUST_SCORING_STRATEGY", "attendance_only")
    monkeypatch.setattr(app_module.requests, "get", fake_get)
    monkeypatch.setattr(
        app_module.requests, "put",
        lambda url, json=None, timeout=None, **kw: _FakeResp(200, {"data": {}}),
    )
    resp = app_module.create_app().test_client().post("/trust-scores/7/recalculate")
    assert resp.get_json()["data"]["score"] == 5.0


def test_unknown_scoring_strategy_is_rejected(monkeypatch):
    monkeypatch.setenv("TRUST_SCORING_STRATEGY", "nope")
    with pytest.raises(ValueError):
        app_module.create_app()
