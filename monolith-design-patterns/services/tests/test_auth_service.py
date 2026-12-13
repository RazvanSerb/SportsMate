import jwt

def test_register_creates_user(client):
    resp = client.post("/auth/register", json={
        "username": "alice",
        "email": "alice@example.com",
        "password": "secret123",
    })
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["success"] is True
    assert body["data"]["username"] == "alice"


def test_register_validates_input(client):
    resp = client.post("/auth/register", json={"username": "x"})
    assert resp.status_code == 400


def test_register_rejects_short_password(client):
    resp = client.post("/auth/register", json={
        "username": "a", "email": "a@b.c", "password": "123",
    })
    assert resp.status_code == 400


def test_register_then_login_returns_tokens(client):
    client.post("/auth/register", json={
        "username": "bob", "email": "b@c.d", "password": "secret123",
    })
    resp = client.post("/auth/login", json={
        "username": "bob", "password": "secret123",
    })
    assert resp.status_code == 200
    data = resp.get_json()["data"]
    assert "access_token" in data and "refresh_token" in data
    assert data["user"]["username"] == "bob"


def test_login_wrong_password_returns_401(client):
    client.post("/auth/register", json={
        "username": "carol", "email": "c@d.e", "password": "secret123",
    })
    resp = client.post("/auth/login", json={
        "username": "carol", "password": "wrong",
    })
    assert resp.status_code == 401


def test_login_unknown_user_returns_401(client):
    resp = client.post("/auth/login", json={
        "username": "ghost", "password": "secret123",
    })
    assert resp.status_code == 401


def test_validate_accepts_valid_token(client):
    client.post("/auth/register", json={
        "username": "dan", "email": "d@e.f", "password": "secret123",
    })
    login = client.post("/auth/login", json={
        "username": "dan", "password": "secret123",
    }).get_json()["data"]
    resp = client.post("/auth/validate", json={"token": login["access_token"]})
    assert resp.status_code == 200
    assert resp.get_json()["data"]["username"] == "dan"


def test_validate_rejects_garbage_token(client):
    resp = client.post("/auth/validate", json={"token": "not-a-jwt"})
    assert resp.status_code == 401


def test_refresh_issues_new_access_token(client):
    client.post("/auth/register", json={
        "username": "eve", "email": "e@f.g", "password": "secret123",
    })
    login = client.post("/auth/login", json={
        "username": "eve", "password": "secret123",
    }).get_json()["data"]
    resp = client.post("/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert resp.status_code == 200
    new_access = resp.get_json()["data"]["access_token"]
    claims = jwt.decode(new_access, "test_jwt_secret", algorithms=["HS256"], issuer="sportsmate-auth")
    assert claims["username"] == "eve"


def test_refresh_rejects_access_token_as_refresh(client):
    client.post("/auth/register", json={
        "username": "frank", "email": "f@g.h", "password": "secret123",
    })
    login = client.post("/auth/login", json={
        "username": "frank", "password": "secret123",
    }).get_json()["data"]
    resp = client.post("/auth/refresh", json={"refresh_token": login["access_token"]})
    assert resp.status_code == 401


def test_unknown_route_returns_json_404(client):
    resp = client.get("/this-route-does-not-exist")
    assert resp.status_code == 404
    body = resp.get_json()
    assert body == {"success": False, "error": "resource not found"}


def test_method_not_allowed_returns_json_405(client):
    resp = client.get("/auth/register")
    assert resp.status_code == 405
    assert resp.get_json()["success"] is False
