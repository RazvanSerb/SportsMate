class EventState:
    """Base state of an event (State pattern).

    Each status is a class that declares the transitions it allows, so status
    rules live in one place instead of being checked across the routes.
    """

    name = None
    allowed_transitions = ()
    accepts_participants = False

    def can_transition_to(self, new_status):
        return new_status in self.allowed_transitions


class OpenEventState(EventState):
    name = "open"
    allowed_transitions = ("in_progress", "completed")
    accepts_participants = True


class InProgressEventState(EventState):
    name = "in_progress"
    allowed_transitions = ("completed",)


class CompletedEventState(EventState):
    name = "completed"


EVENT_STATES = {s.name: s() for s in (OpenEventState, InProgressEventState, CompletedEventState)}


def event_state(status):
    return EVENT_STATES.get(status, EventState())


class ParticipantState:
    """Base state of an event participant (State pattern)."""

    name = None
    allowed_transitions = ()

    def can_transition_to(self, new_status):
        return new_status in self.allowed_transitions


class PendingParticipantState(ParticipantState):
    name = "pending"
    allowed_transitions = ("confirmed", "rejected")


class ConfirmedParticipantState(ParticipantState):
    name = "confirmed"
    allowed_transitions = ("attended", "no_show")


class RejectedParticipantState(ParticipantState):
    name = "rejected"


class AttendedParticipantState(ParticipantState):
    name = "attended"
    allowed_transitions = ("attended", "no_show")


class NoShowParticipantState(ParticipantState):
    name = "no_show"
    allowed_transitions = ("attended", "no_show")


PARTICIPANT_STATES = {
    s.name: s()
    for s in (
        PendingParticipantState,
        ConfirmedParticipantState,
        RejectedParticipantState,
        AttendedParticipantState,
        NoShowParticipantState,
    )
}


def participant_state(status):
    return PARTICIPANT_STATES.get(status, ParticipantState())
