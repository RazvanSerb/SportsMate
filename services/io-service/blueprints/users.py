from flask import Blueprint, request, jsonify
from sqlalchemy import func
from database import db, User

users_bp = Blueprint("users", __name__)


@users_bp.route("/users", methods=["POST"])
def create_user():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "request body must be JSON"}), 400
    username = data.get("username")
    email = data.get("email")
    pass_hash = data.get("pass_hash")
    if not username or not email or not pass_hash:
        return jsonify({"success": False, "error": "username, email and pass_hash are required"}), 400
    if User.query.filter(func.lower(User.username) == username.lower()).first():
        return jsonify({"success": False, "error": "username already exists"}), 409
    if User.query.filter_by(email=email).first():
        return jsonify({"success": False, "error": "email already exists"}), 409
    user = User(
        username=username,
        email=email,
        pass_hash=pass_hash
    )
    db.session.add(user)
    db.session.commit()
    return jsonify({"success": True, "data": user.to_dict()}), 201

@users_bp.route("/users/<int:user_id>", methods=["GET"])
def get_user(user_id):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"success": False, "error": "user not found"}), 404
    return jsonify({"success": True, "data": user.to_dict()}), 200

@users_bp.route("/users/<int:user_id>", methods=["PUT"])
def update_user(user_id):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"success": False, "error": "user not found"}), 404
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "request body must be JSON"}), 400
    if "username" in data:
        existing = User.query.filter(func.lower(User.username) == data["username"].lower()).first()
        if existing and existing.id != user_id:
            return jsonify({"success": False, "error": "username already exists"}), 409
        user.username = data["username"]
    if "email" in data:
        existing = User.query.filter_by(email=data["email"]).first()
        if existing and existing.id != user_id:
            return jsonify({"success": False, "error": "email already exists"}), 409
        user.email = data["email"]
    if "pass_hash" in data:
        user.pass_hash = data["pass_hash"]
    if "favourite_sport" in data:
        user.favourite_sport = data["favourite_sport"]
    if "avatar_url" in data:
        user.avatar_url = data["avatar_url"]
    db.session.commit()
    return jsonify({"success": True, "data": user.to_dict()}), 200

@users_bp.route("/users/<int:user_id>", methods=["DELETE"])
def delete_user(user_id):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"success": False, "error": "user not found"}), 404
    db.session.delete(user)
    db.session.commit()
    return jsonify({"success": True, "data": {"id": user_id}}), 200

@users_bp.route("/users/by-username/<string:username>", methods=["GET"])
def get_user_by_username(username):
    user = User.query.filter(func.lower(User.username) == username.lower()).first()
    if not user:
        return jsonify({"success": False, "error": "user not found"}), 404
    data = user.to_dict()
    data["pass_hash"] = user.pass_hash
    return jsonify({"success": True, "data": data}), 200
