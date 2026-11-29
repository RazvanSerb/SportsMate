from database import Friendship, User, db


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
