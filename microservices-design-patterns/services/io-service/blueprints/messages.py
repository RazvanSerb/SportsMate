from flask import Blueprint, request, jsonify
from database import db, Event, User, Message

messages_bp = Blueprint("messages", __name__)


@messages_bp.route("/messages", methods=["POST"])
def create_message():
    data = request.get_json(silent=True)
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

@messages_bp.route("/messages", methods=["GET"])
def list_messages():
    channel = request.args.get("channel", type=int)
    if not channel:
        return jsonify({"success": False, "error": "channel (event_id) query param is required"}), 400
    if not db.session.get(Event, channel):
        return jsonify({"success": False, "error": "event not found"}), 404
    after = request.args.get("after", type=int)
    limit = request.args.get("limit", default=200, type=int)
    query = Message.query.filter_by(event_id=channel)
    if after is not None:
        query = query.filter(Message.id > after)
    messages = query.order_by(Message.created_at.asc()).limit(limit).all()
    return jsonify({"success": True, "data": [m.to_dict() for m in messages]}), 200
