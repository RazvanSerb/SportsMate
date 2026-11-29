import jwt
from flask import Blueprint, current_app, jsonify, request as flask_request

from io_service import IoError, io_get as _io_get, io_post as _io_post, io_put as _io_put

trust_bp = Blueprint("trust", __name__)

SCORE_MIN = 1.0
SCORE_MAX = 5.0


def _jwt_secret():
    return current_app.config["JWT_SECRET"]


def _attendance_weight():
    return current_app.config["TRUST_ATTENDANCE_WEIGHT"]


def _feedback_weight():
    return current_app.config["TRUST_FEEDBACK_WEIGHT"]


def _default_score():
    return current_app.config["TRUST_DEFAULT_SCORE"]


def _low_threshold():
    return current_app.config["TRUST_LOW_THRESHOLD"]


def _current_user():
    auth_header = flask_request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        try:
            claims = jwt.decode(
                token,
                _jwt_secret(),
                algorithms=["HS256"],
                issuer="sportsmate-auth",
            )
            return int(claims["uid"]), None
        except jwt.ExpiredSignatureError:
            return None, ("token expired", 401)
        except jwt.InvalidTokenError as e:
            return None, (f"invalid token: {e}", 401)
    header_uid = flask_request.headers.get("X-User-Id")
    if header_uid:
        try:
            return int(header_uid), None
        except ValueError:
            return None, ("invalid X-User-Id header", 400)
    return None, ("authentication required", 401)

def _attendance_rate(user_id):
    try:
        resp = _io_get(f"/users/{user_id}/events", params={"role": "participant"})
    except IoError:
        return None
    if resp.status_code != 200:
        return None
    events = resp.json().get("data", [])
    relevant = [e for e in events if e.get("status") == "completed"]
    if not relevant:
        return None
    present_states = {"attended", "confirmed"}
    attended = sum(1 for e in relevant if e.get("membership") in present_states)
    return attended / len(relevant)

def _avg_feedback(user_id):
    try:
        resp = _io_get(f"/feedback/{user_id}")
    except IoError:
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
    if attendance is None and feedback is None:
        return _default_score()
    attendance_component = (
        SCORE_MIN + (SCORE_MAX - SCORE_MIN) * attendance
        if attendance is not None
        else _default_score()
    )
    feedback_component = feedback if feedback is not None else _default_score()
    score = _attendance_weight() * attendance_component + _feedback_weight() * feedback_component
    return max(SCORE_MIN, min(SCORE_MAX, round(score, 2)))

def _persist_score(user_id, score):
    try:
        resp = _io_put(f"/trust-scores/{user_id}", json={"score": score})
    except IoError as e:
        current_app.logger.error(f"io-service unreachable while persisting score: {e}")
        return None
    if resp.status_code != 200:
        current_app.logger.error(f"failed to persist trust score for user {user_id}: {resp.status_code}")
        return None
    return resp.json().get("data")

def _recalculate_user(user_id):
    score = _compute_score(user_id)
    record = _persist_score(user_id, score)
    current_app.logger.info(f"trust score recalculated for user {user_id}: {score}")
    return {
        "user_id": user_id,
        "score": score,
        "level": "low" if score < _low_threshold() else "high",
        "updated_at": (record or {}).get("updated_at"),
    }

@trust_bp.route("/trust-scores/<int:user_id>", methods=["GET"])
def get_trust_score(user_id):
    try:
        resp = _io_get(f"/trust-scores/{user_id}")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    if resp.status_code == 404:
        return jsonify({"success": False, "error": "user not found"}), 404
    if resp.status_code != 200:
        return jsonify({"success": False, "error": "failed to load trust score"}), resp.status_code
    data = resp.json().get("data", {})
    score = float(data.get("score", _default_score()))
    return jsonify({
        "success": True,
        "data": {
            "user_id": user_id,
            "score": score,
            "level": "low" if score < _low_threshold() else "high",
            "updated_at": data.get("updated_at"),
        },
    }), 200

@trust_bp.route("/trust-scores/feedback", methods=["POST"])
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
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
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
    reviewee_status = next(
        (p.get("status") for p in parts if p.get("user_id") == data["reviewee_id"]),
        None,
    )
    if reviewee_status != "attended":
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
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    body = resp.json() if resp.content else {}
    if resp.status_code != 201:
        return jsonify({"success": False, "error": body.get("error", "failed to submit feedback")}), resp.status_code
    try:
        recalc = _recalculate_user(data["reviewee_id"])
    except IoError as e:
        current_app.logger.warning(f"recalculate after feedback failed: {e}")
        recalc = None
    current_app.logger.info(
        f"feedback submitted by {reviewer_id} for {data['reviewee_id']} on event {data['event_id']} (score={data['score']})"
    )
    return jsonify({"success": True, "data": {"feedback": body["data"], "trust": recalc}}), 201

@trust_bp.route("/trust-scores/<int:user_id>/recalculate", methods=["POST"])
def recalculate_user(user_id):
    try:
        return jsonify({"success": True, "data": _recalculate_user(user_id)}), 200
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503

@trust_bp.route("/trust-scores/recalculate", methods=["POST"])
def recalculate_event():
    data = flask_request.get_json(silent=True) or {}
    event_id = data.get("event_id")
    if not event_id:
        return jsonify({"success": False, "error": "event_id is required"}), 400
    try:
        resp = _io_get(f"/events/{event_id}/participants")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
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
        except IoError as e:
            current_app.logger.warning(f"recalc failed for user {p['user_id']}: {e}")
    current_app.logger.info(f"trust scores recalculated for event {event_id}: {len(results)} users")
    return jsonify({"success": True, "data": {"event_id": event_id, "updates": results}}), 200
