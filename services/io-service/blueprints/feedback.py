from flask import Blueprint, request, jsonify
from datetime import datetime, timezone
from database import db, User, Event, EventParticipant, Feedback, TrustScore

feedback_bp = Blueprint("feedback", __name__)


@feedback_bp.route("/feedback", methods=["POST"])
def create_feedback():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "request body must be JSON"}), 400
    required = ["reviewer_id", "reviewee_id", "event_id", "score"]
    missing = [f for f in required if f not in data]
    if missing:
        return jsonify({"success": False, "error": f"missing fields: {', '.join(missing)}"}), 400
    if not isinstance(data["score"], int) or not (1 <= data["score"] <= 5):
        return jsonify({"success": False, "error": "score must be an integer between 1 and 5"}), 400
    if data["reviewer_id"] == data["reviewee_id"]:
        return jsonify({"success": False, "error": "cannot review yourself"}), 400
    if not db.session.get(User, data["reviewer_id"]):
        return jsonify({"success": False, "error": "reviewer user not found"}), 404
    if not db.session.get(User, data["reviewee_id"]):
        return jsonify({"success": False, "error": "reviewee user not found"}), 404
    if not db.session.get(Event, data["event_id"]):
        return jsonify({"success": False, "error": "event not found"}), 404
    reviewer_participated = db.session.get(EventParticipant, (data["event_id"], data["reviewer_id"]))
    reviewee_participated = db.session.get(EventParticipant, (data["event_id"], data["reviewee_id"]))
    if not reviewer_participated or not reviewee_participated:
        return jsonify({"success": False, "error": "both users must have participated in the same event"}), 403
    if reviewer_participated.status != "attended" and reviewer_participated.role != "organizer":
        return jsonify({"success": False, "error": "only participants who attended the event can rate"}), 403
    existing = Feedback.query.filter_by(
        reviewer_id=data["reviewer_id"],
        reviewee_id=data["reviewee_id"],
        event_id=data["event_id"],
    ).first()
    if existing:
        return jsonify({"success": False, "error": "feedback already submitted for this user/event"}), 409
    fb = Feedback(
        reviewer_id=data["reviewer_id"],
        reviewee_id=data["reviewee_id"],
        event_id=data["event_id"],
        score=data["score"],
    )
    db.session.add(fb)
    db.session.commit()
    return jsonify({"success": True, "data": fb.to_dict()}), 201

@feedback_bp.route("/feedback/<int:user_id>", methods=["GET"])
def get_feedback(user_id):
    if not db.session.get(User, user_id):
        return jsonify({"success": False, "error": "user not found"}), 404
    feedbacks = Feedback.query.filter_by(reviewee_id=user_id).all()
    return jsonify({"success": True, "data": [f.to_dict() for f in feedbacks]}), 200

@feedback_bp.route("/feedback/by-reviewer/<int:reviewer_id>", methods=["GET"])
def get_feedback_by_reviewer(reviewer_id):
    if not db.session.get(User, reviewer_id):
        return jsonify({"success": False, "error": "user not found"}), 404
    q = Feedback.query.filter_by(reviewer_id=reviewer_id)
    event_id = request.args.get("event_id", type=int)
    if event_id is not None:
        q = q.filter_by(event_id=event_id)
    return jsonify({"success": True, "data": [f.to_dict() for f in q.all()]}), 200

@feedback_bp.route("/trust-scores/<int:user_id>", methods=["GET"])
def get_trust_score(user_id):
    if not db.session.get(User, user_id):
        return jsonify({"success": False, "error": "user not found"}), 404
    ts = db.session.get(TrustScore, user_id)
    if not ts:
        return jsonify({"success": True, "data": {"user_id": user_id, "score": 5.0, "updated_at": None}}), 200
    return jsonify({"success": True, "data": ts.to_dict()}), 200

@feedback_bp.route("/trust-scores/<int:user_id>", methods=["PUT"])
def update_trust_score(user_id):
    if not db.session.get(User, user_id):
        return jsonify({"success": False, "error": "user not found"}), 404
    data = request.get_json(silent=True)
    if not data or "score" not in data:
        return jsonify({"success": False, "error": "score is required"}), 400
    score = data["score"]
    if not isinstance(score, (int, float)) or score < 0 or score > 5:
        return jsonify({"success": False, "error": "score must be a number between 0 and 5"}), 400
    ts = db.session.get(TrustScore, user_id)
    if ts:
        ts.score = score
        ts.updated_at = datetime.now(timezone.utc)
    else:
        ts = TrustScore(user_id=user_id, score=score)
        db.session.add(ts)
    db.session.commit()
    return jsonify({"success": True, "data": ts.to_dict()}), 200
