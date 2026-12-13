from datetime import datetime, timezone

import event_repository
from database import Event, EventParticipant, User, db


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


def seed_private_event(client, status="open"):
    with client.application.app_context():
        for index in range(1, 4):
            db.session.add(User(username=f"user{index}", email=f"user{index}@example.com", pass_hash="x"))
        db.session.flush()
        event = Event(
            owner_id=3,
            sport="Tennis",
            location="Court",
            start_time=datetime(2099, 1, 1, 10, tzinfo=timezone.utc),
            end_time=datetime(2099, 1, 1, 12, tzinfo=timezone.utc),
            max_players=4,
            visibility="private",
            status=status,
            private_code="KQ7M2X",
        )
        db.session.add(event)
        db.session.flush()
        db.session.add(EventParticipant(event_id=event.id, user_id=2, status="confirmed"))
        db.session.commit()
        return event.id


def test_user_id_header_is_not_authentication(client):
    resp = client.get("/events?mine=true", headers={"X-User-Id": "1"})
    assert resp.status_code == 401


def test_private_event_hidden_from_non_members(client, auth_headers):
    event_id = seed_private_event(client)
    assert client.get(f"/events/{event_id}", headers=auth_headers).status_code == 404


def test_private_event_visible_to_member_without_code(client, make_token):
    event_id = seed_private_event(client)
    resp = client.get(f"/events/{event_id}", headers={"Authorization": f"Bearer {make_token(uid=2)}"})
    assert resp.status_code == 200
    assert "private_code" not in resp.get_json()["data"]


def test_private_event_needs_its_code_to_join(client, auth_headers):
    event_id = seed_private_event(client)
    assert client.post(f"/events/{event_id}/join", headers=auth_headers).status_code == 403
    resp = client.post("/events/join-private", json={"private_code": " kq7m2x"}, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"]["event_id"] == event_id


def test_events_of_a_non_friend_are_forbidden(client, auth_headers):
    seed_private_event(client)
    assert client.get("/events?mine=true&user_id=2", headers=auth_headers).status_code == 403


def test_private_event_requires_a_strong_code(client, auth_headers):
    seed_private_event(client)
    event = {
        "sport": "Tennis", "location": "Court 1", "max_players": 4, "visibility": "private",
        "start_time": "2099-02-01T10:00:00+00:00", "end_time": "2099-02-01T11:00:00+00:00",
    }
    for weak in ("12", "12 34", "../../5"):
        resp = client.post("/events", json={**event, "private_code": weak}, headers=auth_headers)
        assert resp.status_code == 400
    resp = client.post("/events", json={**event, "private_code": "kq7m2x"}, headers=auth_headers)
    assert resp.status_code == 409
    resp = client.post("/events", json={**event, "private_code": "ab12cd"}, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.get_json()["data"]["private_code"] == "AB12CD"


def test_wrong_codes_are_throttled_per_user(client, auth_headers, make_token):
    event_id = seed_private_event(client)
    for _ in range(5):
        resp = client.post("/events/join-private", json={"private_code": "AAAAAA"}, headers=auth_headers)
        assert resp.status_code == 403
    resp = client.post("/events/join-private", json={"private_code": "KQ7M2X"}, headers=auth_headers)
    assert resp.status_code == 429
    resp = client.post(f"/events/{event_id}/join-private", json={"private_code": "KQ7M2X"}, headers=auth_headers)
    assert resp.status_code == 429
    other = {"Authorization": f"Bearer {make_token(uid=2)}"}
    resp = client.post("/events/join-private", json={"private_code": "AAAAAA"}, headers=other)
    assert resp.status_code == 403


def test_cannot_leave_a_completed_event(client, make_token):
    event_id = seed_private_event(client, status="completed")
    resp = client.delete(f"/events/{event_id}/leave", headers={"Authorization": f"Bearer {make_token(uid=2)}"})
    assert resp.status_code == 409


def seed_public_event(client, statuses, status="open"):
    with client.application.app_context():
        for index in range(1, 5):
            db.session.add(User(username=f"user{index}", email=f"user{index}@example.com", pass_hash="x"))
        db.session.flush()
        event = Event(
            owner_id=1,
            sport="Tennis",
            location="Court",
            start_time=datetime(2099, 1, 1, 10, tzinfo=timezone.utc),
            end_time=datetime(2099, 1, 1, 12, tzinfo=timezone.utc),
            max_players=4,
            status=status,
        )
        db.session.add(event)
        db.session.flush()
        for user_id, participant_status in statuses.items():
            db.session.add(EventParticipant(event_id=event.id, user_id=user_id, status=participant_status))
        db.session.commit()
        return event.id


def participant_status(client, event_id, user_id):
    with client.application.app_context():
        return db.session.get(EventParticipant, (event_id, user_id)).status


def test_only_pending_participants_can_be_approved_or_rejected(client, auth_headers):
    event_id = seed_public_event(client, {2: "confirmed", 3: "pending"})
    resp = client.post(f"/events/{event_id}/reject/2", headers=auth_headers)
    assert resp.status_code == 409
    assert resp.get_json()["error"] == "cannot change participant status from 'confirmed' to 'rejected'"
    assert client.post(f"/events/{event_id}/approve/2", headers=auth_headers).status_code == 409
    assert client.post(f"/events/{event_id}/approve/4", headers=auth_headers).status_code == 404
    assert client.post(f"/events/{event_id}/reject/3", headers=auth_headers).status_code == 200
    assert participant_status(client, event_id, 2) == "confirmed"
    assert participant_status(client, event_id, 3) == "rejected"


def test_attendance_skips_participants_with_invalid_transition(client, auth_headers):
    event_id = seed_public_event(client, {2: "confirmed", 3: "pending"})
    resp = client.post(
        f"/events/{event_id}/attendance",
        json={"attendance": {"2": True, "3": True}},
        headers=auth_headers,
    )
    assert resp.status_code == 207
    assert participant_status(client, event_id, 2) == "attended"
    assert participant_status(client, event_id, 3) == "pending"


def test_event_with_unknown_status_cannot_be_completed(client, auth_headers):
    event_id = seed_public_event(client, {}, status="cancelled")
    assert client.post(f"/events/{event_id}/complete", headers=auth_headers).status_code == 409


def test_join_stays_pending_when_trust_score_is_unavailable(client, make_token, monkeypatch):
    def broken(user_id):
        raise ValueError("bad score")

    event_id = seed_public_event(client, {})
    monkeypatch.setattr(event_repository.feedback, "get_trust_score", broken)
    resp = client.post(f"/events/{event_id}/join", headers={"Authorization": f"Bearer {make_token(uid=2)}"})
    assert resp.status_code == 202
    assert resp.get_json()["data"]["trust_score"] is None
    assert participant_status(client, event_id, 2) == "pending"


def test_naive_event_times_are_treated_as_utc(client, auth_headers):
    seed_public_event(client, {})
    event = {"sport": "Tennis", "location": "Court", "max_players": 4}
    resp = client.post(
        "/events",
        json={**event, "start_time": "2099-02-01T10:00:00", "end_time": "2099-02-01T12:00:00"},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    resp = client.post(
        "/events",
        json={**event, "start_time": "2099-02-01T11:00:00+00:00", "end_time": "2099-02-01T13:00:00+00:00"},
        headers=auth_headers,
    )
    assert resp.status_code == 409


def test_list_events_reports_invalid_filters(client, auth_headers):
    resp = client.get("/events?from=yesterday", headers=auth_headers)
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "invalid 'from' datetime"
