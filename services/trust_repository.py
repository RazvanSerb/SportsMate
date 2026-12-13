from abc import ABC, abstractmethod

from data import feedback, participants


def read(result):
    response, status = result
    payload = response.get_json(silent=True)
    return status, payload if payload is not None else {}


class TrustRepository(ABC):
    """Abstract data access for the trust service (Repository pattern).

    Business logic only talks to this interface, so the data source can be
    replaced (e.g. with an in-memory repository) without touching the routes.
    Every method returns a (status, payload) pair.
    """

    @abstractmethod
    def list_user_events(self, user_id, role):
        pass

    @abstractmethod
    def list_feedback(self, user_id):
        pass

    @abstractmethod
    def list_given_feedback(self, reviewer_id, event_id):
        pass

    @abstractmethod
    def create_feedback(self, payload):
        pass

    @abstractmethod
    def get_trust_score(self, user_id):
        pass

    @abstractmethod
    def save_trust_score(self, user_id, score):
        pass

    @abstractmethod
    def list_participants(self, event_id):
        pass


class DatabaseTrustRepository(TrustRepository):
    """Trust repository backed by the data modules and the database."""

    def list_user_events(self, user_id, role):
        return read(participants.list_user_events(user_id, role=role))

    def list_feedback(self, user_id):
        return read(feedback.get_feedback(user_id))

    def list_given_feedback(self, reviewer_id, event_id):
        return read(feedback.get_feedback_by_reviewer(reviewer_id, event_id=event_id))

    def create_feedback(self, payload):
        return read(feedback.create_feedback(payload))

    def get_trust_score(self, user_id):
        return read(feedback.get_trust_score(user_id))

    def save_trust_score(self, user_id, score):
        return read(feedback.update_trust_score(user_id, {"score": score}))

    def list_participants(self, event_id):
        return read(participants.list_participants(event_id))
