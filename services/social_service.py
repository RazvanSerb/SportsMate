import jwt
from flask import Blueprint, current_app, jsonify, request as flask_request

from io_service import IoError, io_delete as _io_delete, io_get as _io_get, io_patch as _io_patch, io_post as _io_post

social_bp = Blueprint("social", __name__)


def _jwt_secret():
    return current_app.config["JWT_SECRET"]


def _message_max_chars():
    return current_app.config["MESSAGE_MAX_CHARS"]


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

def _can_access_channel(user_id, event_id):
    try:
        ev_resp = _io_get(f"/events/{event_id}")
    except IoError:
        return False, ("io-service unreachable", 503)
    if ev_resp.status_code == 404:
        return False, ("event not found", 404)
    if ev_resp.status_code != 200:
        return False, ("failed to load event", 502)
    event = ev_resp.json()["data"]
    if event["owner_id"] == user_id:
        return True, None
    try:
        p_resp = _io_get(f"/events/{event_id}/participants")
    except IoError:
        return False, ("io-service unreachable", 503)
    if p_resp.status_code != 200:
        return False, ("failed to load participants", 502)
    members = {p["user_id"]: p["status"] for p in p_resp.json().get("data", [])}
    status = members.get(user_id)
    if status in ("confirmed", "pending", "attended"):
        return True, None
    return False, ("not a member of this channel", 403)

@social_bp.route("/friendships/request", methods=["POST"])
def friendship_request():
    user_id, err = _current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    data = flask_request.get_json(silent=True) or {}
    addressee_id = data.get("addressee_id")
    if not isinstance(addressee_id, int):
        return jsonify({"success": False, "error": "addressee_id is required"}), 400
    if addressee_id == user_id:
        return jsonify({"success": False, "error": "cannot send friend request to yourself"}), 400
    try:
        resp = _io_post(
            "/friendships",
            json={"requester_id": user_id, "addressee_id": addressee_id, "status": "pending"},
        )
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    body = resp.json() if resp.content else {}
    if resp.status_code != 201:
        return jsonify({"success": False, "error": body.get("error", "failed to send friend request")}), resp.status_code
    current_app.logger.info(f"user {user_id} sent friend request to {addressee_id}")
    return jsonify({"success": True, "data": body["data"]}), 201

@social_bp.route("/friendships/<int:friendship_id>/accept", methods=["POST"])
def friendship_accept(friendship_id):
    user_id, err = _current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    try:
        list_resp = _io_get(f"/friendships/{user_id}")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    if list_resp.status_code != 200:
        return jsonify({"success": False, "error": "failed to load friendships"}), list_resp.status_code
    match = next(
        (f for f in list_resp.json().get("data", []) if f["id"] == friendship_id),
        None,
    )
    if not match:
        return jsonify({"success": False, "error": "friendship not found"}), 404
    if match["addressee_id"] != user_id:
        return jsonify({"success": False, "error": "only the addressee can accept the request"}), 403
    if match["status"] != "pending":
        return jsonify({"success": False, "error": f"friendship is already '{match['status']}'"}), 409
    try:
        resp = _io_patch(f"/friendships/{friendship_id}", json={"status": "accepted"})
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    body = resp.json() if resp.content else {}
    if resp.status_code != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to accept friend request")}), resp.status_code
    current_app.logger.info(f"user {user_id} accepted friendship {friendship_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@social_bp.route("/friendships/<int:friendship_id>/decline", methods=["POST"])
def friendship_decline(friendship_id):
    user_id, err = _current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    try:
        list_resp = _io_get(f"/friendships/{user_id}")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    if list_resp.status_code != 200:
        return jsonify({"success": False, "error": "failed to load friendships"}), list_resp.status_code
    match = next(
        (f for f in list_resp.json().get("data", []) if f["id"] == friendship_id),
        None,
    )
    if not match:
        return jsonify({"success": False, "error": "friendship not found"}), 404
    if match["addressee_id"] != user_id:
        return jsonify({"success": False, "error": "only the addressee can decline the request"}), 403
    try:
        resp = _io_patch(f"/friendships/{friendship_id}", json={"status": "declined"})
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    body = resp.json() if resp.content else {}
    if resp.status_code != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to decline friend request")}), resp.status_code
    current_app.logger.info(f"user {user_id} declined friendship {friendship_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@social_bp.route("/friendships", methods=["GET"])
def list_friendships():
    user_id, err = _current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    target_uid = flask_request.args.get("user_id", type=int) or user_id
    status_filter = flask_request.args.get("status")
    try:
        resp = _io_get(f"/friendships/{target_uid}")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    if resp.status_code != 200:
        return jsonify({"success": False, "error": "failed to load friendships"}), resp.status_code
    items = resp.json().get("data", [])
    if status_filter:
        items = [f for f in items if f.get("status") == status_filter]
    for f in items:
        f["perspective"] = "outgoing" if f["requester_id"] == target_uid else "incoming"
        f["other_id"] = f["addressee_id"] if f["requester_id"] == target_uid else f["requester_id"]
    return jsonify({"success": True, "data": items}), 200

@social_bp.route("/friendships/<int:friendship_id>", methods=["DELETE"])
def delete_friendship(friendship_id):
    user_id, err = _current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    try:
        list_resp = _io_get(f"/friendships/{user_id}")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    if list_resp.status_code != 200:
        return jsonify({"success": False, "error": "failed to load friendships"}), list_resp.status_code
    match = next(
        (f for f in list_resp.json().get("data", []) if f["id"] == friendship_id),
        None,
    )
    if not match:
        return jsonify({"success": False, "error": "friendship not found"}), 404
    if user_id not in (match["requester_id"], match["addressee_id"]):
        return jsonify({"success": False, "error": "not part of this friendship"}), 403
    try:
        resp = _io_delete(f"/friendships/{friendship_id}")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    body = resp.json() if resp.content else {}
    if resp.status_code != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to delete friendship")}), resp.status_code
    current_app.logger.info(f"user {user_id} removed friendship {friendship_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@social_bp.route("/messages", methods=["POST"])
def post_message():
    user_id, err = _current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    data = flask_request.get_json(silent=True) or {}
    event_id = data.get("event_id")
    body_text = (data.get("body") or "").strip()
    if not isinstance(event_id, int):
        return jsonify({"success": False, "error": "event_id is required"}), 400
    if not body_text:
        return jsonify({"success": False, "error": "message body is required"}), 400
    if len(body_text) > _message_max_chars():
        return jsonify({"success": False, "error": f"message too long (max {_message_max_chars()} chars)"}), 400
    ok, access_err = _can_access_channel(user_id, event_id)
    if not ok:
        return jsonify({"success": False, "error": access_err[0]}), access_err[1]
    try:
        resp = _io_post(
            "/messages",
            json={"event_id": event_id, "sender_id": user_id, "body": body_text},
        )
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    body = resp.json() if resp.content else {}
    if resp.status_code != 201:
        return jsonify({"success": False, "error": body.get("error", "failed to send message")}), resp.status_code
    current_app.logger.info(f"user {user_id} sent message in event {event_id} (msg {body['data'].get('id')})")
    return jsonify({"success": True, "data": body["data"]}), 201

@social_bp.route("/messages", methods=["GET"])
def list_messages():
    user_id, err = _current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    channel = flask_request.args.get("channel", type=int)
    if not channel:
        return jsonify({"success": False, "error": "channel (event_id) query param is required"}), 400
    ok, access_err = _can_access_channel(user_id, channel)
    if not ok:
        return jsonify({"success": False, "error": access_err[0]}), access_err[1]
    params = {"channel": channel}
    after = flask_request.args.get("after", type=int)
    if after is not None:
        params["after"] = after
    limit = flask_request.args.get("limit", type=int)
    if limit is not None:
        params["limit"] = limit
    try:
        resp = _io_get("/messages", params=params)
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    if resp.status_code != 200:
        try:
            body = resp.json()
        except ValueError:
            body = {}
        return jsonify({"success": False, "error": body.get("error", "failed to load messages")}), resp.status_code
    return jsonify({"success": True, "data": resp.json().get("data", [])}), 200

@social_bp.route("/channels/<int:event_id>/touch", methods=["POST"])
def touch_channel(event_id):
    try:
        resp = _io_get(f"/events/{event_id}")
    except IoError as e:
        current_app.logger.error(f"io-service unreachable: {e}")
        return jsonify({"success": False, "error": "io-service unreachable"}), 503
    if resp.status_code == 404:
        return jsonify({"success": False, "error": "event not found"}), 404
    if resp.status_code != 200:
        return jsonify({"success": False, "error": "failed to load event"}), resp.status_code
    current_app.logger.info(f"chat channel touched for event {event_id}")
    return jsonify({"success": True, "data": {"event_id": event_id, "channel": f"event:{event_id}"}}), 200
