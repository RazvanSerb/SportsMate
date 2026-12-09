from repository import TrustRepository


class _FakeResp:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.content = b"x"

    def json(self):
        return self._payload


class InMemoryTrustRepository(TrustRepository):
    """Simulated repository: business rules are tested without the I/O Service or a database."""

    def __init__(self, user_events=None, feedback=None, participants=None, scores=None):
        self.user_events = user_events or {}
        self.feedback = feedback or {}
        self.participants = participants or {}
        self.scores = scores or {}

    def list_user_events(self, user_id, role):
        return _FakeResp(200, {"success": True, "data": list(self.user_events.get(user_id, []))})

    def list_feedback(self, user_id):
        return _FakeResp(200, {"success": True, "data": list(self.feedback.get(user_id, []))})

    def list_given_feedback(self, reviewer_id, params):
        given = [f for items in self.feedback.values() for f in items if f.get("reviewer_id") == reviewer_id]
        return _FakeResp(200, {"success": True, "data": given})

    def create_feedback(self, payload):
        self.feedback.setdefault(payload["reviewee_id"], []).append(dict(payload))
        return _FakeResp(201, {"success": True, "data": dict(payload)})

    def get_trust_score(self, user_id):
        if user_id not in self.scores:
            return _FakeResp(404, {"success": False, "error": "user not found"})
        return _FakeResp(200, {"success": True, "data": {"score": self.scores[user_id], "updated_at": "now"}})

    def save_trust_score(self, user_id, score):
        self.scores[user_id] = score
        return _FakeResp(200, {"success": True, "data": {"score": score, "updated_at": "now"}})

    def list_participants(self, event_id):
        if event_id not in self.participants:
            return _FakeResp(404, {"success": False, "error": "event not found"})
        return _FakeResp(200, {"success": True, "data": list(self.participants[event_id])})
