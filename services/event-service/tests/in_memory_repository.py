from repository import EventRepository


class _FakeResp:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.content = b"x"

    def json(self):
        return self._payload


class InMemoryEventRepository(EventRepository):
    """Simulated repository: business rules are tested without the I/O Service or a database."""

    def __init__(self, events=None, participants=None, user_events=None, friendships=None):
        self.events = {e["id"]: dict(e) for e in (events or [])}
        self.participants = {}
        for p in participants or []:
            self.participants.setdefault(p["event_id"], {})[p["user_id"]] = dict(p)
        self.user_events = user_events or {}
        self.friendships = friendships or {}
        self.next_event_id = max(self.events, default=0) + 1

    def get_event(self, event_id):
        if event_id not in self.events:
            return _FakeResp(404, {"success": False, "error": "event not found"})
        return _FakeResp(200, {"success": True, "data": dict(self.events[event_id])})

    def get_event_by_code(self, code):
        for event in self.events.values():
            if event.get("private_code") == code:
                return _FakeResp(200, {"success": True, "data": dict(event)})
        return _FakeResp(404, {"success": False, "error": "event not found"})

    def list_events(self, params):
        return _FakeResp(200, {"success": True, "data": [dict(e) for e in self.events.values()]})

    def create_event(self, payload):
        event = {"id": self.next_event_id, **payload}
        self.events[event["id"]] = event
        self.next_event_id += 1
        return _FakeResp(201, {"success": True, "data": dict(event)})

    def update_event(self, event_id, payload):
        if event_id not in self.events:
            return _FakeResp(404, {"success": False, "error": "event not found"})
        self.events[event_id].update(payload)
        return _FakeResp(200, {"success": True, "data": dict(self.events[event_id])})

    def list_participants(self, event_id):
        if event_id not in self.events:
            return _FakeResp(404, {"success": False, "error": "event not found"})
        data = [dict(p) for p in self.participants.get(event_id, {}).values()]
        return _FakeResp(200, {"success": True, "data": data})

    def add_participant(self, event_id, payload):
        event_participants = self.participants.setdefault(event_id, {})
        existing = event_participants.get(payload["user_id"])
        if existing and existing["status"] not in ("rejected", "no_show"):
            return _FakeResp(409, {"success": False, "error": "user already joined this event"})
        participant = {"event_id": event_id, "role": "player", **payload}
        event_participants[payload["user_id"]] = participant
        return _FakeResp(201, {"success": True, "data": dict(participant)})

    def update_participant(self, event_id, user_id, payload):
        participant = self.participants.get(event_id, {}).get(user_id)
        if not participant:
            return _FakeResp(404, {"success": False, "error": "participant not found"})
        participant.update(payload)
        return _FakeResp(200, {"success": True, "data": dict(participant)})

    def remove_participant(self, event_id, user_id):
        if user_id not in self.participants.get(event_id, {}):
            return _FakeResp(404, {"success": False, "error": "participant not found"})
        del self.participants[event_id][user_id]
        return _FakeResp(200, {"success": True, "data": {"event_id": event_id, "user_id": user_id}})

    def list_user_events(self, user_id):
        return _FakeResp(200, {"success": True, "data": list(self.user_events.get(user_id, []))})

    def get_user(self, user_id):
        return _FakeResp(200, {"success": True, "data": {"id": user_id}})

    def list_friendships(self, user_id):
        return _FakeResp(200, {"success": True, "data": list(self.friendships.get(user_id, []))})
