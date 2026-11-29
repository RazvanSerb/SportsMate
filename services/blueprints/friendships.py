from flask import Blueprint, request, jsonify
from sqlalchemy import and_, or_
from database import db, User, Friendship

friendships_bp = Blueprint("friendships", __name__)


@friendships_bp.route("/friendships", methods=["POST"])
def create_friendship():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "request body must be JSON"}), 400
    requester_id = data.get("requester_id")
    addressee_id = data.get("addressee_id")
    if not requester_id or not addressee_id:
        return jsonify({"success": False, "error": "requester_id and addressee_id are required"}), 400
    if requester_id == addressee_id:
        return jsonify({"success": False, "error": "cannot send friend request to yourself"}), 400
    if not db.session.get(User, requester_id):
        return jsonify({"success": False, "error": "requester user not found"}), 404
    if not db.session.get(User, addressee_id):
        return jsonify({"success": False, "error": "addressee user not found"}), 404
    existing = Friendship.query.filter(
        or_(
            and_(Friendship.requester_id == requester_id, Friendship.addressee_id == addressee_id),
            and_(Friendship.requester_id == addressee_id, Friendship.addressee_id == requester_id),
        )
    ).first()
    if existing:
        return jsonify({"success": False, "error": "friendship already exists"}), 409
    friendship = Friendship(
        requester_id=requester_id,
        addressee_id=addressee_id,
        status=data.get("status", "pending"),
    )
    db.session.add(friendship)
    db.session.commit()
    return jsonify({"success": True, "data": friendship.to_dict()}), 201

@friendships_bp.route("/friendships/<int:user_id>", methods=["GET"])
def get_friendships(user_id):
    if not db.session.get(User, user_id):
        return jsonify({"success": False, "error": "user not found"}), 404
    friendships = Friendship.query.filter(
        or_(Friendship.requester_id == user_id, Friendship.addressee_id == user_id)
    ).all()
    return jsonify({"success": True, "data": [f.to_dict() for f in friendships]}), 200

@friendships_bp.route("/friendships/<int:friendship_id>", methods=["DELETE"])
def delete_friendship(friendship_id):
    friendship = db.session.get(Friendship, friendship_id)
    if not friendship:
        return jsonify({"success": False, "error": "friendship not found"}), 404
    db.session.delete(friendship)
    db.session.commit()
    return jsonify({"success": True, "data": {"id": friendship_id}}), 200


@friendships_bp.route("/friendships/<int:friendship_id>", methods=["PATCH"])
def update_friendship(friendship_id):
    friendship = db.session.get(Friendship, friendship_id)
    if not friendship:
        return jsonify({"success": False, "error": "friendship not found"}), 404
    data = request.get_json(silent=True) or {}
    if "status" in data:
        if data["status"] not in ("pending", "accepted", "declined", "blocked"):
            return jsonify({"success": False, "error": "invalid status"}), 400
        friendship.status = data["status"]
    db.session.commit()
    return jsonify({"success": True, "data": friendship.to_dict()}), 200
