import hashlib
import re
import time
import jwt
from datetime import datetime, timezone
from flask import Blueprint, current_app, jsonify, request as flask_request

from data import events as event_records, feedback, friendships, participants, users
from social_service import touch_channel
from trust_service import recalculate_event

events_bp = Blueprint("event_api", __name__)

CODE_FORMAT = re.compile(r"[A-Z0-9]{6,32}")
PARTICIPANT_TRANSITIONS = {
    "pending": ("confirmed", "rejected"),
    "confirmed": ("attended", "no_show"),
    "attended": ("attended", "no_show"),
    "no_show": ("attended", "no_show"),
}


def jwt_secret():
    return current_app.config["JWT_SECRET"]


def trust_threshold():
    return current_app.config["TRUST_THRESHOLD"]


def trust_default_score():
    return current_app.config["TRUST_DEFAULT_SCORE"]


def code_max_attempts():
    return current_app.config["PRIVATE_CODE_MAX_ATTEMPTS"]


def code_window():
    return current_app.config["PRIVATE_CODE_WINDOW_SECONDS"]


def hash_code(code):
    if code is None:
        return None
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def clean_code(code):
    return code.strip().upper() if isinstance(code, str) else ""


def recent_wrong_codes(user_id):
    wrong_codes = current_app.extensions.setdefault("wrong_private_codes", {})
    cutoff = time.time() - code_window()
    wrong_codes[user_id] = [t for t in wrong_codes.get(user_id, []) if t > cutoff]
    return wrong_codes[user_id]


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

def trust_score(user_id):
    try:
        status, payload = read(feedback.get_trust_score(user_id))
        if status == 200:
            return float(payload.get("data", {}).get("score", trust_default_score()))
    except ValueError as e:
        current_app.logger.warning(f"trust score unavailable, participation left pending: {e}")
        return None
    return trust_default_score()

def as_utc(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt

def user_has_overlap(user_id, new_event):
    status, body = read(participants.list_user_events(user_id))
    if status != 200:
        return False
    try:
        new_start = as_utc(new_event["start_time"])
        new_end = as_utc(new_event["end_time"])
    except (KeyError, ValueError):
        return False
    new_id = new_event.get("id")
    for ev in body.get("data", []):
        if new_id is not None and ev["id"] == new_id:
            continue
        if ev.get("status") == "completed":
            continue
        if ev.get("membership") in ("rejected", "no_show"):
            continue
        try:
            start = as_utc(ev["start_time"])
            end = as_utc(ev["end_time"])
        except (KeyError, ValueError):
            continue
        if start < new_end and new_start < end:
            return True
    return False

def viewer_friend_ids(viewer_id):
    if viewer_id is None:
        return set()
    status, body = read(friendships.get_friendships(viewer_id))
    if status != 200:
        return set()
    friends = set()
    for f in body.get("data", []):
        if f.get("status") != "accepted":
            continue
        other = f["addressee_id"] if f["requester_id"] == viewer_id else f["requester_id"]
        friends.add(other)
    return friends

def enrich_event(event, viewer_id=None):
    status, body = read(participants.list_participants(event["id"]))
    rows = body.get("data", []) if status == 200 else []
    friend_ids = viewer_friend_ids(viewer_id)
    for p in rows:
        p["is_friend"] = p["user_id"] in friend_ids
        p["is_self"] = viewer_id is not None and p["user_id"] == viewer_id
    event["participants"] = rows
    return event

def join_flow(event_id, user_id):
    status, body = read(event_records.get_event(event_id))
    if status == 404:
        return jsonify({"success": False, "error": "event not found"}), 404
    if status != 200:
        return jsonify({"success": False, "error": "failed to load event"}), 502
    event = body["data"]
    if event.get("visibility") == "private":
        return jsonify({"success": False, "error": "private events can only be joined with their code"}), 403
    if event.get("status") != "open":
        return jsonify({"success": False, "error": "event is not open for joining"}), 409
    if event["owner_id"] == user_id:
        return jsonify({"success": False, "error": "owner cannot join their own event"}), 409
    if user_has_overlap(user_id, event):
        return jsonify({"success": False, "error": "user already has an overlapping event"}), 409
    score = trust_score(user_id)
    desired_status = "confirmed" if score is not None and score >= trust_threshold() else "pending"
    status, body = read(participants.add_participant(event_id, {"user_id": user_id, "status": desired_status}))
    if status == 409 and desired_status == "confirmed":
        status, body = read(participants.add_participant(event_id, {"user_id": user_id, "status": "pending"}))
        desired_status = "pending"
    if status not in (200, 201):
        return jsonify({"success": False, "error": body.get("error", "failed to join event")}), status
    current_app.logger.info(f"user {user_id} joined event {event_id} as {desired_status}")
    return jsonify({
        "success": True,
        "data": {
            "event_id": event_id,
            "user_id": user_id,
            "status": desired_status,
            "trust_score": score,
        },
    }), 200 if desired_status == "confirmed" else 202

@events_bp.route("/events", methods=["POST"])
def create_event():
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    data = flask_request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "error": "request body must be json"}), 400
    required = ["sport", "location", "start_time", "end_time", "max_players"]
    missing = [f for f in required if f not in data]
    if missing:
        return jsonify({"success": False, "error": f"missing fields: {', '.join(missing)}"}), 400
    try:
        start_time = as_utc(data["start_time"])
        end_time = as_utc(data["end_time"])
    except (ValueError, TypeError):
        return jsonify({"success": False, "error": "invalid datetime format (use iso 8601)"}), 400
    if end_time <= start_time:
        return jsonify({"success": False, "error": "end_time must be after start_time"}), 400
    visibility = data.get("visibility", "public")
    if visibility not in ("public", "private"):
        return jsonify({"success": False, "error": "visibility must be public or private"}), 400
    private_code = clean_code(data.get("private_code"))
    if visibility == "private" and not CODE_FORMAT.fullmatch(private_code):
        return jsonify({"success": False, "error": "private events require a private_code of at least 6 letters or digits"}), 400
    if user_has_overlap(user_id, {"start_time": data["start_time"], "end_time": data["end_time"]}):
        return jsonify({"success": False, "error": "user already has an overlapping event"}), 409
    payload = {
        "owner_id": user_id,
        "sport": data["sport"],
        "location": data["location"],
        "start_time": data["start_time"],
        "end_time": data["end_time"],
        "max_players": data["max_players"],
        "visibility": visibility,
        "private_code": private_code if visibility == "private" else None,
        "status": "open",
    }
    status, body = read(event_records.create_event(payload))
    if status != 201:
        return jsonify({"success": False, "error": body.get("error", "failed to create event")}), status
    new_event_id = body["data"]["id"]
    current_app.logger.info(f"event created by user {user_id}: {new_event_id}")
    part_status, part_body = read(participants.add_participant(
        new_event_id,
        {"user_id": user_id, "status": "confirmed", "role": "organizer"},
    ))
    if part_status not in (200, 201):
        current_app.logger.warning(
            f"failed to auto-add organizer {user_id} to event {new_event_id}: {part_status}"
        )
    try:
        touch_channel(new_event_id)
    except Exception as e:
        current_app.logger.warning(f"channel touch failed: {e}")
    return jsonify({"success": True, "data": body["data"]}), 201

@events_bp.route("/events", methods=["GET"])
def list_events():
    params = {"visibility": "public"}
    for key in ("sport", "location", "from", "to"):
        value = flask_request.args.get(key)
        if value:
            params[key] = value
    status_arg = flask_request.args.get("status")
    params["status"] = status_arg or "open"
    if flask_request.args.get("mine") == "true":
        user_id, err = current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        target_uid = flask_request.args.get("user_id", type=int) or user_id
        if target_uid != user_id and target_uid not in viewer_friend_ids(user_id):
            return jsonify({"success": False, "error": "you can only view your friends' events"}), 403
        status, body = read(participants.list_user_events(target_uid))
        found = body.get("data", [])
        if target_uid != user_id:
            found = [
                {k: v for k, v in ev.items() if k != "private_code"}
                for ev in found if ev.get("visibility") != "private"
            ]
        return jsonify({"success": True, "data": found}), status
    status, body = read(event_records.list_events(
        sport=params.get("sport"),
        location=params.get("location"),
        visibility=params.get("visibility"),
        status=params.get("status"),
        from_time=params.get("from"),
        to_time=params.get("to"),
    ))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to load events")}), status
    now_dt = datetime.now(timezone.utc)
    found = []
    for ev in body.get("data", []):
        try:
            ev_end = datetime.fromisoformat(ev["end_time"])
            if ev_end.tzinfo is None:
                ev_end = ev_end.replace(tzinfo=timezone.utc)
            if ev_end < now_dt:
                continue
        except (ValueError, TypeError, KeyError):
            pass
        found.append({k: v for k, v in ev.items() if k != "private_code"})
    return jsonify({"success": True, "data": found}), 200

@events_bp.route("/events/<int:event_id>", methods=["GET"])
def get_event(event_id):
    viewer_id, err = current_user()
    status, body = read(event_records.get_event(event_id))
    if status == 404:
        return jsonify({"success": False, "error": "event not found"}), 404
    if status != 200:
        return jsonify({"success": False, "error": "failed to load event"}), status
    event = body["data"]
    if viewer_id != event.get("owner_id"):
        event.pop("private_code", None)
    enrich_event(event, viewer_id=viewer_id)
    if event.get("visibility") == "private" and viewer_id != event.get("owner_id") and not any(p["is_self"] for p in event["participants"]):
        return jsonify({"success": False, "error": "event not found"}), 404
    return jsonify({"success": True, "data": event}), 200

@events_bp.route("/events/<int:event_id>/join", methods=["POST"])
def join_event(event_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    return join_flow(event_id, user_id)

def join_private_flow(event, user_id):
    event_id = event["id"]
    if event.get("visibility") != "private":
        return jsonify({"success": False, "error": "event is not private"}), 400
    if event.get("status") != "open":
        return jsonify({"success": False, "error": "event is not open for joining"}), 409
    if event["owner_id"] == user_id:
        return jsonify({"success": False, "error": "owner cannot join their own event"}), 409
    if user_has_overlap(user_id, event):
        return jsonify({"success": False, "error": "user already has an overlapping event"}), 409
    status, body = read(participants.add_participant(event_id, {"user_id": user_id, "status": "confirmed"}))
    if status == 409:
        status, body = read(participants.add_participant(event_id, {"user_id": user_id, "status": "pending"}))
        final_status = "pending"
    else:
        final_status = "confirmed"
    if status not in (200, 201):
        return jsonify({"success": False, "error": body.get("error", "failed to join event")}), status
    current_app.logger.info(f"user {user_id} joined private event {event_id} as {final_status}")
    return jsonify({
        "success": True,
        "data": {"event_id": event_id, "user_id": user_id, "status": final_status},
    }), 200 if final_status == "confirmed" else 202

@events_bp.route("/events/join-private", methods=["POST"])
def join_private_by_code():
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    data = flask_request.get_json(silent=True) or {}
    code = clean_code(data.get("private_code"))
    if not code:
        return jsonify({"success": False, "error": "private_code is required"}), 400
    if len(recent_wrong_codes(user_id)) >= code_max_attempts():
        return jsonify({"success": False, "error": "too many wrong codes, try again in a few minutes"}), 429
    if not CODE_FORMAT.fullmatch(code):
        recent_wrong_codes(user_id).append(time.time())
        return jsonify({"success": False, "error": "invalid private code"}), 403
    status, body = read(event_records.get_event_by_code(code))
    if status == 404:
        recent_wrong_codes(user_id).append(time.time())
        return jsonify({"success": False, "error": "invalid private code"}), 403
    if status != 200:
        return jsonify({"success": False, "error": "failed to load event"}), 502
    return join_private_flow(body["data"], user_id)

@events_bp.route("/events/<int:event_id>/join-private", methods=["POST"])
def join_private_event(event_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    data = flask_request.get_json(silent=True) or {}
    code = clean_code(data.get("private_code"))
    if not code:
        return jsonify({"success": False, "error": "private_code is required"}), 400
    if len(recent_wrong_codes(user_id)) >= code_max_attempts():
        return jsonify({"success": False, "error": "too many wrong codes, try again in a few minutes"}), 429
    status, body = read(event_records.get_event(event_id))
    if status == 404:
        return jsonify({"success": False, "error": "event not found"}), 404
    if status != 200:
        return jsonify({"success": False, "error": "failed to load event"}), 502
    event = body["data"]
    if event.get("private_code") != code:
        recent_wrong_codes(user_id).append(time.time())
        return jsonify({"success": False, "error": "invalid private code"}), 403
    return join_private_flow(event, user_id)

@events_bp.route("/events/<int:event_id>/approve/<int:target_uid>", methods=["POST"])
def approve_participant(event_id, target_uid):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    status, body = read(event_records.get_event(event_id))
    if status == 404:
        return jsonify({"success": False, "error": "event not found"}), 404
    if status != 200:
        return jsonify({"success": False, "error": "failed to load event"}), 502
    event = body["data"]
    if event["owner_id"] != user_id:
        return jsonify({"success": False, "error": "only the organizer can approve participants"}), 403
    transition_err = participant_transition_error(event_id, target_uid, "confirmed")
    if transition_err:
        return jsonify({"success": False, "error": transition_err[0]}), transition_err[1]
    status, body = read(participants.update_participant(event_id, target_uid, {"status": "confirmed"}))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to approve participant")}), status
    current_app.logger.info(f"organizer {user_id} approved user {target_uid} on event {event_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@events_bp.route("/events/<int:event_id>/leave", methods=["DELETE"])
def leave_event(event_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    event, load_err = load_event(event_id)
    if load_err:
        return jsonify({"success": False, "error": load_err[0]}), load_err[1]
    if event.get("status") == "completed":
        return jsonify({"success": False, "error": "cannot leave a completed event"}), 409
    status, body = read(participants.remove_participant(event_id, user_id))
    if status == 404:
        return jsonify({"success": False, "error": "participant not found"}), 404
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to leave event")}), status
    current_app.logger.info(f"user {user_id} left event {event_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

def load_event(event_id):
    status, body = read(event_records.get_event(event_id))
    if status == 404:
        return None, ("event not found", 404)
    if status != 200:
        return None, ("failed to load event", 502)
    return body["data"], None

def participant_statuses(event_id):
    status, body = read(participants.list_participants(event_id))
    if status != 200:
        return None
    return {p["user_id"]: p.get("status") for p in body.get("data", [])}

def participant_transition_error(event_id, target_uid, new_status):
    statuses = participant_statuses(event_id)
    if statuses is None:
        return "failed to load participants", 502
    if target_uid not in statuses:
        return "participant not found", 404
    current = statuses[target_uid]
    if new_status not in PARTICIPANT_TRANSITIONS.get(current, ()):
        return f"cannot change participant status from '{current}' to '{new_status}'", 409
    return None

def apply_attendance(event_id, attendance_map):
    failures = []
    statuses = participant_statuses(event_id) or {}
    for uid, present in attendance_map.items():
        try:
            uid_int = int(uid)
        except (TypeError, ValueError):
            failures.append({"user_id": uid, "error": "invalid user id"})
            continue
        new_status = "attended" if present else "no_show"
        current = statuses.get(uid_int)
        if current is not None and new_status not in PARTICIPANT_TRANSITIONS.get(current, ()):
            failures.append({
                "user_id": uid_int,
                "error": f"cannot change participant status from '{current}' to '{new_status}'",
            })
            continue
        status, body = read(participants.update_participant(event_id, uid_int, {"status": new_status}))
        if status != 200:
            failures.append({
                "user_id": uid_int,
                "error": body.get("error", f"http {status}"),
            })
    return failures

@events_bp.route("/events/<int:event_id>/attendance", methods=["POST"])
def mark_attendance(event_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    event, load_err = load_event(event_id)
    if load_err:
        return jsonify({"success": False, "error": load_err[0]}), load_err[1]
    if event["owner_id"] != user_id:
        return jsonify({"success": False, "error": "only the organizer can mark attendance"}), 403
    data = flask_request.get_json(silent=True) or {}
    attendance = data.get("attendance")
    if not isinstance(attendance, dict) or not attendance:
        return jsonify({"success": False, "error": "attendance map is required"}), 400
    for v in attendance.values():
        if not isinstance(v, bool):
            return jsonify({"success": False, "error": "attendance values must be boolean"}), 400
    failures = apply_attendance(event_id, attendance)
    current_app.logger.info(
        f"organizer {user_id} marked attendance for event {event_id}: "
        f"{len(attendance) - len(failures)}/{len(attendance)} ok"
    )
    status = 200 if not failures else 207
    return jsonify({
        "success": not failures,
        "data": {"event_id": event_id, "applied": len(attendance) - len(failures), "failures": failures},
    }), status

@events_bp.route("/events/<int:event_id>/kick/<int:target_uid>", methods=["DELETE"])
def kick_participant(event_id, target_uid):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    event, load_err = load_event(event_id)
    if load_err:
        return jsonify({"success": False, "error": load_err[0]}), load_err[1]
    if event["owner_id"] != user_id:
        return jsonify({"success": False, "error": "only the organizer can kick participants"}), 403
    if target_uid == user_id:
        return jsonify({"success": False, "error": "organizer cannot kick themselves"}), 400
    try:
        start = datetime.fromisoformat(event["start_time"])
    except (KeyError, ValueError):
        start = None
    if start is not None and start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if start is not None and datetime.now(timezone.utc) >= start:
        return jsonify({"success": False, "error": "cannot kick after the event has started"}), 409
    status, body = read(participants.remove_participant(event_id, target_uid))
    if status == 404:
        return jsonify({"success": False, "error": "participant not found"}), 404
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to kick participant")}), status
    current_app.logger.info(f"organizer {user_id} kicked user {target_uid} from event {event_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@events_bp.route("/events/<int:event_id>/invite/<int:friend_uid>", methods=["POST"])
def invite_friend(event_id, friend_uid):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    if friend_uid == user_id:
        return jsonify({"success": False, "error": "cannot invite yourself"}), 400
    event, load_err = load_event(event_id)
    if load_err:
        return jsonify({"success": False, "error": load_err[0]}), load_err[1]
    if event["owner_id"] != user_id:
        return jsonify({"success": False, "error": "only the organizer can invite"}), 403
    if event.get("status") != "open":
        return jsonify({"success": False, "error": "event is not open"}), 409
    friends = viewer_friend_ids(user_id)
    if friend_uid not in friends:
        return jsonify({"success": False, "error": "user is not an accepted friend"}), 403
    status, body = read(participants.add_participant(
        event_id,
        {"user_id": friend_uid, "status": "pending", "role": "invited"},
    ))
    if status == 409:
        return jsonify({"success": False, "error": body.get("error", "user is already involved with this event")}), 409
    if status != 201:
        return jsonify({"success": False, "error": body.get("error", "failed to invite friend")}), status
    current_app.logger.info(f"organizer {user_id} invited friend {friend_uid} to event {event_id}")
    return jsonify({"success": True, "data": body["data"]}), 201

@events_bp.route("/events/<int:event_id>/accept-invite", methods=["POST"])
def accept_invite(event_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    event, load_err = load_event(event_id)
    if load_err:
        return jsonify({"success": False, "error": load_err[0]}), load_err[1]
    if event.get("status") != "open":
        return jsonify({"success": False, "error": "event is not open"}), 409
    part_status, part_body = read(participants.list_participants(event_id))
    if part_status != 200:
        return jsonify({"success": False, "error": "failed to load participants"}), 502
    match = next(
        (p for p in part_body.get("data", [])
         if p["user_id"] == user_id and p.get("role") == "invited" and p.get("status") == "pending"),
        None,
    )
    if not match:
        return jsonify({"success": False, "error": "no pending invitation for this event"}), 404
    if user_has_overlap(user_id, event):
        return jsonify({"success": False, "error": "user already has an overlapping event"}), 409
    status, body = read(participants.update_participant(
        event_id,
        user_id,
        {"status": "confirmed", "role": "player"},
    ))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to accept invitation")}), status
    current_app.logger.info(f"user {user_id} accepted invitation to event {event_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@events_bp.route("/events/<int:event_id>/decline-invite", methods=["POST"])
def decline_invite(event_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    part_status, part_body = read(participants.list_participants(event_id))
    if part_status == 404:
        return jsonify({"success": False, "error": "event not found"}), 404
    if part_status != 200:
        return jsonify({"success": False, "error": "failed to load participants"}), 502
    match = next(
        (p for p in part_body.get("data", [])
         if p["user_id"] == user_id and p.get("role") == "invited" and p.get("status") == "pending"),
        None,
    )
    if not match:
        return jsonify({"success": False, "error": "no pending invitation for this event"}), 404
    status, body = read(participants.remove_participant(event_id, user_id))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to decline invitation")}), status
    current_app.logger.info(f"user {user_id} declined invitation to event {event_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@events_bp.route("/events/<int:event_id>/start", methods=["POST"])
def start_event(event_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    event, load_err = load_event(event_id)
    if load_err:
        return jsonify({"success": False, "error": load_err[0]}), load_err[1]
    if event["owner_id"] != user_id:
        return jsonify({"success": False, "error": "only the organizer can start the event"}), 403
    if event.get("status") != "open":
        return jsonify({"success": False, "error": f"event status must be 'open' to start (currently: {event.get('status')})"}), 409
    status, body = read(event_records.update_event(event_id, {"status": "in_progress"}))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to start event")}), status
    current_app.logger.info(f"event {event_id} started by user {user_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@events_bp.route("/events/<int:event_id>/reject/<int:target_uid>", methods=["POST"])
def reject_participant(event_id, target_uid):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    event, load_err = load_event(event_id)
    if load_err:
        return jsonify({"success": False, "error": load_err[0]}), load_err[1]
    if event["owner_id"] != user_id:
        return jsonify({"success": False, "error": "only the organizer can reject participants"}), 403
    transition_err = participant_transition_error(event_id, target_uid, "rejected")
    if transition_err:
        return jsonify({"success": False, "error": transition_err[0]}), transition_err[1]
    status, body = read(participants.update_participant(event_id, target_uid, {"status": "rejected"}))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to reject participant")}), status
    current_app.logger.info(f"organizer {user_id} rejected user {target_uid} on event {event_id}")
    return jsonify({"success": True, "data": body["data"]}), 200

@events_bp.route("/events/recommended", methods=["GET"])
def recommended_events():
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    now_iso = datetime.now(timezone.utc).isoformat()
    mine_status, mine_body = read(participants.list_user_events(user_id))
    my_events = mine_body.get("data", []) if mine_status == 200 else []
    my_event_ids = {e["id"] for e in my_events}
    favourite_sport = None
    user_status, user_body = read(users.get_user(user_id))
    if user_status == 200:
        favourite_sport = (user_body.get("data") or {}).get("favourite_sport")
    if not favourite_sport:
        sport_counts = {}
        for e in my_events:
            if e.get("membership") in ("confirmed", "attended") or e.get("membership") == "owner":
                if e.get("status") == "completed":
                    sport_counts[e["sport"]] = sport_counts.get(e["sport"], 0) + 1
        favourite_sport = max(sport_counts, key=sport_counts.get) if sport_counts else None
    fav_lc = favourite_sport.lower() if favourite_sport else None
    status, body = read(event_records.list_events(visibility="public", status="open", from_time=now_iso))
    candidates = body.get("data", []) if status == 200 else []
    out = []
    for ev in candidates:
        if ev["id"] in my_event_ids:
            continue
        if ev["owner_id"] == user_id:
            continue
        if user_has_overlap(user_id, ev):
            continue
        ev.pop("private_code", None)
        out.append(ev)
    out.sort(key=lambda e: (
        0 if fav_lc and (e.get("sport") or "").lower() == fav_lc else 1,
        e.get("start_time", ""),
    ))
    return jsonify({
        "success": True,
        "data": out,
        "meta": {"favourite_sport": favourite_sport, "count": len(out)},
    }), 200

@events_bp.route("/events/<int:event_id>/complete", methods=["POST"])
def complete_event(event_id):
    user_id, err = current_user()
    if err:
        return jsonify({"success": False, "error": err[0]}), err[1]
    event, load_err = load_event(event_id)
    if load_err:
        return jsonify({"success": False, "error": load_err[0]}), load_err[1]
    if event["owner_id"] != user_id:
        return jsonify({"success": False, "error": "only the organizer can complete the event"}), 403
    if event.get("status") not in ("open", "in_progress"):
        return jsonify({"success": False, "error": "event already completed"}), 409
    data = flask_request.get_json(silent=True) or {}
    attendance = data.get("attendance")
    attendance_failures = []
    if attendance:
        if not isinstance(attendance, dict):
            return jsonify({"success": False, "error": "attendance must be an object"}), 400
        for v in attendance.values():
            if not isinstance(v, bool):
                return jsonify({"success": False, "error": "attendance values must be boolean"}), 400
        attendance_failures = apply_attendance(event_id, attendance)
    status, body = read(event_records.update_event(event_id, {"status": "completed"}))
    if status != 200:
        return jsonify({"success": False, "error": body.get("error", "failed to complete event")}), status
    try:
        recalculate_event(event_id)
    except Exception as e:
        current_app.logger.warning(f"trust recalculate failed: {e}")
    current_app.logger.info(f"event {event_id} marked completed by user {user_id}")
    return jsonify({
        "success": True,
        "data": {**body["data"], "attendance_failures": attendance_failures},
    }), 200
