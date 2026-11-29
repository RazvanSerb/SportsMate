from datetime import datetime, timezone

from database import Event, User, db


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


def test_list_events_hides_past_events_and_private_code(client, auth_headers):
    with client.application.app_context():
        user = User(username="owner", email="owner@example.com", pass_hash="x")
        db.session.add(user)
        db.session.flush()
        future = Event(
            owner_id=user.id,
            sport="Tennis",
            location="Court",
            start_time=datetime(2099, 1, 1, 10, tzinfo=timezone.utc),
            end_time=datetime(2099, 1, 1, 12, tzinfo=timezone.utc),
            max_players=4,
            visibility="public",
            status="open",
            private_code="secret",
        )
        past = Event(
            owner_id=user.id,
            sport="Tennis",
            location="Court",
            start_time=datetime(2000, 1, 1, 10, tzinfo=timezone.utc),
            end_time=datetime(2000, 1, 1, 12, tzinfo=timezone.utc),
            max_players=4,
            visibility="public",
            status="open",
        )
        db.session.add_all([future, past])
        db.session.commit()
        future_id = future.id

    resp = client.get("/events", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert [e["id"] for e in data] == [future_id]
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
