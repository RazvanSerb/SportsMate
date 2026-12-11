import numpy as np
import pandas as pd
import pytest
from scipy import stats as scipy_stats

from sportsmate_stats import stats
from sportsmate_stats.config import VARIANTS
from sportsmate_stats.data import prepare_runs
from tests.synthetic import synthetic_runs


def test_holm_matches_hand_calculation():
    adjusted = stats.holm([0.01, 0.04, 0.03, 0.005])
    assert np.allclose(adjusted, [0.03, 0.06, 0.06, 0.02])


def test_holm_ignores_missing_values():
    adjusted = stats.holm([0.01, np.nan, 0.04])
    assert np.isnan(adjusted[1])
    assert np.allclose(adjusted[[0, 2]], [0.02, 0.04])


def test_cliffs_delta_matches_definition():
    rng = np.random.default_rng(1)
    a, b = rng.normal(0, 1, 9), rng.normal(0.5, 1, 11)
    brute = np.mean(np.sign(np.subtract.outer(b, a)))
    assert stats.compare(a, b)["cliffs_delta"] == pytest.approx(brute)


def test_compare_reports_relative_change_of_medians():
    a = np.array([10.0, 11, 12, 13, 14])
    b = np.array([15.0, 16, 18, 19, 20])
    result = stats.compare(a, b)
    assert result["estimate"] == pytest.approx(50.0)
    assert result["ci_low"] <= result["estimate"] <= result["ci_high"]
    assert result["cliffs_delta"] == 1.0
    assert result["p"] == pytest.approx(scipy_stats.mannwhitneyu(b, a).pvalue)


def test_compare_with_identical_values():
    result = stats.compare(np.zeros(5), np.zeros(5), relative=False)
    assert result["p"] == 1.0
    assert result["cliffs_delta"] == 0.0
    assert result["estimate"] == 0.0


def test_mann_whitney_with_holm_controls_familywise_error():
    rng = np.random.default_rng(7)
    rejections = 0
    simulations = 300
    for _ in range(simulations):
        p = [stats.compare(rng.lognormal(0, 0.3, 10), rng.lognormal(0, 0.3, 10))["p"] for _ in range(4)]
        rejections += (stats.holm(p) < 0.05).any()
    assert rejections / simulations <= 0.07


def balanced_cell(effect_a, effect_b, effect_ab, n=10, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for variant, (architecture, patterns) in VARIANTS.items():
        a = 1 if architecture == "microservices" else -1
        b = 1 if patterns == "cu patterns" else -1
        for value in 100 + effect_a * a + effect_b * b + effect_ab * a * b + rng.normal(0, 1, n):
            rows.append({"architecture": architecture, "patterns": patterns, "value": value})
    return pd.DataFrame(rows)


def test_linear_anova_matches_classical_balanced_formulas():
    cell = balanced_cell(2, 0.5, 0.3)
    a, b = stats.effect_codes(cell)
    rows, _ = stats.linear_anova(cell["value"].to_numpy(), a, b)
    grand = cell["value"].mean()
    n = len(cell)
    ss_a = n * ((cell.groupby("architecture")["value"].mean() - grand) ** 2).mean()
    cells = cell.groupby(["architecture", "patterns"])["value"]
    ss_error = ((cell["value"] - cells.transform("mean")) ** 2).sum()
    assert rows[0]["F"] == pytest.approx(ss_a / (ss_error / (n - 4)))


@pytest.mark.parametrize("effects, expected", [
    ((3, 0, 0), {"arhitectură": True, "design patterns": False, "interacțiune": False}),
    ((0, 3, 0), {"arhitectură": False, "design patterns": True, "interacțiune": False}),
    ((0, 0, 3), {"arhitectură": False, "design patterns": False, "interacțiune": True}),
])
def test_aligned_rank_anova_isolates_each_effect(effects, expected):
    rows = stats.aligned_rank_anova(balanced_cell(*effects, seed=3), "value")
    significant = {row["term"]: row["p"] < 0.05 for row in rows}
    assert significant == expected


def test_log_anova_estimates_multiplicative_architecture_effect():
    runs = prepare_runs(synthetic_runs({"microservices": 1.5, "microservices-design-patterns": 1.5}, noise=0.01))
    cell = runs[(runs["scenario"] == "list-events") & (runs["concurrency"] == 10)]
    rows = stats.log_anova(cell, "latency_p95_ms")
    assert rows[0]["ratio"] == pytest.approx(1.5, rel=0.02)


def test_analyze_detects_architecture_effect_and_not_absent_pattern_effect():
    runs = prepare_runs(synthetic_runs({"microservices": 1.4, "microservices-design-patterns": 1.4}, noise=0.05))
    results = stats.analyze(runs, ["latency_p95_ms"])
    contrasts = results["contrasts"]
    architecture = contrasts[contrasts["contrast"].str.startswith("Arhitectură")]
    assert (architecture["direction"] == "mai slabă").all()
    assert results["overall"].query("contrast == 'Arhitectură (fără patterns)'")["typical_change"].iloc[0] == pytest.approx(40, abs=5)


def test_analyze_handles_incomplete_design():
    runs = prepare_runs(synthetic_runs().query("variant != 'microservices-design-patterns'"))
    results = stats.analyze(runs, ["latency_p95_ms"])
    assert results["factorial"].empty
    assert set(results["contrasts"]["contrast"]) == {"Arhitectură (fără patterns)", "Design patterns (monolit)"}


def test_constant_error_rate_does_not_break_analysis():
    runs = synthetic_runs()
    runs["requests_failed"] = 0
    results = stats.analyze(prepare_runs(runs), ["error_rate"])
    assert (results["contrasts"]["p"] == 1.0).all()
    assert (results["omnibus"]["p"] == 1.0).all()
