import jwt
from flask import Blueprint, current_app, jsonify, request as flask_request

from data import events, feedback, friendships, messages, participants, users

social_bp = Blueprint("social", __name__)


def jwt_secret():
    return current_app.config["JWT_SECRET"]


def message_max_chars():
    return current_app.config["MESSAGE_MAX_CHARS"]


def read(result):
    response, status = result
    payload = response.get_json(silent=True)
    return status, payload if payload is not None else {}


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

def relation_to(viewer_id, target_uid):
    if viewer_id == target_uid:
        return "self"
    status, body = read(friendships.get_friendships(viewer_id))
    items = body.get("data", []) if status == 200 else []
    return next(
        (f["status"] for f in items if target_uid in (f["requester_id"], f["addressee_id"])),
        None,
    )

def organizer_and_participant(viewer_id, target_uid, event_id):
    if not event_id:
        return False
    status, body = read(events.get_event(event_id))
    part_status, part_body = read(participants.list_participants(event_id))
    if status != 200 or part_status != 200:
        return False
    owner_id = body["data"]["owner_id"]
    members = {p["user_id"] for p in part_body.get("data", [])}
    return (viewer_id == owner_id and target_uid in members) or (target_uid == owner_id and viewer_id in members)

def can_access_channel(user_id, event_id):
    status, body = read(events.get_event(event_id))
    if status == 404:
        return False, ("event not found", 404)
    if status != 200:
        return False, ("failed to load event", 502)
    event = body["data"]
    if event["owner_id"] == user_id:
        return True, None
    part_status, part_body = read(participants.list_participants(event_id))
    if part_status != 200:
        return False, ("failed to load participants", 502)
    members = {p["user_id"]: p["status"] for p in part_body.get("data", [])}
    member_status = members.get(user_id)
    if member_status in ("confirmed", "attended"):
        return True, None
    return False, ("not a member of this channel", 403)

@social_bp.route("/friendships/request", methods=["POST"])
def friendship_request():
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    data = flask_request.get_json(silent=True) or {}
    username = data.get("username")
    if not isinstance(username, str) or not username.strip():
        return jsonify({"success": False, "error": "username is required"}), 400
    lookup_status, lookup_body = read(users.get_user_by_username(username.strip()))
    if lookup_status != 200:
        return jsonify({"success": False, "error": "user not found"}), 404
    addressee_id = lookup_body["data"]["id"]
    status, body = read(friendships.create_friendship({
        "requester_id": user_id,
        "addressee_id": addressee_id,
        "status": "pending",
    }))
    if status != 201:
        return jsonify({"success": False, "error": body.get("error", "failed to send friend request")}), status
    current_app.logger.info(f"user {user_id} sent friend request to {addressee_id}")
    return jsonify({"success": True, "data": body["data"]}), 201

@social_bp.route("/friendships/<int:friendship_id>/accept", methods=["POST"])
def friendship_accept(friendship_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    list_status, list_body = read(friendships.get_friendships(user_id))
    if list_status != 200:
        return jsonify({"success": False, "error": "failed to load friendships"}), list_status
    match = next(
        (f for f in list_body.get("data", []) if f["id"] == friendship_id),
        None,
    )
    if not match:
        return jsonify({"success": False, "error": "friendship not found"}), 404
    if match["addressee_id"] != user_id:
        return jsonify({"success": False, "error": "only the addressee can accept the request"}), 403
    if match["status"] != "pending":
        return jsonify({"success": False, "error": f"friendship is already '{match['status']}'"}), 409
    status, body = read(friendships.update_friendship(friendship_id, {"status": "accepted"}))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to accept friend request")}), status
    current_app.logger.info(f"user {user_id} accepted friendship {friendship_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@social_bp.route("/friendships/<int:friendship_id>/decline", methods=["POST"])
def friendship_decline(friendship_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    list_status, list_body = read(friendships.get_friendships(user_id))
    if list_status != 200:
        return jsonify({"success": False, "error": "failed to load friendships"}), list_status
    match = next(
        (f for f in list_body.get("data", []) if f["id"] == friendship_id),
        None,
    )
    if not match:
        return jsonify({"success": False, "error": "friendship not found"}), 404
    if match["addressee_id"] != user_id:
        return jsonify({"success": False, "error": "only the addressee can decline the request"}), 403
    status, body = read(friendships.update_friendship(friendship_id, {"status": "declined"}))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to decline friend request")}), status
    current_app.logger.info(f"user {user_id} declined friendship {friendship_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@social_bp.route("/friendships", methods=["GET"])
def list_friendships():
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    target_uid = user_id
    status_filter = flask_request.args.get("status")
    status, body = read(friendships.get_friendships(target_uid))
    if status != 200:
        return jsonify({"success": False, "error": "failed to load friendships"}), status
    items = body.get("data", [])
    if status_filter:
        items = [f for f in items if f.get("status") == status_filter]
    for f in items:
        f["perspective"] = "outgoing" if f["requester_id"] == target_uid else "incoming"
        f["other_id"] = f["addressee_id"] if f["requester_id"] == target_uid else f["requester_id"]
    return jsonify({"success": True, "data": items}), 200

@social_bp.route("/friendships/<int:friendship_id>", methods=["DELETE"])
def delete_friendship(friendship_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    list_status, list_body = read(friendships.get_friendships(user_id))
    if list_status != 200:
        return jsonify({"success": False, "error": "failed to load friendships"}), list_status
    match = next(
        (f for f in list_body.get("data", []) if f["id"] == friendship_id),
        None,
    )
    if not match:
        return jsonify({"success": False, "error": "friendship not found"}), 404
    if user_id not in (match["requester_id"], match["addressee_id"]):
        return jsonify({"success": False, "error": "not part of this friendship"}), 403
    status, body = read(friendships.delete_friendship(friendship_id))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to delete friendship")}), status
    current_app.logger.info(f"user {user_id} removed friendship {friendship_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@social_bp.route("/users/<int:target_uid>", methods=["GET"])
def get_user(target_uid):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    relation = relation_to(user_id, target_uid)
    name_only = relation == "pending"
    if relation not in ("self", "accepted", "pending"):
        name_only = organizer_and_participant(user_id, target_uid, flask_request.args.get("event_id", type=int))
        if not name_only:
            return jsonify({"success": False, "error": "you can only view your friends' profiles"}), 403
    status, body = read(users.get_user(target_uid))
    if status != 200:
        return jsonify({"success": False, "error": "user not found"}), 404
    profile = body["data"]
    if name_only:
        profile = {"id": profile["id"], "username": profile["username"]}
    elif relation != "self":
        profile.pop("email", None)
    return jsonify({"success": True, "data": profile}), 200

@social_bp.route("/users/<int:target_uid>", methods=["PUT"])
def update_user(target_uid):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    if target_uid != user_id:
        return jsonify({"success": False, "error": "you can only edit your own profile"}), 403
    data = flask_request.get_json(silent=True) or {}
    changes = {k: data[k] for k in ("username", "favourite_sport", "avatar_url") if k in data}
    status, body = read(users.update_user(user_id, changes))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to update profile")}), status
    current_app.logger.info(f"user {user_id} updated their profile")
    return jsonify({"success": True, "data": body["data"]}), 200

@social_bp.route("/users/<int:target_uid>/feedback", methods=["GET"])
def get_user_feedback(target_uid):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    if relation_to(user_id, target_uid) not in ("self", "accepted"):
        return jsonify({"success": False, "error": "you can only view your friends' profiles"}), 403
    status, body = read(feedback.get_feedback(target_uid))
    if status != 200:
        return jsonify({"success": False, "error": "failed to load feedback"}), status
    return jsonify({"success": True, "data": body.get("data", [])}), 200

@social_bp.route("/messages", methods=["POST"])
def post_message():
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    data = flask_request.get_json(silent=True) or {}
    event_id = data.get("event_id")
    body_text = (data.get("body") or "").strip()
    if not isinstance(event_id, int):
        return jsonify({"success": False, "error": "event_id is required"}), 400
    if not body_text:
        return jsonify({"success": False, "error": "message body is required"}), 400
    if len(body_text) > message_max_chars():
        return jsonify({"success": False, "error": f"message too long (max {message_max_chars()} chars)"}), 400
    ok, access_err = can_access_channel(user_id, event_id)
    if not ok:
        return jsonify({"success": False, "error": access_err[0]}), access_err[1]
    status, body = read(messages.create_message({
        "event_id": event_id,
        "sender_id": user_id,
        "body": body_text,
    }))
    if status != 201:
        return jsonify({"success": False, "error": body.get("error", "failed to send message")}), status
    current_app.logger.info(f"user {user_id} sent message in event {event_id} (msg {body['data'].get('id')})")
    return jsonify({"success": True, "data": body["data"]}), 201

@social_bp.route("/messages", methods=["GET"])
def list_messages():
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    channel = flask_request.args.get("channel", type=int)
    if not channel:
        return jsonify({"success": False, "error": "channel (event_id) query param is required"}), 400
    ok, access_err = can_access_channel(user_id, channel)
    if not ok:
        return jsonify({"success": False, "error": access_err[0]}), access_err[1]
    after = flask_request.args.get("after", type=int)
    limit = flask_request.args.get("limit", type=int)
    status, body = read(messages.list_messages(
        channel,
        after=after,
        limit=200 if limit is None else limit,
    ))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to load messages")}), status
    return jsonify({"success": True, "data": body.get("data", [])}), 200

@social_bp.route("/channels/<int:event_id>/touch", methods=["POST"])
def touch_channel(event_id):
    status, body = read(events.get_event(event_id))
    if status == 404:
        return jsonify({"success": False, "error": "event not found"}), 404
    if status != 200:
        return jsonify({"success": False, "error": "failed to load event"}), status
    current_app.logger.info(f"chat channel touched for event {event_id}")
    return jsonify({"success": True, "data": {"event_id": event_id, "channel": f"event:{event_id}"}}), 200
