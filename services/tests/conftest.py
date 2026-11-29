import os
import sys
import pathlib
from datetime import datetime, timezone, timedelta

SERVICE_ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET", "test_jwt_secret")
os.environ.setdefault("REFRESH_SECRET", "test_refresh_secret")
os.environ.setdefault("SERVICE_NAME", "monolith-test")

import jwt
import pytest
from app import create_app
from database import db


@pytest.fixture()
def app():
    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture(autouse=True)
def _clean_db(app):
    with app.app_context():
        db.drop_all()
        db.create_all()
    yield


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
