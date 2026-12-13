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
def auth_headers():
    payload = {
        "sub": "1", "uid": 1, "username": "tester", "email": "t@e.st",
        "iss": "sportsmate-auth",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=10),
    }
    token = jwt.encode(payload, "test_jwt_secret", algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}
