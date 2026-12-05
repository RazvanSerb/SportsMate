from abc import ABC, abstractmethod

import requests


class EventRepository(ABC):
    """Abstract data access for the event service (Repository pattern).

    Business logic only talks to this interface, so the data source can be
    replaced (e.g. with an in-memory repository) without touching the routes.
    Every method returns a response object exposing status_code, content and json().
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


class HttpEventRepository(EventRepository):
    """Event repository backed by the I/O Service REST API."""

    def __init__(self, base_url, timeout):
        self.base_url = base_url
        self.timeout = timeout

    def _get(self, path, **kwargs):
        return requests.get(f"{self.base_url}{path}", timeout=self.timeout, **kwargs)

    def _post(self, path, **kwargs):
        return requests.post(f"{self.base_url}{path}", timeout=self.timeout, **kwargs)

    def _patch(self, path, **kwargs):
        return requests.patch(f"{self.base_url}{path}", timeout=self.timeout, **kwargs)

    def _put(self, path, **kwargs):
        return requests.put(f"{self.base_url}{path}", timeout=self.timeout, **kwargs)

    def _delete(self, path, **kwargs):
        return requests.delete(f"{self.base_url}{path}", timeout=self.timeout, **kwargs)

    def get_event(self, event_id):
        return self._get(f"/events/{event_id}")

    def get_event_by_code(self, code):
        return self._get(f"/events/by-code/{code}")

    def list_events(self, params):
        return self._get("/events", params=params)

    def create_event(self, payload):
        return self._post("/events", json=payload)

    def update_event(self, event_id, payload):
        return self._put(f"/events/{event_id}", json=payload)

    def list_participants(self, event_id):
        return self._get(f"/events/{event_id}/participants")

    def add_participant(self, event_id, payload):
        return self._post(f"/events/{event_id}/participants", json=payload)

    def update_participant(self, event_id, user_id, payload):
        return self._patch(f"/events/{event_id}/participants/{user_id}", json=payload)

    def remove_participant(self, event_id, user_id):
        return self._delete(f"/events/{event_id}/participants/{user_id}")

    def list_user_events(self, user_id):
        return self._get(f"/users/{user_id}/events")

    def get_user(self, user_id):
        return self._get(f"/users/{user_id}")

    def list_friendships(self, user_id):
        return self._get(f"/friendships/{user_id}")
