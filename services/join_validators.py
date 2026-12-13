from abc import ABC, abstractmethod

from states import event_state


class JoinValidator(ABC):
    """A link in the event join validation chain (Chain of Responsibility pattern).

    Each link checks one rule and either rejects the request with
    (error message, http status) or delegates it to the next link.
    """

    def __init__(self):
        self._next = None

    def set_next(self, validator):
        self._next = validator
        return validator

    def validate(self, event, user_id):
        error = self.check(event, user_id)
        if error:
            return error
        if self._next:
            return self._next.validate(event, user_id)
        return None

    @abstractmethod
    def check(self, event, user_id):
        pass


class PublicEventValidator(JoinValidator):
    def check(self, event, user_id):
        if event.get("visibility") == "private":
            return "private events can only be joined with their code", 403
        return None


class PrivateEventValidator(JoinValidator):
    def check(self, event, user_id):
        if event.get("visibility") != "private":
            return "event is not private", 400
        return None


class EventOpenValidator(JoinValidator):
    def check(self, event, user_id):
        if not event_state(event.get("status")).accepts_participants:
            return "event is not open for joining", 409
        return None


class NotOwnerValidator(JoinValidator):
    def check(self, event, user_id):
        if event["owner_id"] == user_id:
            return "owner cannot join their own event", 409
        return None


class NoOverlapValidator(JoinValidator):
    def __init__(self, has_overlap):
        super().__init__()
        self._has_overlap = has_overlap

    def check(self, event, user_id):
        if self._has_overlap(user_id, event):
            return "user already has an overlapping event", 409
        return None


def build_join_chain(*validators):
    for current, nxt in zip(validators, validators[1:]):
        current.set_next(nxt)
    return validators[0]
