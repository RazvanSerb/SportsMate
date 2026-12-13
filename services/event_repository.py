from abc import ABC, abstractmethod

from data import events, feedback, friendships, participants, users


def read(result):
    response, status = result
    payload = response.get_json(silent=True)
    return status, payload if payload is not None else {}


class EventRepository(ABC):
    """Abstract data access for the event service (Repository pattern).

    Business logic only talks to this interface, so the data source can be
    replaced (e.g. with an in-memory repository) without touching the routes.
    Every method returns a (status, payload) pair.
    """

    @abstractmethod
    def get_event(self, event_id):
        pass

    @abstractmethod
    def get_event_by_code(self, code):
        pass

    @abstractmethod
    def list_events(self, params):
        pass

    @abstractmethod
    def create_event(self, payload):
        pass

    @abstractmethod
    def update_event(self, event_id, payload):
        pass

    @abstractmethod
    def list_participants(self, event_id):
        pass

    @abstractmethod
    def add_participant(self, event_id, payload):
        pass

    @abstractmethod
    def update_participant(self, event_id, user_id, payload):
        pass

    @abstractmethod
    def remove_participant(self, event_id, user_id):
        pass

    @abstractmethod
    def list_user_events(self, user_id):
        pass

    @abstractmethod
    def get_user(self, user_id):
        pass

    @abstractmethod
    def list_friendships(self, user_id):
        pass

    @abstractmethod
    def get_trust_score(self, user_id):
        pass


class DatabaseEventRepository(EventRepository):
    """Event repository backed by the data modules and the database."""

    def get_event(self, event_id):
        return read(events.get_event(event_id))

    def get_event_by_code(self, code):
        return read(events.get_event_by_code(code))

    def list_events(self, params):
        return read(events.list_events(
            sport=params.get("sport"),
            location=params.get("location"),
            visibility=params.get("visibility"),
            status=params.get("status"),
            from_time=params.get("from"),
            to_time=params.get("to"),
        ))

    def create_event(self, payload):
        return read(events.create_event(payload))

    def update_event(self, event_id, payload):
        return read(events.update_event(event_id, payload))

    def list_participants(self, event_id):
        return read(participants.list_participants(event_id))

    def add_participant(self, event_id, payload):
        return read(participants.add_participant(event_id, payload))

    def update_participant(self, event_id, user_id, payload):
        return read(participants.update_participant(event_id, user_id, payload))

    def remove_participant(self, event_id, user_id):
        return read(participants.remove_participant(event_id, user_id))

    def list_user_events(self, user_id):
        return read(participants.list_user_events(user_id))

    def get_user(self, user_id):
        return read(users.get_user(user_id))

    def list_friendships(self, user_id):
        return read(friendships.get_friendships(user_id))

    def get_trust_score(self, user_id):
        return read(feedback.get_trust_score(user_id))
