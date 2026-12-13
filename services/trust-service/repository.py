from abc import ABC, abstractmethod

import requests


class TrustRepository(ABC):
    """Abstract data access for the trust service (Repository pattern).

    Business logic only talks to this interface, so the data source can be
    replaced (e.g. with an in-memory repository) without touching the routes.
    Every method returns a response object exposing status_code, content and json().
    """

    @abstractmethod
    def list_user_events(self, user_id, role):
        pass

    @abstractmethod
    def list_feedback(self, user_id):
        pass

    @abstractmethod
    def list_given_feedback(self, reviewer_id, params):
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


class HttpTrustRepository(TrustRepository):
    """Trust repository backed by the I/O Service REST API."""

    def __init__(self, base_url, timeout):
        self.base_url = base_url
        self.timeout = timeout

    def _get(self, path, **kwargs):
        return requests.get(f"{self.base_url}{path}", timeout=self.timeout, **kwargs)

    def _post(self, path, **kwargs):
        return requests.post(f"{self.base_url}{path}", timeout=self.timeout, **kwargs)

    def _put(self, path, **kwargs):
        return requests.put(f"{self.base_url}{path}", timeout=self.timeout, **kwargs)

    def list_user_events(self, user_id, role):
        return self._get(f"/users/{user_id}/events", params={"role": role})

    def list_feedback(self, user_id):
        return self._get(f"/feedback/{user_id}")

    def list_given_feedback(self, reviewer_id, params):
        return self._get(f"/feedback/by-reviewer/{reviewer_id}", params=params)

    def create_feedback(self, payload):
        return self._post("/feedback", json=payload)

    def get_trust_score(self, user_id):
        return self._get(f"/trust-scores/{user_id}")

    def save_trust_score(self, user_id, score):
        return self._put(f"/trust-scores/{user_id}", json={"score": score})

    def list_participants(self, event_id):
        return self._get(f"/events/{event_id}/participants")
