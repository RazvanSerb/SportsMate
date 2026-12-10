import jwt
from flask import Blueprint, current_app, jsonify, request as flask_request

trust_bp = Blueprint("trust", __name__)

SCORE_MIN = 1.0
SCORE_MAX = 5.0


def repo():
    return current_app.extensions["trust_repository"]


def jwt_secret():
    return current_app.config["JWT_SECRET"]


def default_score():
    return current_app.config["TRUST_DEFAULT_SCORE"]


def low_threshold():
    return current_app.config["TRUST_LOW_THRESHOLD"]


def scoring_strategy():
    return current_app.extensions["trust_scoring_strategy"]


def current_user():
    auth_header = flask_request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        try:
            claims = jwt.decode(
                token,
                jwt_secret(),
                algorithms=["HS256"],
                issuer="sportsmate-auth",
            )
            return int(claims["uid"]), None
        except jwt.ExpiredSignatureError:
            return None, ("token expired", 401)
        except jwt.InvalidTokenError as e:
            return None, (f"invalid token: {e}", 401)
    return None, ("authentication required", 401)

def attendance_rate(user_id):
    status, body = repo().list_user_events(user_id, "participant")
    if status != 200:
        return None
    events = body.get("data", [])
    counted_states = {"attended", "confirmed", "no_show"}
    relevant = [e for e in events if e.get("status") == "completed" and e.get("membership") in counted_states]
    if not relevant:
        return None
    present_states = {"attended", "confirmed"}
    attended = sum(1 for e in relevant if e.get("membership") in present_states)
    return attended / len(relevant)

def avg_feedback(user_id):
    status, body = repo().list_feedback(user_id)
    if status != 200:
        return None
    scores = [item["score"] for item in body.get("data", []) if "score" in item]
    if not scores:
        return None
    return sum(scores) / len(scores)

def compute_score(user_id):
    attendance = attendance_rate(user_id)
    feedback_avg = avg_feedback(user_id)
    return scoring_strategy().compute(attendance, feedback_avg)

def persist_score(user_id, score):
    status, body = repo().save_trust_score(user_id, score)
    if status != 200:
        current_app.logger.error(f"failed to persist trust score for user {user_id}: {status}")
        return None
    return body.get("data")

def recalculate_user(user_id):
    score = compute_score(user_id)
    record = persist_score(user_id, score)
    current_app.logger.info(f"trust score recalculated for user {user_id}: {score}")
    return {
        "user_id": user_id,
        "score": score,
        "level": "low" if score < low_threshold() else "high",
        "updated_at": (record or {}).get("updated_at"),
    }

@trust_bp.route("/trust-scores/<int:user_id>", methods=["GET"])
def get_trust_score(user_id):
    status, body = repo().get_trust_score(user_id)
    if status == 404:
        return jsonify({"success": False, "error": "user not found"}), 404
    if status != 200:
        return jsonify({"success": False, "error": "failed to load trust score"}), status
    data = body.get("data", {})
    score = float(data.get("score", default_score()))
    return jsonify({
        "success": True,
        "data": {
            "user_id": user_id,
            "score": score,
            "level": "low" if score < low_threshold() else "high",
            "updated_at": data.get("updated_at"),
        },
    }), 200

@trust_bp.route("/trust-scores/feedback", methods=["POST"])
def submit_feedback():
    reviewer_id, err = current_user()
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
    parts_status, parts_body = repo().list_participants(data["event_id"])
    if parts_status != 200:
        return jsonify({"success": False, "error": "failed to load participants"}), parts_status
    parts = parts_body.get("data", [])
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
    status, body = repo().create_feedback({
        "reviewer_id": reviewer_id,
        "reviewee_id": data["reviewee_id"],
        "event_id": data["event_id"],
        "score": data["score"],
    })
    if status != 201:
        return jsonify({"success": False, "error": body.get("error", "failed to submit feedback")}), status
    recalc = recalculate_user(data["reviewee_id"])
    current_app.logger.info(
        f"feedback submitted by {reviewer_id} for {data['reviewee_id']} on event {data['event_id']} (score={data['score']})"
    )
    return jsonify({"success": True, "data": {"feedback": body["data"], "trust": recalc}}), 201

@trust_bp.route("/trust-scores/feedback/given", methods=["GET"])
def list_given_feedback():
    reviewer_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    event_id = flask_request.args.get("event_id", type=int)
    status, body = repo().list_given_feedback(reviewer_id, event_id)
    if status != 200:
        return jsonify({"success": False, "error": "failed to load feedback"}), status
    return jsonify({"success": True, "data": body.get("data", [])}), 200

@trust_bp.route("/trust-scores/<int:user_id>/recalculate", methods=["POST"])
def recalculate_user_route(user_id):
    return jsonify({"success": True, "data": recalculate_user(user_id)}), 200

@trust_bp.route("/trust-scores/recalculate", methods=["POST"])
def recalculate_event(event_id=None):
    if event_id is None:
        data = flask_request.get_json(silent=True) or {}
        event_id = data.get("event_id")
    if not event_id:
        return jsonify({"success": False, "error": "event_id is required"}), 400
    status, body = repo().list_participants(event_id)
    if status == 404:
        return jsonify({"success": False, "error": "event not found"}), 404
    if status != 200:
        return jsonify({"success": False, "error": "failed to load participants"}), status
    results = [recalculate_user(p["user_id"]) for p in body.get("data", [])]
    current_app.logger.info(f"trust scores recalculated for event {event_id}: {len(results)} users")
    return jsonify({"success": True, "data": {"event_id": event_id, "updates": results}}), 200
