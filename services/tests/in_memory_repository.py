from event_repository import EventRepository
from trust_repository import TrustRepository


class InMemoryEventRepository(EventRepository):
    """Simulated repository: business rules are tested without a database."""

    def __init__(self, events=None, participants=None, user_events=None, friendships=None, scores=None):
        self.events = {e["id"]: dict(e) for e in (events or [])}
        self.participants = {}
        for p in participants or []:
            self.participants.setdefault(p["event_id"], {})[p["user_id"]] = dict(p)
        self.user_events = user_events or {}
        self.friendships = friendships or {}
        self.scores = scores or {}
        self.trust_down = False
        self.trust_calls = 0
        self.next_event_id = max(self.events, default=0) + 1

    def get_event(self, event_id):
        if event_id not in self.events:
            return 404, {"success": False, "error": "event not found"}
        return 200, {"success": True, "data": dict(self.events[event_id])}

    def get_event_by_code(self, code):
        for event in self.events.values():
            if event.get("private_code") == code:
                return 200, {"success": True, "data": dict(event)}
        return 404, {"success": False, "error": "event not found"}

    def list_events(self, params):
        return 200, {"success": True, "data": [dict(e) for e in self.events.values()]}

    def create_event(self, payload):
        event = {"id": self.next_event_id, **payload}
        self.events[event["id"]] = event
        self.next_event_id += 1
        return 201, {"success": True, "data": dict(event)}

    def update_event(self, event_id, payload):
        if event_id not in self.events:
            return 404, {"success": False, "error": "event not found"}
        self.events[event_id].update(payload)
        return 200, {"success": True, "data": dict(self.events[event_id])}

    def list_participants(self, event_id):
        if event_id not in self.events:
            return 404, {"success": False, "error": "event not found"}
        data = [dict(p) for p in self.participants.get(event_id, {}).values()]
        return 200, {"success": True, "data": data}

    def add_participant(self, event_id, payload):
        event_participants = self.participants.setdefault(event_id, {})
        existing = event_participants.get(payload["user_id"])
        if existing and existing["status"] not in ("rejected", "no_show"):
            return 409, {"success": False, "error": "user already joined this event"}
        participant = {"event_id": event_id, "role": "player", **payload}
        event_participants[payload["user_id"]] = participant
        return 201, {"success": True, "data": dict(participant)}

    def update_participant(self, event_id, user_id, payload):
        participant = self.participants.get(event_id, {}).get(user_id)
        if not participant:
            return 404, {"success": False, "error": "participant not found"}
        participant.update(payload)
        return 200, {"success": True, "data": dict(participant)}

    def remove_participant(self, event_id, user_id):
        if user_id not in self.participants.get(event_id, {}):
            return 404, {"success": False, "error": "participant not found"}
        del self.participants[event_id][user_id]
        return 200, {"success": True, "data": {"event_id": event_id, "user_id": user_id}}

    def list_user_events(self, user_id):
        return 200, {"success": True, "data": list(self.user_events.get(user_id, []))}

    def get_user(self, user_id):
        return 200, {"success": True, "data": {"id": user_id}}

    def list_friendships(self, user_id):
        return 200, {"success": True, "data": list(self.friendships.get(user_id, []))}

    def get_trust_score(self, user_id):
        self.trust_calls += 1
        if self.trust_down:
            raise ValueError("trust score unavailable")
        return 200, {"success": True, "data": {"user_id": user_id, "score": self.scores.get(user_id, 5.0)}}


class InMemoryTrustRepository(TrustRepository):
    """Simulated repository: business rules are tested without a database."""

    def __init__(self, user_events=None, feedback=None, participants=None, scores=None):
        self.user_events = user_events or {}
        self.feedback = feedback or {}
        self.participants = participants or {}
        self.scores = scores or {}

    def list_user_events(self, user_id, role):
        return 200, {"success": True, "data": list(self.user_events.get(user_id, []))}

    def list_feedback(self, user_id):
        return 200, {"success": True, "data": list(self.feedback.get(user_id, []))}

    def list_given_feedback(self, reviewer_id, event_id):
        given = [f for items in self.feedback.values() for f in items if f.get("reviewer_id") == reviewer_id]
        return 200, {"success": True, "data": given}

    def create_feedback(self, payload):
        self.feedback.setdefault(payload["reviewee_id"], []).append(dict(payload))
        return 201, {"success": True, "data": dict(payload)}

    def get_trust_score(self, user_id):
        if user_id not in self.scores:
            return 404, {"success": False, "error": "user not found"}
        return 200, {"success": True, "data": {"score": self.scores[user_id], "updated_at": "now"}}

    def save_trust_score(self, user_id, score):
        self.scores[user_id] = score
        return 200, {"success": True, "data": {"score": score, "updated_at": "now"}}

    def list_participants(self, event_id):
        if event_id not in self.participants:
            return 404, {"success": False, "error": "event not found"}
        return 200, {"success": True, "data": list(self.participants[event_id])}
