from flask import jsonify

from database import db, Event, Message, User


def create_message(data):
    if not data:
        return jsonify({"success": False, "error": "request body must be JSON"}), 400
    event_id = data.get("event_id")
    sender_id = data.get("sender_id")
    body = data.get("body")
    if not event_id or not sender_id or not body:
        return jsonify({"success": False, "error": "event_id, sender_id and body are required"}), 400
    if not db.session.get(Event, event_id):
        return jsonify({"success": False, "error": "event not found"}), 404
    if not db.session.get(User, sender_id):
        return jsonify({"success": False, "error": "sender user not found"}), 404
    message = Message(event_id=event_id, sender_id=sender_id, body=body)
    db.session.add(message)
    db.session.commit()
    return jsonify({"success": True, "data": message.to_dict()}), 201


def list_messages(channel, after=None, limit=200):
    if not channel:
        return jsonify({"success": False, "error": "channel (event_id) query param is required"}), 400
    if not db.session.get(Event, channel):
        return jsonify({"success": False, "error": "event not found"}), 404
    query = Message.query.filter_by(event_id=channel)
    if after is not None:
        query = query.filter(Message.id > after)
    messages = query.order_by(Message.created_at.asc()).limit(limit).all()
    return jsonify({"success": True, "data": [m.to_dict() for m in messages]}), 200
