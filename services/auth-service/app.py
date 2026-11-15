import os
import logging
import json
import requests
import bcrypt
import jwt
from datetime import datetime, timezone, timedelta
from flask import Flask, request as flask_request, jsonify

def create_app():
    app = Flask(__name__)

    service_name = os.environ.get("SERVICE_NAME", "auth-service")
    io_base_url = os.environ.get("IO_BASE_URL", "http://io-service:5000")
    jwt_secret = os.environ.get("JWT_SECRET", "jwt_sportsmate_secret")
    jwt_exp_minutes = int(os.environ.get("JWT_EXP", "60"))
    refresh_secret = os.environ.get("REFRESH_SECRET", jwt_secret + "_refresh")
    refresh_exp_days = int(os.environ.get("REFRESH_EXP", "7"))

    # Configure structured JSON logging
    class JSONFormatter(logging.Formatter):
        def format(self, record):
            log_record = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "service": service_name,
                "message": record.getMessage(),
                "logger": record.name,
            }
            if record.exc_info and record.exc_info[0] is not None:
                log_record["exception"] = self.formatException(record.exc_info)
            return json.dumps(log_record)

    app.json.sort_keys = False
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())
    app.logger.handlers = [handler]
    app.logger.setLevel(logging.INFO)

    def _generate_access_token(user_data):
        payload = {
            "sub": str(user_data["id"]),
            "uid": user_data["id"],
            "username": user_data["username"],
            "email": user_data["email"],
            "iss": "sportsmate-auth",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=jwt_exp_minutes),
        }
        return jwt.encode(payload, jwt_secret, algorithm="HS256")

    def _generate_refresh_token(user_data):
        payload = {
            "sub": str(user_data["id"]),
            "uid": user_data["id"],
            "type": "refresh",
            "iss": "sportsmate-auth",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(days=refresh_exp_days),
        }
        return jwt.encode(payload, refresh_secret, algorithm="HS256")

    @app.route("/auth/register", methods=["POST"])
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
            resp = requests.post(
                f"{io_base_url}/users",
                json={"username": username, "email": email, "pass_hash": pass_hash},
                timeout=10,
            )
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        io_data = resp.json()
        if resp.status_code == 409:
            return jsonify({"success": False, "error": io_data.get("error", "user already exists")}), 409
        if resp.status_code != 201:
            return jsonify({"success": False, "error": io_data.get("error", "failed to create user")}), resp.status_code
        app.logger.info(f"user registered: {username}")
        return jsonify({"success": True, "data": io_data["data"]}), 201

    @app.route("/auth/login", methods=["POST"])
    def login():
        data = flask_request.get_json(silent=True)
        if not data:
            return jsonify({"success": False, "error": "request body must be json"}), 400
        username = data.get("username")
        password = data.get("password")
        if not username or not password:
            return jsonify({"success": False, "error": "username and password are required"}), 400
        try:
            resp = requests.get(f"{io_base_url}/users/by-username/{username}", timeout=10)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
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
        app.logger.info(f"user logged in: {username}")
        return jsonify({"success": True, "data": {"access_token": access_token, "refresh_token": refresh_token, "user": {"id": user_data["id"], "username": user_data["username"], "email": user_data["email"], "avatar_url": user_data.get("avatar_url")}}}), 200

    @app.route("/auth/validate", methods=["POST"])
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
            claims = jwt.decode(token, jwt_secret, algorithms=["HS256"], issuer="sportsmate-auth")
        except jwt.ExpiredSignatureError:
            return jsonify({"success": False, "error": "token expired"}), 401
        except jwt.InvalidTokenError as e:
            return jsonify({"success": False, "error": f"invalid token: {str(e)}"}), 401
        return jsonify({"success": True, "data": claims}), 200

    @app.route("/auth/refresh", methods=["POST"])
    def refresh():
        data = flask_request.get_json(silent=True)
        if not data or not data.get("refresh_token"):
            return jsonify({"success": False, "error": "refresh_token is required"}), 400
        try:
            claims = jwt.decode(data["refresh_token"], refresh_secret, algorithms=["HS256"], issuer="sportsmate-auth")
        except jwt.ExpiredSignatureError:
            return jsonify({"success": False, "error": "refresh token expired"}), 401
        except jwt.InvalidTokenError as e:
            return jsonify({"success": False, "error": f"invalid refresh token: {str(e)}"}), 401
        if claims.get("type") != "refresh":
            return jsonify({"success": False, "error": "not a refresh token"}), 401
        try:
            resp = requests.get(f"{io_base_url}/users/{claims['uid']}", timeout=10)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if resp.status_code != 200:
            return jsonify({"success": False, "error": "user not found"}), 404
        user_data = resp.json()["data"]
        access_token = _generate_access_token(user_data)
        app.logger.info(f"token refreshed for user: {user_data['username']}")
        return jsonify({"success": True, "data": {"access_token": access_token}}), 200

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"success": False, "error": "resource not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return jsonify({"success": False, "error": "method not allowed"}), 405

    @app.errorhandler(500)
    def internal_error(e):
        app.logger.error(f"internal server error: {e}")
        return jsonify({"success": False, "error": "internal server error"}), 500

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=5000)
