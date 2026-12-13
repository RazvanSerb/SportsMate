from datetime import datetime, timezone

from database import Event, EventParticipant, Friendship, User, db


def test_friendship_request_requires_auth(client):
    resp = client.post("/friendships/request", json={"addressee_id": 2})
    assert resp.status_code == 401


def test_friendships_list_requires_auth(client):
    resp = client.get("/friendships")
    assert resp.status_code == 401


def test_messages_post_requires_auth(client):
    resp = client.post("/messages", json={"event_id": 1, "content": "hi"})
    assert resp.status_code == 401


def test_friendships_list_with_auth(client, auth_headers):
    with client.application.app_context():
        first = User(username="first", email="first@example.com", pass_hash="x")
        second = User(username="second", email="second@example.com", pass_hash="x")
        third = User(username="third", email="third@example.com", pass_hash="x")
        db.session.add_all([first, second, third])
        db.session.flush()
        db.session.add(Friendship(requester_id=first.id, addressee_id=second.id, status="accepted"))
        db.session.add(Friendship(requester_id=third.id, addressee_id=first.id, status="pending"))
        db.session.commit()

    resp = client.get("/friendships", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["success"] is True
    assert len(body["data"]) == 2
    assert {item["perspective"] for item in body["data"]} == {"outgoing", "incoming"}


def test_unknown_route_returns_json_404(client):
    resp = client.get("/this-route-does-not-exist")
    assert resp.status_code == 404
    body = resp.get_json()
    assert body == {"success": False, "error": "resource not found"}


def test_method_not_allowed_returns_json_405(client):
    resp = client.get("/friendships/request")
    assert resp.status_code == 405
    assert resp.get_json()["success"] is False


def seed_users(client, count=4):
    with client.application.app_context():
        for index in range(1, count + 1):
            db.session.add(User(
                username=f"user{index}",
                email=f"user{index}@example.com",
                pass_hash="x",
                favourite_sport="Golf",
            ))
        db.session.commit()


def seed_friendships(client):
    seed_users(client)
    with client.application.app_context():
        db.session.add(Friendship(requester_id=1, addressee_id=2, status="accepted"))
        db.session.add(Friendship(requester_id=3, addressee_id=1, status="pending"))
        db.session.commit()


def seed_event(client, owner_id, member_ids):
    with client.application.app_context():
        event = Event(
            owner_id=owner_id,
            sport="Tennis",
            location="Court",
            start_time=datetime(2099, 1, 1, 10, tzinfo=timezone.utc),
            end_time=datetime(2099, 1, 1, 12, tzinfo=timezone.utc),
            max_players=10,
        )
        db.session.add(event)
        db.session.flush()
        for user_id in member_ids:
            db.session.add(EventParticipant(event_id=event.id, user_id=user_id))
        db.session.commit()
        return event.id


def test_user_id_header_is_not_authentication(client):
    resp = client.get("/friendships", headers={"X-User-Id": "1"})
    assert resp.status_code == 401


def test_raw_user_routes_are_gone(client, auth_headers):
    seed_users(client)
    assert client.get("/users/by-username/user2", headers=auth_headers).status_code == 404
    assert client.delete("/users/2", headers=auth_headers).status_code == 405


def test_friendships_list_ignores_user_id_param(client, auth_headers):
    seed_users(client)
    with client.application.app_context():
        db.session.add(Friendship(requester_id=2, addressee_id=3, status="accepted"))
        db.session.commit()
    resp = client.get("/friendships?user_id=2", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"] == []


def test_friend_request_goes_by_username(client, auth_headers):
    seed_users(client)
    resp = client.post("/friendships/request", json={"addressee_id": 2}, headers=auth_headers)
    assert resp.status_code == 400
    resp = client.post("/friendships/request", json={"username": "USER2"}, headers=auth_headers)
    assert resp.status_code == 201
    assert resp.get_json()["data"]["addressee_id"] == 2
    resp = client.post("/friendships/request", json={"username": "nobody"}, headers=auth_headers)
    assert resp.status_code == 404


def test_profile_visible_to_friend_without_email(client, auth_headers):
    seed_friendships(client)
    resp = client.get("/users/2", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["username"] == "user2"
    assert data["favourite_sport"] == "Golf"
    assert "email" not in data


def test_pending_request_reveals_name_only(client, auth_headers):
    seed_friendships(client)
    resp = client.get("/users/3", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"] == {"id": 3, "username": "user3"}


def test_profile_and_feedback_hidden_from_strangers(client, auth_headers):
    seed_friendships(client)
    assert client.get("/users/4", headers=auth_headers).status_code == 403
    assert client.get("/users/4/feedback", headers=auth_headers).status_code == 403
    assert client.get("/users/3/feedback", headers=auth_headers).status_code == 403
    assert client.get("/users/2/feedback", headers=auth_headers).status_code == 200


def test_profile_can_only_be_edited_by_its_owner(client, auth_headers):
    seed_users(client)
    resp = client.put("/users/2", json={"username": "x"}, headers=auth_headers)
    assert resp.status_code == 403
    resp = client.put(
        "/users/1",
        json={"favourite_sport": "Tennis", "pass_hash": "changed", "email": "evil@example.com"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.get_json()["data"]["favourite_sport"] == "Tennis"
    with client.application.app_context():
        user = db.session.get(User, 1)
        assert user.pass_hash == "x"
        assert user.email == "user1@example.com"


def test_organizer_sees_participant_name_only(client, auth_headers):
    seed_users(client)
    event_id = seed_event(client, owner_id=1, member_ids=[1, 4])
    other_id = seed_event(client, owner_id=2, member_ids=[2, 3])
    resp = client.get(f"/users/4?event_id={event_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"] == {"id": 4, "username": "user4"}
    assert client.get("/users/4", headers=auth_headers).status_code == 403
    assert client.get(f"/users/4?event_id={other_id}", headers=auth_headers).status_code == 403
    assert client.get(f"/users/3?event_id={event_id}", headers=auth_headers).status_code == 403


def test_participant_sees_organizer_but_not_other_participants(client, auth_headers):
    seed_users(client)
    event_id = seed_event(client, owner_id=2, member_ids=[2, 1, 3])
    resp = client.get(f"/users/2?event_id={event_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.get_json()["data"] == {"id": 2, "username": "user2"}
    assert client.get(f"/users/3?event_id={event_id}", headers=auth_headers).status_code == 403


def test_waiting_list_cannot_read_the_chat(client, auth_headers):
    seed_users(client)
    event_id = seed_event(client, owner_id=2, member_ids=[2])
    with client.application.app_context():
        db.session.add(EventParticipant(event_id=event_id, user_id=1, status="pending"))
        db.session.commit()
    resp = client.get(f"/messages?channel={event_id}", headers=auth_headers)
    assert resp.status_code == 403
