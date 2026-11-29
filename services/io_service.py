import re

from flask import current_app


class IoError(Exception):
    """Kept so the old "service unreachable" branches still parse.

    The in-process calls do not raise it. A database failure surfaces as
    a normal server error instead.
    """


class IoResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.content = b"{}" if payload is not None else b""

    def json(self):
        return self._payload


def _call(view, *args, method="GET", json_body=None, params=None):
    with current_app.test_request_context(
        "/_io",
        method=method,
        json=json_body,
        query_string=params or None,
    ):
        result = view(*args)
        if isinstance(result, tuple):
            response, status = result[0], result[1]
        else:
            response, status = result, 200
        payload = response.get_json(silent=True)
    return IoResponse(status, payload)


def _routes():
    from blueprints import events, feedback, friendships, messages, participants, users

    return [
        ("POST", re.compile(r"^/users$"), users.create_user, []),
        ("GET", re.compile(r"^/users/by-username/(?P<username>[^/]+)$"), users.get_user_by_username, ["username"]),
        ("GET", re.compile(r"^/users/(?P<user_id>\d+)$"), users.get_user, ["user_id"]),
        ("PUT", re.compile(r"^/users/(?P<user_id>\d+)$"), users.update_user, ["user_id"]),
        ("DELETE", re.compile(r"^/users/(?P<user_id>\d+)$"), users.delete_user, ["user_id"]),
        ("GET", re.compile(r"^/users/(?P<user_id>\d+)/events$"), participants.list_user_events, ["user_id"]),
        ("POST", re.compile(r"^/events$"), events.create_event, []),
        ("GET", re.compile(r"^/events$"), events.list_events, []),
        ("GET", re.compile(r"^/events/by-code/(?P<code>[^/]+)$"), events.get_event_by_code, ["code"]),
        ("GET", re.compile(r"^/events/(?P<event_id>\d+)$"), events.get_event, ["event_id"]),
        ("PUT", re.compile(r"^/events/(?P<event_id>\d+)$"), events.update_event, ["event_id"]),
        ("DELETE", re.compile(r"^/events/(?P<event_id>\d+)$"), events.delete_event, ["event_id"]),
        ("POST", re.compile(r"^/events/(?P<event_id>\d+)/participants$"), participants.add_participant, ["event_id"]),
        ("GET", re.compile(r"^/events/(?P<event_id>\d+)/participants$"), participants.list_participants, ["event_id"]),
        ("PATCH", re.compile(r"^/events/(?P<event_id>\d+)/participants/(?P<user_id>\d+)$"), participants.update_participant, ["event_id", "user_id"]),
        ("DELETE", re.compile(r"^/events/(?P<event_id>\d+)/participants/(?P<user_id>\d+)$"), participants.remove_participant, ["event_id", "user_id"]),
        ("POST", re.compile(r"^/friendships$"), friendships.create_friendship, []),
        ("GET", re.compile(r"^/friendships/(?P<user_id>\d+)$"), friendships.get_friendships, ["user_id"]),
        ("PATCH", re.compile(r"^/friendships/(?P<friendship_id>\d+)$"), friendships.update_friendship, ["friendship_id"]),
        ("DELETE", re.compile(r"^/friendships/(?P<friendship_id>\d+)$"), friendships.delete_friendship, ["friendship_id"]),
        ("POST", re.compile(r"^/messages$"), messages.create_message, []),
        ("GET", re.compile(r"^/messages$"), messages.list_messages, []),
        ("POST", re.compile(r"^/feedback$"), feedback.create_feedback, []),
        ("GET", re.compile(r"^/feedback/(?P<user_id>\d+)$"), feedback.get_feedback, ["user_id"]),
        ("GET", re.compile(r"^/trust-scores/(?P<user_id>\d+)$"), feedback.get_trust_score, ["user_id"]),
        ("PUT", re.compile(r"^/trust-scores/(?P<user_id>\d+)$"), feedback.update_trust_score, ["user_id"]),
    ]


def _dispatch(method, path, json_body=None, params=None):
    path = path.split("?", 1)[0]
    for route_method, pattern, view, keys in _routes():
        if route_method != method:
            continue
        match = pattern.match(path)
        if not match:
            continue
        args = []
        for key in keys:
            value = match.group(key)
            if key not in ("username", "code"):
                value = int(value)
            args.append(value)
        return _call(view, *args, method=method, json_body=json_body, params=params)
    return IoResponse(404, {"success": False, "error": "resource not found"})


def io_get(path, params=None, **kwargs):
    return _dispatch("GET", path, params=params)


def io_post(path, json=None, **kwargs):
    return _dispatch("POST", path, json_body=json)


def io_put(path, json=None, **kwargs):
    return _dispatch("PUT", path, json_body=json)


def io_patch(path, json=None, **kwargs):
    return _dispatch("PATCH", path, json_body=json)


def io_delete(path, **kwargs):
    return _dispatch("DELETE", path)
