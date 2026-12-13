import os
import logging
import json
import hashlib
import re
import time
import requests
import jwt
from datetime import datetime, timezone
from flask import Flask, jsonify, request as flask_request


def create_app():
    app = Flask(__name__)

    service_name = os.environ.get("SERVICE_NAME", "event-service")
    io_base_url = os.environ.get("IO_BASE_URL", "http://io-service:5000")
    trust_base_url = os.environ.get("TRUST_BASE_URL", "http://trust-service:5000")
    social_base_url = os.environ.get("SOCIAL_BASE_URL", "http://social-service:5000")
    jwt_secret = os.environ["JWT_SECRET"]
    trust_threshold = float(os.environ.get("TRUST_THRESHOLD", "3.0"))
    trust_default_score = float(os.environ.get("TRUST_DEFAULT_SCORE", "5.0"))
    request_timeout = int(os.environ.get("HTTP_TIMEOUT", "10"))
    participant_transitions = {
        "pending": ("confirmed", "rejected"),
        "confirmed": ("attended", "no_show"),
        "attended": ("attended", "no_show"),
        "no_show": ("attended", "no_show"),
    }
    code_format = re.compile(r"[A-Z0-9]{6,32}")
    code_max_attempts = int(os.environ.get("PRIVATE_CODE_MAX_ATTEMPTS", "5"))
    code_window = int(os.environ.get("PRIVATE_CODE_WINDOW_SECONDS", "600"))
    wrong_codes = {}

    # Configure structured JSON logging
    class JSONFormatter(logging.Formatter):
        def format(self, record):
            log_record = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "service": service_name,
                "message": record.getMessage(),
                "logger": record.name,
            }
            if record.exc_info and record.exc_info[0] is not None:
                log_record["exception"] = self.formatException(record.exc_info)
            return json.dumps(log_record)

    app.json.sort_keys = False
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())
    app.logger.handlers = [handler]
    app.logger.setLevel(logging.INFO)

    def _hash_code(code):
        if code is None:
            return None
        return hashlib.sha256(code.encode("utf-8")).hexdigest()

    def _clean_code(code):
        return code.strip().upper() if isinstance(code, str) else ""

    def _recent_wrong_codes(user_id):
        cutoff = time.time() - code_window
        wrong_codes[user_id] = [t for t in wrong_codes.get(user_id, []) if t > cutoff]
        return wrong_codes[user_id]

    def _current_user():
        auth_header = flask_request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            try:
                claims = jwt.decode(
                    token,
                    jwt_secret,
                    algorithms=["HS256"],
                    issuer="sportsmate-auth",
                )
                return int(claims["uid"]), None
            except jwt.ExpiredSignatureError:
                return None, ("token expired", 401)
            except jwt.InvalidTokenError as e:
                return None, (f"invalid token: {e}", 401)
        return None, ("authentication required", 401)

    def _io_get(path, **kwargs):
        return requests.get(f"{io_base_url}{path}", timeout=request_timeout, **kwargs)

    def _io_post(path, **kwargs):
        return requests.post(f"{io_base_url}{path}", timeout=request_timeout, **kwargs)

    def _io_patch(path, **kwargs):
        return requests.patch(f"{io_base_url}{path}", timeout=request_timeout, **kwargs)

    def _io_put(path, **kwargs):
        return requests.put(f"{io_base_url}{path}", timeout=request_timeout, **kwargs)

    def _io_delete(path, **kwargs):
        return requests.delete(f"{io_base_url}{path}", timeout=request_timeout, **kwargs)

    def _trust_score(user_id):
        try:
            resp = requests.get(
                f"{trust_base_url}/trust-scores/{user_id}",
                timeout=request_timeout,
            )
            if resp.status_code >= 500:
                raise requests.RequestException(f"trust-service returned {resp.status_code}")
            if resp.status_code == 200:
                payload = resp.json()
                return float(payload.get("data", {}).get("score", trust_default_score))
        except (requests.RequestException, ValueError) as e:
            app.logger.warning(f"trust-service unavailable, participation left pending: {e}")
            return None
        return trust_default_score

    def _as_utc(value):
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    def _user_has_overlap(user_id, new_event):
        try:
            resp = _io_get(f"/users/{user_id}/events")
        except requests.RequestException:
            return False
        if resp.status_code != 200:
            return False
        try:
            new_start = _as_utc(new_event["start_time"])
            new_end = _as_utc(new_event["end_time"])
        except (KeyError, ValueError):
            return False
        new_id = new_event.get("id")
        for ev in resp.json().get("data", []):
            if new_id is not None and ev["id"] == new_id:
                continue
            if ev.get("status") == "completed":
                continue
            if ev.get("membership") in ("rejected", "no_show"):
                continue
            try:
                start = _as_utc(ev["start_time"])
                end = _as_utc(ev["end_time"])
            except (KeyError, ValueError):
                continue
            if start < new_end and new_start < end:
                return True
        return False

    def _viewer_friend_ids(viewer_id):
        if viewer_id is None:
            return set()
        try:
            resp = _io_get(f"/friendships/{viewer_id}")
        except requests.RequestException:
            return set()
        if resp.status_code != 200:
            return set()
        friends = set()
        for f in resp.json().get("data", []):
            if f.get("status") != "accepted":
                continue
            other = f["addressee_id"] if f["requester_id"] == viewer_id else f["requester_id"]
            friends.add(other)
        return friends

    def _enrich_event(event, viewer_id=None):
        try:
            resp = _io_get(f"/events/{event['id']}/participants")
            participants = resp.json().get("data", []) if resp.status_code == 200 else []
        except requests.RequestException:
            participants = []
        friend_ids = _viewer_friend_ids(viewer_id)
        for p in participants:
            p["is_friend"] = p["user_id"] in friend_ids
            p["is_self"] = viewer_id is not None and p["user_id"] == viewer_id
        event["participants"] = participants
        return event

    def _join_flow(event_id, user_id):
        ev_resp = _io_get(f"/events/{event_id}")
        if ev_resp.status_code == 404:
            return jsonify({"success": False, "error": "event not found"}), 404
        if ev_resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load event"}), 502
        event = ev_resp.json()["data"]
        if event.get("visibility") == "private":
            return jsonify({"success": False, "error": "private events can only be joined with their code"}), 403
        if event.get("status") != "open":
            return jsonify({"success": False, "error": "event is not open for joining"}), 409
        if event["owner_id"] == user_id:
            return jsonify({"success": False, "error": "owner cannot join their own event"}), 409
        if _user_has_overlap(user_id, event):
            return jsonify({"success": False, "error": "user already has an overlapping event"}), 409
        score = _trust_score(user_id)
        desired_status = "confirmed" if score is not None and score >= trust_threshold else "pending"
        resp = _io_post(
            f"/events/{event_id}/participants",
            json={"user_id": user_id, "status": desired_status},
        )
        if resp.status_code == 409 and desired_status == "confirmed":
            resp = _io_post(
                f"/events/{event_id}/participants",
                json={"user_id": user_id, "status": "pending"},
            )
            desired_status = "pending"
        if resp.status_code not in (200, 201):
            try:
                body = resp.json()
            except ValueError:
                body = {}
            return jsonify({"success": False, "error": body.get("error", "failed to join event")}), resp.status_code
        app.logger.info(f"user {user_id} joined event {event_id} as {desired_status}")
        return jsonify({
            "success": True,
            "data": {
                "event_id": event_id,
                "user_id": user_id,
                "status": desired_status,
                "trust_score": score,
            },
        }), 200 if desired_status == "confirmed" else 202

    @app.route("/events", methods=["POST"])
    def create_event():
        user_id, err = _current_user()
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
            start_time = _as_utc(data["start_time"])
            end_time = _as_utc(data["end_time"])
        except (ValueError, TypeError):
            return jsonify({"success": False, "error": "invalid datetime format (use iso 8601)"}), 400
        if end_time <= start_time:
            return jsonify({"success": False, "error": "end_time must be after start_time"}), 400
        visibility = data.get("visibility", "public")
        if visibility not in ("public", "private"):
            return jsonify({"success": False, "error": "visibility must be public or private"}), 400
        private_code = _clean_code(data.get("private_code"))
        if visibility == "private" and not code_format.fullmatch(private_code):
            return jsonify({"success": False, "error": "private events require a private_code of at least 6 letters or digits"}), 400
        if _user_has_overlap(user_id, {"start_time": data["start_time"], "end_time": data["end_time"]}):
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
        try:
            resp = _io_post("/events", json=payload)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        try:
            body = resp.json() if resp.content else {}
        except ValueError:
            body = {}
        if resp.status_code != 201:
            return jsonify({"success": False, "error": body.get("error", "failed to create event")}), resp.status_code
        new_event_id = body["data"]["id"]
        app.logger.info(f"event created by user {user_id}: {new_event_id}")
        try:
            part_resp = _io_post(
                f"/events/{new_event_id}/participants",
                json={"user_id": user_id, "status": "confirmed", "role": "organizer"},
            )
            if part_resp.status_code not in (200, 201):
                app.logger.warning(
                    f"failed to auto-add organizer {user_id} to event {new_event_id}: "
                    f"{part_resp.status_code}"
                )
        except requests.RequestException as e:
            app.logger.warning(f"could not auto-add organizer as participant: {e}")
        try:
            requests.post(
                f"{social_base_url}/channels/{new_event_id}/touch",
                timeout=request_timeout,
            )
        except requests.RequestException as e:
            app.logger.warning(f"social-service channel touch failed: {e}")
        return jsonify({"success": True, "data": body["data"]}), 201

    @app.route("/events", methods=["GET"])
    def list_events():
        params = {"visibility": "public"}
        for key in ("sport", "location", "from", "to"):
            value = flask_request.args.get(key)
            if value:
                params[key] = value
        status_arg = flask_request.args.get("status")
        params["status"] = status_arg or "open"
        if flask_request.args.get("mine") == "true":
            user_id, err = _current_user()
            if err:
                return jsonify({"success": False, "error": err[0]}), err[1]
            target_uid = flask_request.args.get("user_id", type=int) or user_id
            if target_uid != user_id and target_uid not in _viewer_friend_ids(user_id):
                return jsonify({"success": False, "error": "you can only view your friends' events"}), 403
            try:
                resp = _io_get(f"/users/{target_uid}/events")
            except requests.RequestException as e:
                app.logger.error(f"io-service unreachable: {e}")
                return jsonify({"success": False, "error": "io-service unreachable"}), 503
            body = resp.json() if resp.content else {"data": []}
            events = body.get("data", [])
            if target_uid != user_id:
                events = [
                    {k: v for k, v in ev.items() if k != "private_code"}
                    for ev in events if ev.get("visibility") != "private"
                ]
            return jsonify({"success": True, "data": events}), resp.status_code
        try:
            resp = _io_get("/events", params=params)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {"data": []}
        if resp.status_code != 200:
            return jsonify({"success": False, "error": body.get("error", "failed to load events")}), resp.status_code
        now_dt = datetime.now(timezone.utc)
        events = []
        for ev in body.get("data", []):
            try:
                ev_end = datetime.fromisoformat(ev["end_time"])
                if ev_end.tzinfo is None:
                    ev_end = ev_end.replace(tzinfo=timezone.utc)
                if ev_end < now_dt:
                    continue
            except (ValueError, TypeError, KeyError):
                pass
            events.append({k: v for k, v in ev.items() if k != "private_code"})
        return jsonify({"success": True, "data": events}), 200

    @app.route("/events/<int:event_id>", methods=["GET"])
    def get_event(event_id):
        viewer_id, _ = _current_user()
        try:
            resp = _io_get(f"/events/{event_id}")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if resp.status_code == 404:
            return jsonify({"success": False, "error": "event not found"}), 404
        if resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load event"}), resp.status_code
        event = resp.json()["data"]
        if viewer_id != event.get("owner_id"):
            event.pop("private_code", None)
        _enrich_event(event, viewer_id=viewer_id)
        if event.get("visibility") == "private" and viewer_id != event.get("owner_id") and not any(p["is_self"] for p in event["participants"]):
            return jsonify({"success": False, "error": "event not found"}), 404
        return jsonify({"success": True, "data": event}), 200

    @app.route("/events/<int:event_id>/join", methods=["POST"])
    def join_event(event_id):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        try:
            return _join_flow(event_id, user_id)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503

    def _join_private_flow(event, user_id):
        event_id = event["id"]
        if event.get("visibility") != "private":
            return jsonify({"success": False, "error": "event is not private"}), 400
        if event.get("status") != "open":
            return jsonify({"success": False, "error": "event is not open for joining"}), 409
        if event["owner_id"] == user_id:
            return jsonify({"success": False, "error": "owner cannot join their own event"}), 409
        if _user_has_overlap(user_id, event):
            return jsonify({"success": False, "error": "user already has an overlapping event"}), 409
        resp = _io_post(
            f"/events/{event_id}/participants",
            json={"user_id": user_id, "status": "confirmed"},
        )
        if resp.status_code == 409:
            resp = _io_post(
                f"/events/{event_id}/participants",
                json={"user_id": user_id, "status": "pending"},
            )
            final_status = "pending"
        else:
            final_status = "confirmed"
        if resp.status_code not in (200, 201):
            try:
                body = resp.json()
            except ValueError:
                body = {}
            return jsonify({"success": False, "error": body.get("error", "failed to join event")}), resp.status_code
        app.logger.info(f"user {user_id} joined private event {event_id} as {final_status}")
        return jsonify({
            "success": True,
            "data": {"event_id": event_id, "user_id": user_id, "status": final_status},
        }), 200 if final_status == "confirmed" else 202

    @app.route("/events/join-private", methods=["POST"])
    def join_private_by_code():
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        data = flask_request.get_json(silent=True) or {}
        code = _clean_code(data.get("private_code"))
        if not code:
            return jsonify({"success": False, "error": "private_code is required"}), 400
        if len(_recent_wrong_codes(user_id)) >= code_max_attempts:
            return jsonify({"success": False, "error": "too many wrong codes, try again in a few minutes"}), 429
        if not code_format.fullmatch(code):
            _recent_wrong_codes(user_id).append(time.time())
            return jsonify({"success": False, "error": "invalid private code"}), 403
        try:
            ev_resp = _io_get(f"/events/by-code/{code}")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if ev_resp.status_code == 404:
            _recent_wrong_codes(user_id).append(time.time())
            return jsonify({"success": False, "error": "invalid private code"}), 403
        if ev_resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load event"}), 502
        event = ev_resp.json()["data"]
        try:
            return _join_private_flow(event, user_id)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503

    @app.route("/events/<int:event_id>/join-private", methods=["POST"])
    def join_private_event(event_id):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        data = flask_request.get_json(silent=True) or {}
        code = _clean_code(data.get("private_code"))
        if not code:
            return jsonify({"success": False, "error": "private_code is required"}), 400
        if len(_recent_wrong_codes(user_id)) >= code_max_attempts:
            return jsonify({"success": False, "error": "too many wrong codes, try again in a few minutes"}), 429
        try:
            ev_resp = _io_get(f"/events/{event_id}")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if ev_resp.status_code == 404:
            return jsonify({"success": False, "error": "event not found"}), 404
        if ev_resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load event"}), 502
        event = ev_resp.json()["data"]
        if event.get("private_code") != code:
            _recent_wrong_codes(user_id).append(time.time())
            return jsonify({"success": False, "error": "invalid private code"}), 403
        try:
            return _join_private_flow(event, user_id)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503

    @app.route("/events/<int:event_id>/approve/<int:target_uid>", methods=["POST"])
    def approve_participant(event_id, target_uid):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        try:
            ev_resp = _io_get(f"/events/{event_id}")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if ev_resp.status_code == 404:
            return jsonify({"success": False, "error": "event not found"}), 404
        if ev_resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load event"}), 502
        event = ev_resp.json()["data"]
        if event["owner_id"] != user_id:
            return jsonify({"success": False, "error": "only the organizer can approve participants"}), 403
        try:
            transition_err = _participant_transition_error(event_id, target_uid, "confirmed")
            if transition_err:
                return jsonify({"success": False, "error": transition_err[0]}), transition_err[1]
            resp = _io_patch(
                f"/events/{event_id}/participants/{target_uid}",
                json={"status": "confirmed"},
            )
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            return jsonify({"success": False, "error": body.get("error", "failed to approve participant")}), resp.status_code
        app.logger.info(f"organizer {user_id} approved user {target_uid} on event {event_id}")
        return jsonify({"success": True, "data": body["data"]}), 200

    @app.route("/events/<int:event_id>/leave", methods=["DELETE"])
    def leave_event(event_id):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        event, load_err, _ = _load_event(event_id)
        if load_err:
            return jsonify({"success": False, "error": load_err[0]}), load_err[1]
        if event.get("status") == "completed":
            return jsonify({"success": False, "error": "cannot leave a completed event"}), 409
        try:
            resp = _io_delete(f"/events/{event_id}/participants/{user_id}")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code == 404:
            return jsonify({"success": False, "error": "participant not found"}), 404
        if resp.status_code != 200:
            return jsonify({"success": False, "error": body.get("error", "failed to leave event")}), resp.status_code
        app.logger.info(f"user {user_id} left event {event_id}")
        return jsonify({"success": True, "data": body["data"]}), 200

    def _load_event(event_id):
        try:
            ev_resp = _io_get(f"/events/{event_id}")
        except requests.RequestException as e:
            return None, ("io-service unreachable", 503), str(e)
        if ev_resp.status_code == 404:
            return None, ("event not found", 404), None
        if ev_resp.status_code != 200:
            return None, ("failed to load event", 502), None
        return ev_resp.json()["data"], None, None

    def _participant_statuses(event_id):
        p_resp = _io_get(f"/events/{event_id}/participants")
        if p_resp.status_code != 200:
            return None
        return {p["user_id"]: p.get("status") for p in p_resp.json().get("data", [])}

    def _participant_transition_error(event_id, target_uid, new_status):
        statuses = _participant_statuses(event_id)
        if statuses is None:
            return "failed to load participants", 502
        if target_uid not in statuses:
            return "participant not found", 404
        current = statuses[target_uid]
        if new_status not in participant_transitions.get(current, ()):
            return f"cannot change participant status from '{current}' to '{new_status}'", 409
        return None

    def _apply_attendance(event_id, attendance_map):
        failures = []
        statuses = _participant_statuses(event_id) or {}
        for uid, present in attendance_map.items():
            try:
                uid_int = int(uid)
            except (TypeError, ValueError):
                failures.append({"user_id": uid, "error": "invalid user id"})
                continue
            new_status = "attended" if present else "no_show"
            current = statuses.get(uid_int)
            if current is not None and new_status not in participant_transitions.get(current, ()):
                failures.append({
                    "user_id": uid_int,
                    "error": f"cannot change participant status from '{current}' to '{new_status}'",
                })
                continue
            try:
                r = _io_patch(
                    f"/events/{event_id}/participants/{uid_int}",
                    json={"status": new_status},
                )
            except requests.RequestException as e:
                failures.append({"user_id": uid_int, "error": str(e)})
                continue
            if r.status_code != 200:
                try:
                    body = r.json()
                except ValueError:
                    body = {}
                failures.append({
                    "user_id": uid_int,
                    "error": body.get("error", f"http {r.status_code}"),
                })
        return failures

    @app.route("/events/<int:event_id>/attendance", methods=["POST"])
    def mark_attendance(event_id):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        event, load_err, _ = _load_event(event_id)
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
        try:
            failures = _apply_attendance(event_id, attendance)
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        app.logger.info(
            f"organizer {user_id} marked attendance for event {event_id}: "
            f"{len(attendance) - len(failures)}/{len(attendance)} ok"
        )
        status = 200 if not failures else 207
        return jsonify({
            "success": not failures,
            "data": {"event_id": event_id, "applied": len(attendance) - len(failures), "failures": failures},
        }), status

    @app.route("/events/<int:event_id>/kick/<int:target_uid>", methods=["DELETE"])
    def kick_participant(event_id, target_uid):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        event, load_err, _ = _load_event(event_id)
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
        try:
            resp = _io_delete(f"/events/{event_id}/participants/{target_uid}")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code == 404:
            return jsonify({"success": False, "error": "participant not found"}), 404
        if resp.status_code != 200:
            return jsonify({"success": False, "error": body.get("error", "failed to kick participant")}), resp.status_code
        app.logger.info(f"organizer {user_id} kicked user {target_uid} from event {event_id}")
        return jsonify({"success": True, "data": body["data"]}), 200

    @app.route("/events/<int:event_id>/invite/<int:friend_uid>", methods=["POST"])
    def invite_friend(event_id, friend_uid):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        if friend_uid == user_id:
            return jsonify({"success": False, "error": "cannot invite yourself"}), 400
        event, load_err, _ = _load_event(event_id)
        if load_err:
            return jsonify({"success": False, "error": load_err[0]}), load_err[1]
        if event["owner_id"] != user_id:
            return jsonify({"success": False, "error": "only the organizer can invite"}), 403
        if event.get("status") != "open":
            return jsonify({"success": False, "error": "event is not open"}), 409
        friends = _viewer_friend_ids(user_id)
        if friend_uid not in friends:
            return jsonify({"success": False, "error": "user is not an accepted friend"}), 403
        try:
            resp = _io_post(
                f"/events/{event_id}/participants",
                json={"user_id": friend_uid, "status": "pending", "role": "invited"},
            )
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code == 409:
            return jsonify({"success": False, "error": body.get("error", "user is already involved with this event")}), 409
        if resp.status_code != 201:
            return jsonify({"success": False, "error": body.get("error", "failed to invite friend")}), resp.status_code
        app.logger.info(f"organizer {user_id} invited friend {friend_uid} to event {event_id}")
        return jsonify({"success": True, "data": body["data"]}), 201

    @app.route("/events/<int:event_id>/accept-invite", methods=["POST"])
    def accept_invite(event_id):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        event, load_err, _ = _load_event(event_id)
        if load_err:
            return jsonify({"success": False, "error": load_err[0]}), load_err[1]
        if event.get("status") != "open":
            return jsonify({"success": False, "error": "event is not open"}), 409
        try:
            p_resp = _io_get(f"/events/{event_id}/participants")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if p_resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load participants"}), 502
        match = next(
            (p for p in p_resp.json().get("data", [])
             if p["user_id"] == user_id and p.get("role") == "invited" and p.get("status") == "pending"),
            None,
        )
        if not match:
            return jsonify({"success": False, "error": "no pending invitation for this event"}), 404
        if _user_has_overlap(user_id, event):
            return jsonify({"success": False, "error": "user already has an overlapping event"}), 409
        try:
            resp = _io_patch(
                f"/events/{event_id}/participants/{user_id}",
                json={"status": "confirmed", "role": "player"},
            )
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            return jsonify({"success": False, "error": body.get("error", "failed to accept invitation")}), resp.status_code
        app.logger.info(f"user {user_id} accepted invitation to event {event_id}")
        return jsonify({"success": True, "data": body["data"]}), 200

    @app.route("/events/<int:event_id>/decline-invite", methods=["POST"])
    def decline_invite(event_id):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        try:
            p_resp = _io_get(f"/events/{event_id}/participants")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        if p_resp.status_code == 404:
            return jsonify({"success": False, "error": "event not found"}), 404
        if p_resp.status_code != 200:
            return jsonify({"success": False, "error": "failed to load participants"}), 502
        match = next(
            (p for p in p_resp.json().get("data", [])
             if p["user_id"] == user_id and p.get("role") == "invited" and p.get("status") == "pending"),
            None,
        )
        if not match:
            return jsonify({"success": False, "error": "no pending invitation for this event"}), 404
        try:
            resp = _io_delete(f"/events/{event_id}/participants/{user_id}")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            return jsonify({"success": False, "error": body.get("error", "failed to decline invitation")}), resp.status_code
        app.logger.info(f"user {user_id} declined invitation to event {event_id}")
        return jsonify({"success": True, "data": body["data"]}), 200

    @app.route("/events/<int:event_id>/start", methods=["POST"])
    def start_event(event_id):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        event, load_err, _ = _load_event(event_id)
        if load_err:
            return jsonify({"success": False, "error": load_err[0]}), load_err[1]
        if event["owner_id"] != user_id:
            return jsonify({"success": False, "error": "only the organizer can start the event"}), 403
        if event.get("status") != "open":
            return jsonify({"success": False, "error": f"event status must be 'open' to start (currently: {event.get('status')})"}), 409
        try:
            resp = _io_put(f"/events/{event_id}", json={"status": "in_progress"})
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            return jsonify({"success": False, "error": body.get("error", "failed to start event")}), resp.status_code
        app.logger.info(f"event {event_id} started by user {user_id}")
        return jsonify({"success": True, "data": body["data"]}), 200

    @app.route("/events/<int:event_id>/reject/<int:target_uid>", methods=["POST"])
    def reject_participant(event_id, target_uid):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        event, load_err, _ = _load_event(event_id)
        if load_err:
            return jsonify({"success": False, "error": load_err[0]}), load_err[1]
        if event["owner_id"] != user_id:
            return jsonify({"success": False, "error": "only the organizer can reject participants"}), 403
        try:
            transition_err = _participant_transition_error(event_id, target_uid, "rejected")
            if transition_err:
                return jsonify({"success": False, "error": transition_err[0]}), transition_err[1]
            resp = _io_patch(
                f"/events/{event_id}/participants/{target_uid}",
                json={"status": "rejected"},
            )
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            return jsonify({"success": False, "error": body.get("error", "failed to reject participant")}), resp.status_code
        app.logger.info(f"organizer {user_id} rejected user {target_uid} on event {event_id}")
        return jsonify({"success": True, "data": body["data"]}), 200

    @app.route("/events/recommended", methods=["GET"])
    def recommended_events():
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            mine_resp = _io_get(f"/users/{user_id}/events")
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        my_events = mine_resp.json().get("data", []) if mine_resp.status_code == 200 else []
        my_event_ids = {e["id"] for e in my_events}
        favourite_sport = None
        try:
            user_resp = _io_get(f"/users/{user_id}")
            if user_resp.status_code == 200:
                favourite_sport = (user_resp.json().get("data") or {}).get("favourite_sport")
        except requests.RequestException as e:
            app.logger.warning(f"io-service unreachable when loading user: {e}")
        if not favourite_sport:
            sport_counts = {}
            for e in my_events:
                if e.get("membership") in ("confirmed", "attended") or e.get("membership") == "owner":
                    if e.get("status") == "completed":
                        sport_counts[e["sport"]] = sport_counts.get(e["sport"], 0) + 1
            favourite_sport = max(sport_counts, key=sport_counts.get) if sport_counts else None
        fav_lc = favourite_sport.lower() if favourite_sport else None
        try:
            resp = _io_get("/events", params={"visibility": "public", "status": "open", "from": now_iso})
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        candidates = resp.json().get("data", []) if resp.status_code == 200 else []
        out = []
        for ev in candidates:
            if ev["id"] in my_event_ids:
                continue
            if ev["owner_id"] == user_id:
                continue
            if _user_has_overlap(user_id, ev):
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

    @app.route("/events/<int:event_id>/complete", methods=["POST"])
    def complete_event(event_id):
        user_id, err = _current_user()
        if err:
            return jsonify({"success": False, "error": err[0]}), err[1]
        event, load_err, _ = _load_event(event_id)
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
            try:
                attendance_failures = _apply_attendance(event_id, attendance)
            except requests.RequestException as e:
                app.logger.error(f"io-service unreachable: {e}")
                return jsonify({"success": False, "error": "io-service unreachable"}), 503
        try:
            resp = _io_put(f"/events/{event_id}", json={"status": "completed"})
        except requests.RequestException as e:
            app.logger.error(f"io-service unreachable: {e}")
            return jsonify({"success": False, "error": "io-service unreachable"}), 503
        body = resp.json() if resp.content else {}
        if resp.status_code != 200:
            return jsonify({"success": False, "error": body.get("error", "failed to complete event")}), resp.status_code
        try:
            requests.post(
                f"{trust_base_url}/trust-scores/recalculate",
                json={"event_id": event_id},
                timeout=request_timeout,
            )
        except requests.RequestException as e:
            app.logger.warning(f"trust-service notify failed: {e}")
        app.logger.info(f"event {event_id} marked completed by user {user_id}")
        return jsonify({
            "success": True,
            "data": {**body["data"], "attendance_failures": attendance_failures},
        }), 200

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"success": False, "error": "resource not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return jsonify({"success": False, "error": "method not allowed"}), 405

    @app.errorhandler(500)
    def internal_error(e):
        app.logger.error(f"internal server error: {e}")
        return jsonify({"success": False, "error": "internal server error"}), 500

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=5000)
