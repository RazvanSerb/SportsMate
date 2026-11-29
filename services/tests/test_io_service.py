def _create(client, **overrides):
    payload = {
        "username": "alice",
        "email": "alice@example.com",
        "pass_hash": "hashed",
    }
    payload.update(overrides)
    return client.post("/users", json=payload)


def test_create_user_returns_201_and_strips_pass_hash(client):
    resp = _create(client)
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["success"] is True
    assert body["data"]["username"] == "alice"
    assert "pass_hash" not in body["data"]


def test_create_user_rejects_missing_fields(client):
    resp = client.post("/users", json={"username": "x"})
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


def test_create_user_rejects_duplicate_username(client):
    _create(client)
    resp = _create(client, email="other@example.com")
    assert resp.status_code == 409


def test_get_user_404_for_missing(client):
    resp = client.get("/users/9999")
    assert resp.status_code == 404


def test_get_user_by_username_includes_pass_hash(client):
    _create(client)
    resp = client.get("/users/by-username/alice")
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["pass_hash"] == "hashed"


def test_get_user_by_username_is_case_insensitive(client):
    _create(client)
    resp = client.get("/users/by-username/ALICE")
    assert resp.status_code == 200


def test_update_user_changes_fields(client):
    created = _create(client).get_json()["data"]
    resp = client.put(
        f"/users/{created['id']}",
        json={"favourite_sport": "Tennis", "avatar_url": "http://x/a.png"},
    )
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert data["favourite_sport"] == "Tennis"
    assert data["avatar_url"] == "http://x/a.png"


def test_unknown_route_returns_json_404(client):
    resp = client.get("/this-route-does-not-exist")
    assert resp.status_code == 404
    body = resp.get_json()
    assert body == {"success": False, "error": "resource not found"}


def test_method_not_allowed_returns_json_405(client):
    resp = client.get("/users")
    assert resp.status_code == 405
    assert resp.get_json()["success"] is False
