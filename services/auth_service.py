import bcrypt
import jwt
from datetime import datetime, timezone, timedelta
from flask import Blueprint, current_app, jsonify, request as flask_request

from io_service import IoError, io_get as _io_get, io_post as _io_post

auth_bp = Blueprint("auth", __name__)


def _jwt_secret():
    return current_app.config["JWT_SECRET"]


def _jwt_exp_minutes():
    return current_app.config["JWT_EXP_MINUTES"]


def _refresh_secret():
    return current_app.config["REFRESH_SECRET"]


def _refresh_exp_days():
    return current_app.config["REFRESH_EXP_DAYS"]

def _generate_access_token(user_data):
    payload = {
        "sub": str(user_data["id"]),
        "uid": user_data["id"],
        "username": user_data["username"],
        "email": user_data["email"],
        "iss": "sportsmate-auth",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=_jwt_exp_minutes()),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm="HS256")

def _generate_refresh_token(user_data):
    payload = {
        "sub": str(user_data["id"]),
        "uid": user_data["id"],
        "type": "refresh",
        "iss": "sportsmate-auth",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(days=_refresh_exp_days()),
    }
    return jwt.encode(payload, _refresh_secret(), algorithm="HS256")

@auth_bp.route("/auth/register", methods=["POST"])
def register():
    data = flask_request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "request body must be json"}), 400
    username = data.get("username")
    email = data.get("email")
    password = data.get("password")
    if not username or not email or not password:
        return jsonify({"success": False, "error": "username, email and password are required"}), 400
    if len(password) < 6:
        return jsonify({"success": False, "error": "password must be at least 6 characters"}), 400
    pass_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    try:
        resp = _io_post(
            "/users",
            json={"username": username, "email": email, "pass_hash": pass_hash},
        )
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    io_data = resp.json()
    if resp.status_code == 409:
        return jsonify({"success": False, "error": io_data.get("error", "user already exists")}), 409
    if resp.status_code != 201:
        return jsonify({"success": False, "error": io_data.get("error", "failed to create user")}), resp.status_code
    current_app.logger.info(f"user registered: {username}")
    return jsonify({"success": True, "data": io_data["data"]}), 201

@auth_bp.route("/auth/login", methods=["POST"])
def login():
    data = flask_request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "request body must be json"}), 400
    username = data.get("username")
    password = data.get("password")
    if not username or not password:
        return jsonify({"success": False, "error": "username and password are required"}), 400
    try:
        resp = _io_get(f"/users/by-username/{username}")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    if resp.status_code == 404:
        return jsonify({"success": False, "error": "invalid credentials"}), 401
    if resp.status_code != 200:
        return jsonify({"success": False, "error": "failed to fetch user"}), 500
    user_data = resp.json()["data"]
    if not bcrypt.checkpw(password.encode("utf-8"), user_data["pass_hash"].encode("utf-8")):
        return jsonify({"success": False, "error": "invalid credentials"}), 401
    access_token = _generate_access_token(user_data)
    refresh_token = _generate_refresh_token(user_data)
    current_app.logger.info(f"user logged in: {username}")
    return jsonify({"success": True, "data": {"access_token": access_token, "refresh_token": refresh_token, "user": {"id": user_data["id"], "username": user_data["username"], "email": user_data["email"], "avatar_url": user_data.get("avatar_url")}}}), 200

@auth_bp.route("/auth/validate", methods=["POST"])
def validate():
    data = flask_request.get_json(silent=True)
    token = None
    if data and data.get("token"):
        token = data["token"]
    else:
        auth_header = flask_request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
    if not token:
        return jsonify({"success": False, "error": "token is required"}), 400
    try:
        claims = jwt.decode(token, _jwt_secret(), algorithms=["HS256"], issuer="sportsmate-auth")
    except jwt.ExpiredSignatureError:
        return jsonify({"success": False, "error": "token expired"}), 401
    except jwt.InvalidTokenError as e:
        return jsonify({"success": False, "error": f"invalid token: {str(e)}"}), 401
    return jsonify({"success": True, "data": claims}), 200

@auth_bp.route("/auth/refresh", methods=["POST"])
def refresh():
    data = flask_request.get_json(silent=True)
    if not data or not data.get("refresh_token"):
        return jsonify({"success": False, "error": "refresh_token is required"}), 400
    try:
        claims = jwt.decode(data["refresh_token"], _refresh_secret(), algorithms=["HS256"], issuer="sportsmate-auth")
    except jwt.ExpiredSignatureError:
        return jsonify({"success": False, "error": "refresh token expired"}), 401
    except jwt.InvalidTokenError as e:
        return jsonify({"success": False, "error": f"invalid refresh token: {str(e)}"}), 401
    if claims.get("type") != "refresh":
        return jsonify({"success": False, "error": "not a refresh token"}), 401
    try:
        resp = _io_get(f"/users/{claims['uid']}")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    if resp.status_code != 200:
        return jsonify({"success": False, "error": "user not found"}), 404
    user_data = resp.json()["data"]
    access_token = _generate_access_token(user_data)
    current_app.logger.info(f"token refreshed for user: {user_data['username']}")
    return jsonify({"success": True, "data": {"access_token": access_token}}), 200
