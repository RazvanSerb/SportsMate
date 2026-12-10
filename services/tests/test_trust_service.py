from datetime import datetime, timezone

import pytest

from app import create_app
from database import Event, EventParticipant, User, db


def seed_event(client, statuses):
    with client.application.app_context():
        created = {}
        for index in range(1, max(statuses) + 1):
            user = User(username=f"user{index}", email=f"user{index}@example.com", pass_hash="x")
            db.session.add(user)
            db.session.flush()
            created[index] = user.id
        event = Event(
            owner_id=created[1],
            sport="Tennis",
            location="Court",
            start_time=datetime(2099, 1, 1, tzinfo=timezone.utc),
            end_time=datetime(2099, 1, 1, 2, tzinfo=timezone.utc),
            max_players=10,
            status="completed",
        )
        db.session.add(event)
        db.session.flush()
        for user_id, status in statuses.items():
            db.session.add(EventParticipant(
                event_id=event.id,
                user_id=created[user_id],
                status=status,
            ))
        db.session.commit()
        return event.id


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


def test_blocked_when_attendance_not_marked(client, auth_headers):
    event_id = seed_event(client, {2: "confirmed"})
    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": event_id, "score": 4},
        headers=auth_headers,
    )
    assert resp.status_code == 409
    assert "attendance" in resp.get_json()["error"].lower()


def test_blocked_when_reviewee_did_not_attend(client, auth_headers):
    event_id = seed_event(client, {2: "no_show", 3: "attended"})
    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": event_id, "score": 4},
        headers=auth_headers,
    )
    assert resp.status_code == 409
    assert "attended" in resp.get_json()["error"].lower()


def test_allowed_when_reviewee_attended(client, auth_headers):
    event_id = seed_event(client, {1: "attended", 2: "attended"})
    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": event_id, "score": 4},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["success"] is True
    assert body["data"]["feedback"]["reviewer_id"] == 1
    assert body["data"]["feedback"]["score"] == 4
    assert body["data"]["trust"]["user_id"] == 2


def test_unknown_route_returns_json_404(client):
    resp = client.get("/this-route-does-not-exist")
    assert resp.status_code == 404
    body = resp.get_json()
    assert body == {"success": False, "error": "resource not found"}


def test_method_not_allowed_returns_json_405(client):
    resp = client.get("/trust-scores/feedback")
    assert resp.status_code == 405
    assert resp.get_json()["success"] is False


def test_blocked_when_reviewer_did_not_attend(client, auth_headers):
    event_id = seed_event(client, {1: "rejected", 2: "attended"})
    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": event_id, "score": 1},
        headers=auth_headers,
    )
    assert resp.status_code == 403


def test_organizer_can_be_rated_without_an_attendance_mark(client, auth_headers):
    event_id = seed_event(client, {1: "attended", 2: "confirmed"})
    with client.application.app_context():
        db.session.get(EventParticipant, (event_id, 2)).role = "organizer"
        db.session.commit()
    resp = client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": event_id, "score": 4},
        headers=auth_headers,
    )
    assert resp.status_code == 201


def test_given_feedback_requires_auth(client):
    assert client.get("/trust-scores/feedback/given").status_code == 401


def test_given_feedback_is_always_the_callers_own(client, auth_headers, make_token):
    event_id = seed_event(client, {1: "attended", 2: "attended"})
    client.post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": event_id, "score": 4},
        headers=auth_headers,
    )
    resp = client.get(f"/trust-scores/feedback/given?event_id={event_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert [row["reviewee_id"] for row in resp.get_json()["data"]] == [2]
    other = {"Authorization": f"Bearer {make_token(uid=2)}"}
    resp = client.get("/trust-scores/feedback/given", headers=other)
    assert resp.get_json()["data"] == []


def test_rejected_or_waitlisted_events_do_not_count_as_absences(client):
    seed_event(client, {2: "rejected", 3: "no_show"})
    resp = client.post("/trust-scores/2/recalculate")
    assert resp.get_json()["data"]["score"] == 5.0
    resp = client.post("/trust-scores/3/recalculate")
    assert resp.get_json()["data"]["score"] == 3.4


def test_attendance_only_strategy_ignores_feedback(client, auth_headers, monkeypatch):
    monkeypatch.setenv("TRUST_SCORING_STRATEGY", "attendance_only")
    attendance_only = create_app().test_client()
    for app_client in (client, attendance_only):
        event_id = seed_event(app_client, {1: "attended", 2: "attended"})
        app_client.post(
            "/trust-scores/feedback",
            json={"reviewee_id": 2, "event_id": event_id, "score": 1},
            headers=auth_headers,
        )
    resp = client.post("/trust-scores/2/recalculate")
    assert resp.get_json()["data"]["score"] == 2.6
    resp = attendance_only.post("/trust-scores/2/recalculate")
    assert resp.get_json()["data"]["score"] == 5.0


def test_unknown_scoring_strategy_is_rejected(monkeypatch):
    monkeypatch.setenv("TRUST_SCORING_STRATEGY", "nope")
    with pytest.raises(ValueError):
        create_app()
