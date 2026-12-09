from datetime import datetime, timezone, timedelta

import jwt
import pytest
import requests

import app as app_module
from states import event_state, participant_state
from join_validators import (
    PrivateEventValidator,
    EventOpenValidator,
    NotOwnerValidator,
    NoOverlapValidator,
    build_join_chain,
)
from circuit_breaker import CircuitBreaker, CircuitBreakerOpenError
from tests.in_memory_repository import InMemoryEventRepository


ORGANIZER = 2
PLAYER = 1


def _event(**overrides):
    event = {
        "id": 7,
        "owner_id": ORGANIZER,
        "sport": "Tennis",
        "location": "Park",
        "status": "open",
        "visibility": "public",
        "private_code": None,
        "max_players": 4,
        "start_time": "2099-01-01T10:00:00",
        "end_time": "2099-01-01T12:00:00",
    }
    event.update(overrides)
    return event


def _headers(uid):
    payload = {
        "uid": uid,
        "iss": "sportsmate-auth",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }
    return {"Authorization": f"Bearer {jwt.encode(payload, 'test_jwt_secret', algorithm='HS256')}"}


class _FakeResp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.content = b"x"

    def json(self):
        return self._payload


@pytest.fixture()
def trust(monkeypatch):
    """Controls the trust-service responses seen by the event service."""
    state = {"down": False, "score": 4.0, "calls": 0}

    def fake_get(url, timeout=None, **kw):
        state["calls"] += 1
        if state["down"]:
            raise requests.ConnectionError("trust-service down")
        return _FakeResp(200, {"data": {"score": state["score"]}})

    def fake_post(url, timeout=None, **kw):
        state["calls"] += 1
        if state["down"]:
            raise requests.ConnectionError("trust-service down")
        return _FakeResp(200, {"data": {}})

    monkeypatch.setattr(app_module.requests, "get", fake_get)
    monkeypatch.setattr(app_module.requests, "post", fake_post)
    return state


def _client(repo):
    a = app_module.create_app(repository=repo)
    a.config["TESTING"] = True
    return a.test_client()


# State


def test_event_state_transitions():
    assert event_state("open").can_transition_to("in_progress")
    assert event_state("open").can_transition_to("completed")
    assert event_state("in_progress").can_transition_to("completed")
    assert not event_state("in_progress").can_transition_to("open")
    assert not event_state("completed").can_transition_to("in_progress")
    assert not event_state("completed").can_transition_to("completed")
    assert not event_state("unknown").can_transition_to("open")


def test_only_open_events_accept_participants():
    assert event_state("open").accepts_participants
    assert not event_state("in_progress").accepts_participants
    assert not event_state("completed").accepts_participants


def test_participant_state_transitions():
    assert participant_state("pending").can_transition_to("confirmed")
    assert participant_state("pending").can_transition_to("rejected")
    assert participant_state("confirmed").can_transition_to("attended")
    assert participant_state("confirmed").can_transition_to("no_show")
    assert participant_state("attended").can_transition_to("no_show")
    assert participant_state("no_show").can_transition_to("attended")
    assert not participant_state("confirmed").can_transition_to("confirmed")
    assert not participant_state("pending").can_transition_to("attended")
    assert not participant_state("rejected").can_transition_to("confirmed")


def test_start_completed_event_is_rejected(trust):
    repo = InMemoryEventRepository(events=[_event(status="completed")])
    resp = _client(repo).post("/events/7/start", headers=_headers(ORGANIZER))
    assert resp.status_code == 409
    assert repo.events[7]["status"] == "completed"


def test_start_then_complete_event(trust):
    repo = InMemoryEventRepository(events=[_event()])
    client = _client(repo)
    assert client.post("/events/7/start", headers=_headers(ORGANIZER)).status_code == 200
    assert repo.events[7]["status"] == "in_progress"
    assert client.post("/events/7/complete", headers=_headers(ORGANIZER)).status_code == 200
    assert repo.events[7]["status"] == "completed"
    assert client.post("/events/7/complete", headers=_headers(ORGANIZER)).status_code == 409


def test_approve_pending_participant(trust):
    repo = InMemoryEventRepository(
        events=[_event()],
        participants=[{"event_id": 7, "user_id": PLAYER, "status": "pending"}],
    )
    resp = _client(repo).post(f"/events/7/approve/{PLAYER}", headers=_headers(ORGANIZER))
    assert resp.status_code == 200
    assert repo.participants[7][PLAYER]["status"] == "confirmed"


def test_reject_confirmed_participant_is_rejected(trust):
    repo = InMemoryEventRepository(
        events=[_event()],
        participants=[{"event_id": 7, "user_id": PLAYER, "status": "confirmed"}],
    )
    resp = _client(repo).post(f"/events/7/reject/{PLAYER}", headers=_headers(ORGANIZER))
    assert resp.status_code == 409
    assert repo.participants[7][PLAYER]["status"] == "confirmed"


def test_attendance_skips_participants_with_invalid_transition(trust):
    repo = InMemoryEventRepository(
        events=[_event()],
        participants=[
            {"event_id": 7, "user_id": PLAYER, "status": "confirmed"},
            {"event_id": 7, "user_id": 3, "status": "pending"},
        ],
    )
    resp = _client(repo).post(
        "/events/7/attendance",
        json={"attendance": {str(PLAYER): True, "3": True}},
        headers=_headers(ORGANIZER),
    )
    assert resp.status_code == 207
    assert repo.participants[7][PLAYER]["status"] == "attended"
    assert repo.participants[7][3]["status"] == "pending"


# Chain of Responsibility


def test_join_chain_stops_at_first_failing_link():
    chain = build_join_chain(
        EventOpenValidator(),
        NotOwnerValidator(),
        NoOverlapValidator(lambda uid, ev: True),
    )
    assert chain.validate(_event(status="completed"), PLAYER) == ("event is not open for joining", 409)
    assert chain.validate(_event(), ORGANIZER) == ("owner cannot join their own event", 409)
    assert chain.validate(_event(), PLAYER) == ("user already has an overlapping event", 409)


def test_join_chain_passes_valid_request():
    chain = build_join_chain(
        EventOpenValidator(),
        NotOwnerValidator(),
        NoOverlapValidator(lambda uid, ev: False),
    )
    assert chain.validate(_event(), PLAYER) is None


def test_private_link_is_checked_first():
    chain = PrivateEventValidator()
    chain.set_next(EventOpenValidator())
    assert chain.validate(_event(status="completed"), PLAYER) == ("event is not private", 400)
    assert chain.validate(_event(visibility="private", status="completed"), PLAYER) == (
        "event is not open for joining", 409,
    )


def test_join_rejects_overlapping_event(trust):
    repo = InMemoryEventRepository(
        events=[_event()],
        user_events={PLAYER: [{
            "id": 99,
            "status": "open",
            "membership": "confirmed",
            "start_time": "2099-01-01T11:00:00",
            "end_time": "2099-01-01T13:00:00",
        }]},
    )
    resp = _client(repo).post("/events/7/join", headers=_headers(PLAYER))
    assert resp.status_code == 409
    assert "overlapping" in resp.get_json()["error"]


def test_private_join_uses_the_same_chain(trust):
    repo = InMemoryEventRepository(events=[_event(visibility="private", private_code="ABC234")])
    client = _client(repo)
    resp = client.post("/events/join-private", json={"private_code": "ABC234"}, headers=_headers(ORGANIZER))
    assert resp.status_code == 409
    assert resp.get_json()["error"] == "owner cannot join their own event"
    resp = client.post("/events/join-private", json={"private_code": "ABC234"}, headers=_headers(PLAYER))
    assert resp.status_code == 200
    assert repo.participants[7][PLAYER]["status"] == "confirmed"


def test_join_private_rejects_public_event(trust):
    repo = InMemoryEventRepository(events=[_event(private_code="ABC234")])
    resp = _client(repo).post(
        "/events/7/join-private", json={"private_code": "ABC234"}, headers=_headers(PLAYER),
    )
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "event is not private"


# Circuit Breaker


def test_circuit_breaker_opens_after_threshold():
    breaker = CircuitBreaker("test", failure_threshold=2, reset_timeout=60)

    def failing():
        raise requests.ConnectionError("down")

    for _ in range(2):
        with pytest.raises(requests.ConnectionError):
            breaker.call(failing)
    assert breaker.state == CircuitBreaker.OPEN
    with pytest.raises(CircuitBreakerOpenError):
        breaker.call(lambda: "not called")


def test_circuit_breaker_half_open_closes_on_success():
    breaker = CircuitBreaker("test", failure_threshold=1, reset_timeout=0)
    with pytest.raises(requests.ConnectionError):
        breaker.call(lambda: (_ for _ in ()).throw(requests.ConnectionError("down")))
    assert breaker.state == CircuitBreaker.OPEN
    assert breaker.call(lambda: "ok") == "ok"
    assert breaker.state == CircuitBreaker.CLOSED


def test_join_with_trust_available_confirms(trust):
    repo = InMemoryEventRepository(events=[_event()])
    resp = _client(repo).post("/events/7/join", headers=_headers(PLAYER))
    assert resp.status_code == 200
    assert resp.get_json()["data"]["status"] == "confirmed"


def test_join_with_low_trust_score_is_pending(trust):
    trust["score"] = 2.0
    repo = InMemoryEventRepository(events=[_event()])
    resp = _client(repo).post("/events/7/join", headers=_headers(PLAYER))
    assert resp.status_code == 202
    assert resp.get_json()["data"]["status"] == "pending"


def test_join_with_trust_down_stays_pending(trust):
    trust["down"] = True
    repo = InMemoryEventRepository(events=[_event()])
    resp = _client(repo).post("/events/7/join", headers=_headers(PLAYER))
    assert resp.status_code == 202
    assert resp.get_json()["data"]["status"] == "pending"
    assert repo.participants[7][PLAYER]["status"] == "pending"


def test_open_circuit_stops_calling_trust(trust):
    trust["down"] = True
    events = [_event(id=i) for i in range(1, 6)]
    client = _client(InMemoryEventRepository(events=events))
    for event_id in range(1, 6):
        resp = client.post(f"/events/{event_id}/join", headers=_headers(PLAYER))
        assert resp.get_json()["data"]["status"] == "pending"
    assert trust["calls"] == 3


# Repository


def test_create_event_through_repository(trust):
    repo = InMemoryEventRepository()
    resp = _client(repo).post(
        "/events",
        json={
            "sport": "Football",
            "location": "Arena",
            "start_time": "2099-02-01T10:00:00",
            "end_time": "2099-02-01T12:00:00",
            "max_players": 10,
        },
        headers=_headers(ORGANIZER),
    )
    assert resp.status_code == 201
    event_id = resp.get_json()["data"]["id"]
    assert repo.events[event_id]["status"] == "open"
    assert repo.participants[event_id][ORGANIZER]["role"] == "organizer"


def test_kick_with_naive_start_time(trust):
    repo = InMemoryEventRepository(
        events=[_event()],
        participants=[{"event_id": 7, "user_id": PLAYER, "status": "confirmed"}],
    )
    resp = _client(repo).delete(f"/events/7/kick/{PLAYER}", headers=_headers(ORGANIZER))
    assert resp.status_code == 200
    assert PLAYER not in repo.participants[7]


def test_create_event_naive_time_against_aware_stored_events(trust):
    repo = InMemoryEventRepository(
        user_events={ORGANIZER: [{
            "id": 99,
            "status": "open",
            "membership": "organizer",
            "start_time": "2099-02-01T11:00:00+00:00",
            "end_time": "2099-02-01T13:00:00+00:00",
        }]},
    )
    client = _client(repo)
    body = {"sport": "Football", "location": "Arena", "max_players": 10}
    resp = client.post(
        "/events",
        json={**body, "start_time": "2099-02-01T10:00:00", "end_time": "2099-02-01T12:00:00"},
        headers=_headers(ORGANIZER),
    )
    assert resp.status_code == 409
    resp = client.post(
        "/events",
        json={**body, "start_time": "2099-02-01T14:00:00", "end_time": "2099-02-01T15:00:00+00:00"},
        headers=_headers(ORGANIZER),
    )
    assert resp.status_code == 201
