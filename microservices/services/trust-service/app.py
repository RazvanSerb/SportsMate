import os
import logging
import json
import requests
import jwt
from datetime import datetime, timezone
from flask import Flask, jsonify, request as flask_request


def create_app():
    app = Flask(__name__)

    service_name = os.environ.get("SERVICE_NAME", "trust-service")
    io_base_url = os.environ.get("IO_BASE_URL", "http://io-service:5000")
    jwt_secret = os.environ["JWT_SECRET"]
    request_timeout = int(os.environ.get("HTTP_TIMEOUT", "10"))
    attendance_weight = float(os.environ.get("TRUST_ATTENDANCE_WEIGHT", "0.4"))
    feedback_weight = float(os.environ.get("TRUST_FEEDBACK_WEIGHT", "0.6"))
    default_score = float(os.environ.get("TRUST_DEFAULT_SCORE", "5.0"))
    low_threshold = float(os.environ.get("TRUST_LOW_THRESHOLD", "3.0"))
    scoring_strategy_name = os.environ.get("TRUST_SCORING_STRATEGY", "weighted")
    if scoring_strategy_name not in ("weighted", "attendance_only"):
        raise ValueError(f"unknown trust score strategy: {scoring_strategy_name}")
    score_min = 1.0
    score_max = 5.0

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

    def _current_user():
        auth_header = flask_request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            try:
                claims = jwt.decode(
                    token,
                    jwt_secret,
                    algorithms=["HS256"],
                    issuer="sportsmate-auth",
                )
                return int(claims["uid"]), None
            except jwt.ExpiredSignatureError:
                return None, ("token expired", 401)
            except jwt.InvalidTokenError as e:
                return None, (f"invalid token: {e}", 401)
        return None, ("authentication required", 401)

    def _io_get(path, **kwargs):
        return requests.get(f"{io_base_url}{path}", timeout=request_timeout, **kwargs)

    def _io_post(path, **kwargs):
        return requests.post(f"{io_base_url}{path}", timeout=request_timeout, **kwargs)

    def _io_put(path, **kwargs):
        return requests.put(f"{io_base_url}{path}", timeout=request_timeout, **kwargs)

    def _attendance_rate(user_id):
        try:
            resp = _io_get(f"/users/{user_id}/events", params={"role": "participant"})
        except requests.RequestException:
            return None
        if resp.status_code != 200:
            return None
        events = resp.json().get("data", [])
        counted_states = {"attended", "confirmed", "no_show"}
        relevant = [e for e in events if e.get("status") == "completed" and e.get("membership") in counted_states]
        if not relevant:
            return None
        present_states = {"attended", "confirmed"}
        attended = sum(1 for e in relevant if e.get("membership") in present_states)
        return attended / len(relevant)

    def _avg_feedback(user_id):
        try:
            resp = _io_get(f"/feedback/{user_id}")
        except requests.RequestException:
            return None
        if resp.status_code != 200:
            return None
        scores = [item["score"] for item in resp.json().get("data", []) if "score" in item]
        if not scores:
            return None
        return sum(scores) / len(scores)

    def _compute_score(user_id):
        attendance = _attendance_rate(user_id)
        feedback = _avg_feedback(user_id)
        if scoring_strategy_name == "attendance_only":
            if attendance is None:
                return default_score
            return max(score_min, min(score_max, round(score_min + (score_max - score_min) * attendance, 2)))
        if attendance is None and feedback is None:
            return default_score
        attendance_component = (
            score_min + (score_max - score_min) * attendance
            if attendance is not None
            else default_score
        )
        feedback_component = feedback if feedback is not None else default_score
        score = attendance_weight * attendance_component + feedback_weight * feedback_component
        return max(score_min, min(score_max, round(score, 2)))

    def _persist_score(user_id, score):
        try:
            resp = _io_put(f"/trust-scores/{user_id}", json={"score": score})
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable while persisting score: {e}")
            return None
        if resp.status_code != 200:
            app.logger.error(f"failed to persist trust score for user {user_id}: {resp.status_code}")
            return None
        return resp.json().get("data")

    def _recalculate_user(user_id):
        score = _compute_score(user_id)
        record = _persist_score(user_id, score)
        app.logger.info(f"trust score recalculated for user {user_id}: {score}")
        return {
            "user_id": user_id,
            "score": score,
            "level": "low" if score < low_threshold else "high",
            "updated_at": (record or {}).get("updated_at"),
        }

    @app.route("/trust-scores/<int:user_id>", methods=["GET"])
    def get_trust_score(user_id):
        try:
            resp = _io_get(f"/trust-scores/{user_id}")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if resp.status_code == 404:
            return jsonify({"success": False, "error": "user not found"}), 404
        if resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load trust score"}), resp.status_code
        data = resp.json().get("data", {})
        score = float(data.get("score", default_score))
        return jsonify({
            "success": True,
            "data": {
                "user_id": user_id,
                "score": score,
                "level": "low" if score < low_threshold else "high",
                "updated_at": data.get("updated_at"),
            },
        }), 200

    @app.route("/trust-scores/feedback", methods=["POST"])
    def submit_feedback():
        reviewer_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        data = flask_request.get_json(silent=True)
        if not data:
            return jsonify({"success": False, "error": "request body must be json"}), 400
        required = ["reviewee_id", "event_id", "score"]
        missing = [f for f in required if f not in data]
        if missing:
            return jsonify({"success": False, "error": f"missing fields: {', '.join(missing)}"}), 400
        if not isinstance(data["score"], int) or not (1 <= data["score"] <= 5):
            return jsonify({"success": False, "error": "score must be an integer between 1 and 5"}), 400
        try:
            parts_resp = _io_get(f"/events/{data['event_id']}/participants")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if parts_resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load participants"}), parts_resp.status_code
        parts = parts_resp.json().get("data", [])
        attendance_marked = any(p.get("status") in ("attended", "no_show") for p in parts)
        if not attendance_marked:
            return jsonify({
                "success": False,
                "error": "attendance has not been marked yet by the organizer",
            }), 409
        reviewee = next((p for p in parts if p.get("user_id") == data["reviewee_id"]), {})
        if reviewee.get("status") != "attended" and reviewee.get("role") != "organizer":
            return jsonify({
                "success": False,
                "error": "can only rate participants who attended the event",
            }), 409
        payload = {
            "reviewer_id": reviewer_id,
            "reviewee_id": data["reviewee_id"],
            "event_id": data["event_id"],
            "score": data["score"],
        }
        try:
            resp = _io_post("/feedback", json=payload)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code != 201:
            return jsonify({"success": False, "error": body.get("error", "failed to submit feedback")}), resp.status_code
        try:
            recalc = _recalculate_user(data["reviewee_id"])
        except requests.RequestException as e:
            app.logger.warning(f"recalculate after feedback failed: {e}")
            recalc = None
        app.logger.info(
            f"feedback submitted by {reviewer_id} for {data['reviewee_id']} on event {data['event_id']} (score={data['score']})"
        )
        return jsonify({"success": True, "data": {"feedback": body["data"], "trust": recalc}}), 201

    @app.route("/trust-scores/feedback/given", methods=["GET"])
    def list_given_feedback():
        reviewer_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        try:
            resp = _io_get(f"/feedback/by-reviewer/{reviewer_id}", params=flask_request.args)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load feedback"}), resp.status_code
        return jsonify({"success": True, "data": resp.json().get("data", [])}), 200

    @app.route("/trust-scores/<int:user_id>/recalculate", methods=["POST"])
    def recalculate_user(user_id):
        try:
            return jsonify({"success": True, "data": _recalculate_user(user_id)}), 200
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503

    @app.route("/trust-scores/recalculate", methods=["POST"])
    def recalculate_event():
        data = flask_request.get_json(silent=True) or {}
        event_id = data.get("event_id")
        if not event_id:
            return jsonify({"success": False, "error": "event_id is required"}), 400
        try:
            resp = _io_get(f"/events/{event_id}/participants")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if resp.status_code == 404:
            return jsonify({"success": False, "error": "event not found"}), 404
        if resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load participants"}), resp.status_code
        participants = resp.json().get("data", [])
        results = []
        for p in participants:
            try:
                results.append(_recalculate_user(p["user_id"]))
            except requests.RequestException as e:
                app.logger.warning(f"recalc failed for user {p['user_id']}: {e}")
        app.logger.info(f"trust scores recalculated for event {event_id}: {len(results)} users")
        return jsonify({"success": True, "data": {"event_id": event_id, "updates": results}}), 200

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
