from flask import Blueprint, request, jsonify
from datetime import datetime
from sqlalchemy import func
from database import db, Event, User, EventParticipant

events_bp = Blueprint("events", __name__)


@events_bp.route("/events", methods=["POST"])
def create_event():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "request body must be JSON"}), 400
    required = ["owner_id", "sport", "location", "start_time", "end_time", "max_players"]
    missing = [f for f in required if f not in data]
    if missing:
        return jsonify({"success": False, "error": f"missing fields: {', '.join(missing)}"}), 400
    if not db.session.get(User, data["owner_id"]):
        return jsonify({"success": False, "error": "owner user not found"}), 404
    try:
        start_time = datetime.fromisoformat(data["start_time"])
        end_time = datetime.fromisoformat(data["end_time"])
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "invalid datetime format (use iso 8601)"}), 400
    if end_time <= start_time:
        return jsonify({"success": False, "error": "end_time must be after start_time"}), 400
    if not isinstance(data["max_players"], int) or data["max_players"] < 2:
        return jsonify({"success": False, "error": "max_players must be an integer >= 2"}), 400
    if data.get("private_code") and Event.query.filter_by(private_code=data["private_code"]).first():
        return jsonify({"success": False, "error": "private code already in use, generate another one"}), 409
    event = Event(
        owner_id=data["owner_id"],
        sport=data["sport"],
        location=data["location"],
        start_time=start_time,
        end_time=end_time,
        max_players=data["max_players"],
        visibility=data.get("visibility", "public"),
        private_code=data.get("private_code"),
        status=data.get("status", "open"),
    )
    db.session.add(event)
    db.session.commit()
    return jsonify({"success": True, "data": event.to_dict()}), 201

@events_bp.route("/events", methods=["GET"])
def list_events():
    query = Event.query
    sport = request.args.get("sport")
    location = request.args.get("location")
    visibility = request.args.get("visibility")
    status = request.args.get("status")
    owner_id = request.args.get("owner_id", type=int)
    from_arg = request.args.get("from")
    to_arg = request.args.get("to")
    if sport:
        query = query.filter(Event.sport == sport)
    if location:
        query = query.filter(Event.location.ilike(f"%{location}%"))
    if visibility:
        query = query.filter(Event.visibility == visibility)
    if status:
        query = query.filter(Event.status == status)
    if owner_id is not None:
        query = query.filter(Event.owner_id == owner_id)
    if from_arg:
        try:
            query = query.filter(Event.start_time >= datetime.fromisoformat(from_arg))
        except (ValueError, TypeError):
            return jsonify({"success": False, "error": "invalid 'from' datetime"}), 400
    if to_arg:
        try:
            query = query.filter(Event.start_time <= datetime.fromisoformat(to_arg))
        except (ValueError, TypeError):
            return jsonify({"success": False, "error": "invalid 'to' datetime"}), 400
    events = query.order_by(Event.start_time.asc()).all()
    event_ids = [e.id for e in events]
    counts = {}
    if event_ids:
        rows = db.session.query(
            EventParticipant.event_id,
            func.count(EventParticipant.user_id)
        ).filter(
            EventParticipant.event_id.in_(event_ids),
            EventParticipant.status == 'confirmed'
        ).group_by(EventParticipant.event_id).all()
        counts = {eid: cnt for eid, cnt in rows}
    result = []
    for e in events:
        d = e.to_dict()
        d['confirmed_count'] = counts.get(e.id, 0)
        result.append(d)
    return jsonify({"success": True, "data": result}), 200

@events_bp.route("/events/<int:event_id>", methods=["GET"])
def get_event(event_id):
    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"success": False, "error": "event not found"}), 404
    return jsonify({"success": True, "data": event.to_dict()}), 200

@events_bp.route("/events/by-code/<string:code>", methods=["GET"])
def get_event_by_code(code):
    event = Event.query.filter_by(visibility="private", private_code=code).first()
    if not event:
        return jsonify({"success": False, "error": "event not found"}), 404
    return jsonify({"success": True, "data": event.to_dict()}), 200

@events_bp.route("/events/<int:event_id>", methods=["PUT"])
def update_event(event_id):
    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"success": False, "error": "event not found"}), 404
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "request body must be JSON"}), 400
    for field in ["sport", "location", "visibility", "private_code", "status"]:
        if field in data:
            setattr(event, field, data[field])
    if "start_time" in data:
        try:
            event.start_time = datetime.fromisoformat(data["start_time"])
        except (ValueError, TypeError):
            return jsonify({"success": False, "error": "invalid start_time format"}), 400
    if "end_time" in data:
        try:
            event.end_time = datetime.fromisoformat(data["end_time"])
        except (ValueError, TypeError):
            return jsonify({"success": False, "error": "invalid end_time format"}), 400
    if "max_players" in data:
        if not isinstance(data["max_players"], int) or data["max_players"] < 2:
            return jsonify({"success": False, "error": "max_players must be an integer >= 2"}), 400
        event.max_players = data["max_players"]
    db.session.commit()
    return jsonify({"success": True, "data": event.to_dict()}), 200

@events_bp.route("/events/<int:event_id>", methods=["DELETE"])
def delete_event(event_id):
    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"success": False, "error": "event not found"}), 404
    db.session.delete(event)
    db.session.commit()
    return jsonify({"success": True, "data": {"id": event_id}}), 200
