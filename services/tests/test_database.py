from data import events, feedback, friendships, messages, participants, users


def call(app, fn, *args, **kwargs):
    with app.app_context():
        response, status = fn(*args, **kwargs)
        return status, response.get_json()


def create_user(app, username="alice", email="alice@example.com"):
    return call(app, users.create_user, {
        "username": username,
        "email": email,
        "pass_hash": "hashed",
    })


def create_event(app, owner_id, **overrides):
    payload = {
        "owner_id": owner_id,
        "sport": "tennis",
        "location": "park",
        "start_time": "2026-06-01T10:00:00",
        "end_time": "2026-06-01T12:00:00",
        "max_players": 4,
    }
    payload.update(overrides)
    return call(app, events.create_event, payload)


def test_create_user_returns_201_and_strips_pass_hash(app):
    status, body = create_user(app)
    assert status == 201
    assert body["success"] is True
    assert body["data"]["username"] == "alice"
    assert "pass_hash" not in body["data"]


def test_create_user_rejects_missing_fields(app):
    status, body = call(app, users.create_user, {"username": "x"})
    assert status == 400
    assert body["success"] is False


def test_create_user_rejects_duplicate_username(app):
    create_user(app)
    status, body = create_user(app, email="other@example.com")
    assert status == 409
    assert body["success"] is False


def test_get_user_404_for_missing(app):
    status, body = call(app, users.get_user, 9999)
    assert status == 404
    assert body["success"] is False


def test_get_user_by_username_includes_pass_hash(app):
    create_user(app)
    status, body = call(app, users.get_user_by_username, "alice")
    assert status == 200
    assert body["data"]["pass_hash"] == "hashed"


def test_get_user_by_username_is_case_insensitive(app):
    create_user(app)
    status, body = call(app, users.get_user_by_username, "ALICE")
    assert status == 200
    assert body["data"]["username"] == "alice"


def test_update_user_changes_fields(app):
    status, created = create_user(app)
    assert status == 201
    status, body = call(app, users.update_user, created["data"]["id"], {
        "favourite_sport": "Tennis",
        "avatar_url": "http://x/a.png",
    })
    assert status == 200
    assert body["data"]["favourite_sport"] == "Tennis"
    assert body["data"]["avatar_url"] == "http://x/a.png"


def test_create_event_stores_the_row(app):
    owner_id = create_user(app)[1]["data"]["id"]
    status, body = create_event(app, owner_id, visibility="private", private_code="secret")
    assert status == 201
    event_id = body["data"]["id"]
    status, loaded = call(app, events.get_event, event_id)
    assert status == 200
    assert loaded["data"]["sport"] == "tennis"
    status, by_code = call(app, events.get_event_by_code, "secret")
    assert status == 200
    assert by_code["data"]["id"] == event_id


def test_create_event_rejects_unknown_owner(app):
    status, body = create_event(app, 9999)
    assert status == 404
    assert body["success"] is False


def test_list_events_filters_by_sport(app):
    owner_id = create_user(app)[1]["data"]["id"]
    create_event(app, owner_id, sport="tennis")
    create_event(app, owner_id, sport="football")
    status, body = call(app, events.list_events, sport="tennis")
    assert status == 200
    assert [event["sport"] for event in body["data"]] == ["tennis"]


def test_update_and_delete_event(app):
    owner_id = create_user(app)[1]["data"]["id"]
    event_id = create_event(app, owner_id)[1]["data"]["id"]
    status, body = call(app, events.update_event, event_id, {"status": "in_progress"})
    assert status == 200
    assert body["data"]["status"] == "in_progress"
    status, body = call(app, events.delete_event, event_id)
    assert status == 200
    assert body["data"]["id"] == event_id
    status, missing = call(app, events.get_event, event_id)
    assert status == 404
    assert missing["success"] is False


def test_add_list_and_remove_participant(app):
    owner_id = create_user(app)[1]["data"]["id"]
    player_id = create_user(app, "bob", "bob@example.com")[1]["data"]["id"]
    event_id = create_event(app, owner_id)[1]["data"]["id"]
    status, body = call(app, participants.add_participant, event_id, {
        "user_id": player_id,
        "status": "confirmed",
    })
    assert status == 201
    assert body["data"]["user_id"] == player_id
    status, listed = call(app, participants.list_participants, event_id)
    assert status == 200
    assert [row["user_id"] for row in listed["data"]] == [player_id]
    status, updated = call(app, participants.update_participant, event_id, player_id, {"status": "attended"})
    assert status == 200
    assert updated["data"]["status"] == "attended"
    status, removed = call(app, participants.remove_participant, event_id, player_id)
    assert status == 200
    assert removed["data"] == {"event_id": event_id, "user_id": player_id}


def test_list_user_events_marks_owner_and_participant(app):
    owner_id = create_user(app)[1]["data"]["id"]
    player_id = create_user(app, "bob", "bob@example.com")[1]["data"]["id"]
    owned_id = create_event(app, owner_id)[1]["data"]["id"]
    joined_id = create_event(app, player_id, sport="football")[1]["data"]["id"]
    call(app, participants.add_participant, joined_id, {"user_id": owner_id, "status": "confirmed"})
    status, body = call(app, participants.list_user_events, owner_id)
    assert status == 200
    membership = {row["id"]: row["membership"] for row in body["data"]}
    assert membership[owned_id] == "owner"
    assert membership[joined_id] == "confirmed"


def test_create_and_accept_friendship(app):
    alice_id = create_user(app)[1]["data"]["id"]
    bob_id = create_user(app, "bob", "bob@example.com")[1]["data"]["id"]
    status, body = call(app, friendships.create_friendship, {
        "requester_id": alice_id,
        "addressee_id": bob_id,
    })
    assert status == 201
    friendship_id = body["data"]["id"]
    assert body["data"]["status"] == "pending"
    status, accepted = call(app, friendships.update_friendship, friendship_id, {"status": "accepted"})
    assert status == 200
    assert accepted["data"]["status"] == "accepted"
    status, listed = call(app, friendships.get_friendships, bob_id)
    assert status == 200
    assert [row["id"] for row in listed["data"]] == [friendship_id]
    status, duplicate = call(app, friendships.create_friendship, {
        "requester_id": bob_id,
        "addressee_id": alice_id,
    })
    assert status == 409
    assert duplicate["success"] is False
    status, deleted = call(app, friendships.delete_friendship, friendship_id)
    assert status == 200
    assert deleted["data"]["id"] == friendship_id


def test_create_and_list_messages(app):
    owner_id = create_user(app)[1]["data"]["id"]
    event_id = create_event(app, owner_id)[1]["data"]["id"]
    status, first = call(app, messages.create_message, {
        "event_id": event_id,
        "sender_id": owner_id,
        "body": "hello",
    })
    assert status == 201
    call(app, messages.create_message, {
        "event_id": event_id,
        "sender_id": owner_id,
        "body": "again",
    })
    status, listed = call(app, messages.list_messages, event_id, after=first["data"]["id"])
    assert status == 200
    assert [row["body"] for row in listed["data"]] == ["again"]
    status, missing = call(app, messages.list_messages, None)
    assert status == 400
    assert missing["success"] is False


def test_create_feedback_requires_both_participants(app):
    alice_id = create_user(app)[1]["data"]["id"]
    bob_id = create_user(app, "bob", "bob@example.com")[1]["data"]["id"]
    event_id = create_event(app, alice_id)[1]["data"]["id"]
    status, rejected = call(app, feedback.create_feedback, {
        "reviewer_id": alice_id,
        "reviewee_id": bob_id,
        "event_id": event_id,
        "score": 4,
    })
    assert status == 403
    assert rejected["success"] is False
    call(app, participants.add_participant, event_id, {"user_id": alice_id, "status": "attended"})
    call(app, participants.add_participant, event_id, {"user_id": bob_id, "status": "attended"})
    status, created = call(app, feedback.create_feedback, {
        "reviewer_id": alice_id,
        "reviewee_id": bob_id,
        "event_id": event_id,
        "score": 4,
    })
    assert status == 201
    assert created["data"]["score"] == 4
    status, listed = call(app, feedback.get_feedback, bob_id)
    assert status == 200
    assert [row["score"] for row in listed["data"]] == [4]
    status, by_reviewer = call(app, feedback.get_feedback_by_reviewer, alice_id, event_id=event_id)
    assert status == 200
    assert len(by_reviewer["data"]) == 1


def test_trust_score_defaults_then_updates(app):
    user_id = create_user(app)[1]["data"]["id"]
    status, body = call(app, feedback.get_trust_score, user_id)
    assert status == 200
    assert body["data"]["score"] == 5.0
    status, updated = call(app, feedback.update_trust_score, user_id, {"score": 3.5})
    assert status == 200
    assert updated["data"]["score"] == 3.5
    status, loaded = call(app, feedback.get_trust_score, user_id)
    assert status == 200
    assert loaded["data"]["score"] == 3.5


def test_create_user_rejects_username_differing_only_by_case(app):
    create_user(app)
    status, body = create_user(app, username="Alice", email="other@example.com")
    assert status == 409
    assert body["success"] is False


def test_private_code_must_be_unique(app):
    owner_id = create_user(app)[1]["data"]["id"]
    status, first = create_event(app, owner_id, visibility="private", private_code="KQ7M2X")
    assert status == 201
    status, duplicate = create_event(app, owner_id, visibility="private", private_code="KQ7M2X")
    assert status == 409
    assert duplicate["success"] is False


def test_create_feedback_requires_reviewer_to_have_attended(app):
    alice_id = create_user(app)[1]["data"]["id"]
    bob_id = create_user(app, "bob", "bob@example.com")[1]["data"]["id"]
    event_id = create_event(app, alice_id)[1]["data"]["id"]
    call(app, participants.add_participant, event_id, {"user_id": alice_id, "status": "attended"})
    call(app, participants.add_participant, event_id, {"user_id": bob_id, "status": "rejected"})
    status, rejected = call(app, feedback.create_feedback, {
        "reviewer_id": bob_id,
        "reviewee_id": alice_id,
        "event_id": event_id,
        "score": 1,
    })
    assert status == 403
    assert rejected["success"] is False
