import os
import sys
import pathlib
from datetime import datetime, timezone, timedelta

SERVICE_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

os.environ.setdefault("JWT_SECRET", "test_jwt_secret")

import jwt
import pytest
import app as app_module


@pytest.fixture()
def app():
    a = app_module.create_app()
    a.config["TESTING"] = True
    return a


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def make_token():
    """Factory that produces a valid access token for a given uid."""
    def _make(uid=1, username="tester", email="t@e.st"):
        payload = {
            "sub": str(uid),
            "uid": uid,
            "username": username,
            "email": email,
            "iss": "sportsmate-auth",
            "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
        }
        return jwt.encode(payload, "test_jwt_secret", algorithm="HS256")
    return _make


@pytest.fixture()
def auth_headers(make_token):
    return {"Authorization": f"Bearer {make_token()}"}
