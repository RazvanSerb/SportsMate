import bcrypt
import jwt
from datetime import datetime, timezone, timedelta
from flask import Blueprint, current_app, jsonify, request as flask_request

from data import users

auth_bp = Blueprint("auth", __name__)


def jwt_secret():
    return current_app.config["JWT_SECRET"]


def jwt_exp_minutes():
    return current_app.config["JWT_EXP_MINUTES"]


def refresh_secret():
    return current_app.config["REFRESH_SECRET"]


def refresh_exp_days():
    return current_app.config["REFRESH_EXP_DAYS"]


def read(result):
    response, status = result
    payload = response.get_json(silent=True)
    return status, payload if payload is not None else {}


def generate_access_token(user_data):
    payload = {
        "sub": str(user_data["id"]),
        "uid": user_data["id"],
        "username": user_data["username"],
        "email": user_data["email"],
        "iss": "sportsmate-auth",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=jwt_exp_minutes()),
    }
    return jwt.encode(payload, jwt_secret(), algorithm="HS256")

def generate_refresh_token(user_data):
    payload = {
        "sub": str(user_data["id"]),
        "uid": user_data["id"],
        "type": "refresh",
        "iss": "sportsmate-auth",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(days=refresh_exp_days()),
    }
    return jwt.encode(payload, refresh_secret(), algorithm="HS256")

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
    status, io_data = read(users.create_user({
        "username": username,
        "email": email,
        "pass_hash": pass_hash,
    }))
    if status == 409:
        return jsonify({"success": False, "error": io_data.get("error", "user already exists")}), 409
    if status != 201:
        return jsonify({"success": False, "error": io_data.get("error", "failed to create user")}), status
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
    status, body = read(users.get_user_by_username(username))
    if status == 404:
        return jsonify({"success": False, "error": "invalid credentials"}), 401
    if status != 200:
        return jsonify({"success": False, "error": "failed to fetch user"}), 500
    user_data = body["data"]
    if not bcrypt.checkpw(password.encode("utf-8"), user_data["pass_hash"].encode("utf-8")):
        return jsonify({"success": False, "error": "invalid credentials"}), 401
    access_token = generate_access_token(user_data)
    refresh_token = generate_refresh_token(user_data)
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
        claims = jwt.decode(token, jwt_secret(), algorithms=["HS256"], issuer="sportsmate-auth")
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
        claims = jwt.decode(data["refresh_token"], refresh_secret(), algorithms=["HS256"], issuer="sportsmate-auth")
    except jwt.ExpiredSignatureError:
        return jsonify({"success": False, "error": "refresh token expired"}), 401
    except jwt.InvalidTokenError as e:
        return jsonify({"success": False, "error": f"invalid refresh token: {str(e)}"}), 401
    if claims.get("type") != "refresh":
        return jsonify({"success": False, "error": "not a refresh token"}), 401
    status, body = read(users.get_user(claims["uid"]))
    if status != 200:
        return jsonify({"success": False, "error": "user not found"}), 404
    user_data = body["data"]
    access_token = generate_access_token(user_data)
    current_app.logger.info(f"token refreshed for user: {user_data['username']}")
    return jsonify({"success": True, "data": {"access_token": access_token}}), 200
