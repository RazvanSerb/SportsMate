import pytest

import app as app_module
from scoring import (
    WeightedTrustScoreStrategy,
    AttendanceOnlyTrustScoreStrategy,
    create_strategy,
)
from tests.in_memory_repository import InMemoryTrustRepository


def _weighted():
    return WeightedTrustScoreStrategy(5.0, 1.0, 5.0, 0.4, 0.6)


def _client(repo, monkeypatch, strategy=None):
    if strategy:
        monkeypatch.setenv("TRUST_SCORING_STRATEGY", strategy)
    a = app_module.create_app(repository=repo)
    a.config["TESTING"] = True
    return a.test_client()


def _history():
    # user 2: attended 1 of 2 completed events, average feedback 3
    return InMemoryTrustRepository(
        user_events={2: [
            {"id": 1, "status": "completed", "membership": "attended"},
            {"id": 2, "status": "completed", "membership": "no_show"},
            {"id": 3, "status": "open", "membership": "confirmed"},
        ]},
        feedback={2: [{"score": 2}, {"score": 4}]},
        participants={5: [{"user_id": 2, "status": "attended"}]},
    )


# Strategy


def test_weighted_strategy_without_history_returns_default():
    assert _weighted().compute(None, None) == 5.0


def test_weighted_strategy_mixes_attendance_and_feedback():
    # attendance 0.5 -> 3.0; 0.4 * 3.0 + 0.6 * 3.0 = 3.0
    assert _weighted().compute(0.5, 3.0) == 3.0
    # attendance 1.0 -> 5.0; 0.4 * 5.0 + 0.6 * 1.0 = 2.6
    assert _weighted().compute(1.0, 1.0) == 2.6
    # missing feedback uses the default score
    assert _weighted().compute(0.0, None) == 3.4


def test_attendance_only_strategy_ignores_feedback():
    strategy = AttendanceOnlyTrustScoreStrategy(5.0, 1.0, 5.0)
    assert strategy.compute(None, 1.0) == 5.0
    assert strategy.compute(0.5, 1.0) == 3.0
    assert strategy.compute(1.0, 1.0) == 5.0


def test_strategy_selected_by_configuration():
    assert isinstance(create_strategy("weighted", 5.0, 1.0, 5.0, 0.4, 0.6), WeightedTrustScoreStrategy)
    assert isinstance(create_strategy("attendance_only", 5.0, 1.0, 5.0, 0.4, 0.6), AttendanceOnlyTrustScoreStrategy)
    with pytest.raises(ValueError):
        create_strategy("unknown", 5.0, 1.0, 5.0, 0.4, 0.6)


def test_recalculate_uses_weighted_strategy_by_default(monkeypatch):
    monkeypatch.delenv("TRUST_SCORING_STRATEGY", raising=False)
    repo = _history()
    resp = _client(repo, monkeypatch).post("/trust-scores/2/recalculate")
    assert resp.status_code == 200
    # attendance 0.5 -> 3.0, feedback 3.0
    assert resp.get_json()["data"]["score"] == 3.0
    assert repo.scores[2] == 3.0


def test_recalculate_uses_configured_strategy(monkeypatch):
    repo = _history()
    repo.feedback[2] = [{"score": 5}]
    resp = _client(repo, monkeypatch, strategy="attendance_only").post("/trust-scores/2/recalculate")
    assert resp.status_code == 200
    assert resp.get_json()["data"]["score"] == 3.0
    assert resp.get_json()["data"]["level"] == "high"


# Repository


def test_get_trust_score_from_repository(monkeypatch):
    repo = InMemoryTrustRepository(scores={2: 2.5})
    resp = _client(repo, monkeypatch).get("/trust-scores/2")
    assert resp.status_code == 200
    assert resp.get_json()["data"]["score"] == 2.5
    assert resp.get_json()["data"]["level"] == "low"
    assert _client(repo, monkeypatch).get("/trust-scores/9").status_code == 404


def test_feedback_is_stored_and_score_recalculated(monkeypatch, auth_headers):
    repo = _history()
    resp = _client(repo, monkeypatch).post(
        "/trust-scores/feedback",
        json={"reviewee_id": 2, "event_id": 5, "score": 5},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    assert repo.feedback[2][-1]["reviewer_id"] == 1
    assert 2 in repo.scores
