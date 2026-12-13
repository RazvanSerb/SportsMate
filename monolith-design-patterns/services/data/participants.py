from flask import jsonify

from database import db, Event, EventParticipant, User


def list_user_events(user_id, role="any", status=None):
    if not db.session.get(User, user_id):
        return jsonify({"success": False, "error": "user not found"}), 404
    role_filter = role or "any"
    result = []
    seen = set()
    if role_filter in ("any", "owner"):
        owned = Event.query.filter_by(owner_id=user_id).all()
        for ev in owned:
            seen.add(ev.id)
            result.append({**ev.to_dict(), "membership": "owner"})
    if role_filter in ("any", "participant"):
        q = EventParticipant.query.filter_by(user_id=user_id)
        if status:
            q = q.filter_by(status=status)
        for p in q.all():
            if p.event_id in seen:
                continue
            ev = db.session.get(Event, p.event_id)
            if ev:
                seen.add(ev.id)
                result.append({**ev.to_dict(), "membership": p.status})
    return jsonify({"success": True, "data": result}), 200


def add_participant(event_id, data):
    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"success": False, "error": "event not found"}), 404
    if not data or "user_id" not in data:
        return jsonify({"success": False, "error": "user_id is required"}), 400
    user_id = data["user_id"]
    if not db.session.get(User, user_id):
        return jsonify({"success": False, "error": "user not found"}), 404
    existing = db.session.get(EventParticipant, (event_id, user_id))
    desired_status = data.get("status", "confirmed")
    if existing and existing.status not in ("rejected", "no_show"):
        return jsonify({"success": False, "error": "user already joined this event"}), 409
    if desired_status in ("confirmed", "pending"):
        reserved = EventParticipant.query.filter(
            EventParticipant.event_id == event_id,
            EventParticipant.status.in_(("confirmed", "pending")),
        ).count()
        if reserved >= event.max_players:
            return jsonify({"success": False, "error": "event is full"}), 409
    if existing:
        existing.status = desired_status
        existing.role = data.get("role", existing.role)
        db.session.commit()
        return jsonify({"success": True, "data": existing.to_dict()}), 200
    participant = EventParticipant(
        event_id=event_id,
        user_id=user_id,
        role=data.get("role", "player"),
        status=desired_status,
    )
    db.session.add(participant)
    db.session.commit()
    return jsonify({"success": True, "data": participant.to_dict()}), 201


def list_participants(event_id):
    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"success": False, "error": "event not found"}), 404
    participants = EventParticipant.query.filter_by(event_id=event_id).all()
    return jsonify({"success": True, "data": [p.to_dict() for p in participants]}), 200


def update_participant(event_id, user_id, data):
    participant = db.session.get(EventParticipant, (event_id, user_id))
    if not participant:
        return jsonify({"success": False, "error": "participant not found"}), 404
    data = data or {}
    if "status" in data:
        new_status = data["status"]
        if new_status not in ("pending", "confirmed", "rejected", "attended", "no_show"):
            return jsonify({"success": False, "error": "invalid status"}), 400
        if new_status == "confirmed" and participant.status not in ("confirmed", "pending"):
            event = db.session.get(Event, event_id)
            reserved = EventParticipant.query.filter(
                EventParticipant.event_id == event_id,
                EventParticipant.status.in_(("confirmed", "pending")),
            ).count()
            if reserved >= event.max_players:
                return jsonify({"success": False, "error": "event is full"}), 409
        participant.status = new_status
    if "role" in data:
        participant.role = data["role"]
    db.session.commit()
    return jsonify({"success": True, "data": participant.to_dict()}), 200


def remove_participant(event_id, user_id):
    participant = db.session.get(EventParticipant, (event_id, user_id))
    if not participant:
        return jsonify({"success": False, "error": "participant not found"}), 404
    db.session.delete(participant)
    db.session.commit()
    return jsonify({"success": True, "data": {"event_id": event_id, "user_id": user_id}}), 200
