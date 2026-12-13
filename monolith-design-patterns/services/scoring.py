from abc import ABC, abstractmethod


class TrustScoreStrategy(ABC):
    """Algorithm used to compute a user's Trust Score (Strategy pattern).

    attendance is the attendance rate (0..1) and feedback the average feedback
    score (1..5); either one can be None when the user has no history yet.
    """

    def __init__(self, default_score, score_min, score_max):
        self.default_score = default_score
        self.score_min = score_min
        self.score_max = score_max

    @abstractmethod
    def compute(self, attendance, feedback):
        pass

    def _attendance_component(self, attendance):
        return self.score_min + (self.score_max - self.score_min) * attendance

    def _clamp(self, score):
        return max(self.score_min, min(self.score_max, round(score, 2)))


class WeightedTrustScoreStrategy(TrustScoreStrategy):
    """Weighted mix of attendance and feedback (the original algorithm)."""

    def __init__(self, default_score, score_min, score_max, attendance_weight, feedback_weight):
        super().__init__(default_score, score_min, score_max)
        self.attendance_weight = attendance_weight
        self.feedback_weight = feedback_weight

    def compute(self, attendance, feedback):
        if attendance is None and feedback is None:
            return self.default_score
        attendance_component = (
            self._attendance_component(attendance)
            if attendance is not None
            else self.default_score
        )
        feedback_component = feedback if feedback is not None else self.default_score
        score = self.attendance_weight * attendance_component + self.feedback_weight * feedback_component
        return self._clamp(score)


class AttendanceOnlyTrustScoreStrategy(TrustScoreStrategy):
    """Alternative algorithm: the score depends only on attendance."""

    def compute(self, attendance, feedback):
        if attendance is None:
            return self.default_score
        return self._clamp(self._attendance_component(attendance))


def create_strategy(name, default_score, score_min, score_max, attendance_weight, feedback_weight):
    if name == "attendance_only":
        return AttendanceOnlyTrustScoreStrategy(default_score, score_min, score_max)
    if name != "weighted":
        raise ValueError(f"unknown trust score strategy: {name}")
    return WeightedTrustScoreStrategy(default_score, score_min, score_max, attendance_weight, feedback_weight)
