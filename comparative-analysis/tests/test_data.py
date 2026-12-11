import numpy as np
import pandas as pd
import pytest

from sportsmate_stats.data import (
    load_requests,
    load_runs,
    min_holm_p,
    prepare_runs,
    summarize_requests,
    validate_design,
)
from tests.synthetic import synthetic_requests, synthetic_runs


def test_prepare_runs_adds_design_columns():
    runs = prepare_runs(synthetic_runs())
    assert set(runs["architecture"]) == {"monolith", "microservices"}
    assert set(runs["patterns"]) == {"fără patterns", "cu patterns"}
    assert np.allclose(runs["error_rate"], runs["requests_failed"] / runs["requests_total"])


def test_throughput_is_computed_when_missing():
    runs = synthetic_runs().drop(columns="throughput_rps")
    runs = prepare_runs(runs)
    expected = (runs["requests_total"] - runs["requests_failed"]) / runs["duration_s"]
    assert np.allclose(runs["throughput_rps"], expected)


@pytest.mark.parametrize("change, message", [
    (lambda df: df.drop(columns="latency_p95_ms"), "lipsesc coloanele"),
    (lambda df: df.assign(variant="serverless"), "variante necunoscute"),
    (lambda df: pd.concat([df, df.head(1)]), "duplicate"),
    (lambda df: df.assign(latency_p99_ms=1.0), "p50 <= p95 <= p99"),
    (lambda df: df.assign(requests_failed=df["requests_total"] + 1), "requests_failed"),
    (lambda df: df.assign(duration_s=0), "pozitive"),
])
def test_invalid_runs_are_rejected(change, message):
    with pytest.raises(ValueError, match=message):
        prepare_runs(change(synthetic_runs()))


def test_validate_design_reports_small_and_incomplete_designs():
    runs = synthetic_runs(runs=3)
    runs = runs[~((runs["variant"] == "microservices") & (runs["scenario"] == "join-event"))]
    warnings = validate_design(prepare_runs(runs))
    assert any("lipsesc variantele microservices" in w for w in warnings)
    assert any("nu poate atinge" in w for w in warnings)


def test_min_holm_p():
    assert min_holm_p(3, 3) == pytest.approx(0.4)
    assert min_holm_p(10, 10) < 0.001


def test_summarize_requests_matches_numpy(tmp_path):
    requests = synthetic_requests()
    requests.to_csv(tmp_path / "requests.csv", index=False)
    loaded = load_requests(tmp_path)
    summary = summarize_requests(loaded)
    run = loaded[(loaded["variant"] == "monolith") & (loaded["run_id"] == 1)]
    row = summary[(summary["variant"] == "monolith") & (summary["run_id"] == 1)].iloc[0]
    ok = run.loc[run["success"], "latency_ms"]
    assert row["requests_total"] == 200
    assert row["requests_failed"] == 4
    assert row["latency_p95_ms"] == pytest.approx(np.percentile(ok, 95))
    assert row["duration_s"] == pytest.approx(19.9 + run["latency_ms"].iloc[-1] / 1000)


def test_warmup_removes_first_seconds(tmp_path):
    synthetic_requests().to_csv(tmp_path / "requests.csv", index=False)
    runs = load_runs(tmp_path, warmup_s=5.0)
    assert (runs["requests_total"] == 150).all()


def test_iso_timestamps_are_supported(tmp_path):
    requests = synthetic_requests()
    requests["timestamp"] = pd.to_datetime(requests["timestamp"], unit="s", utc=True).dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    requests.to_csv(tmp_path / "requests.csv", index=False)
    runs = load_runs(tmp_path)
    assert runs["duration_s"].between(19.9, 20.1).all()


def test_resources_are_merged(tmp_path):
    runs = synthetic_runs().drop(columns=["cpu_percent", "memory_mb"])
    runs.to_csv(tmp_path / "runs.csv", index=False)
    resources = runs[["variant", "scenario", "concurrency", "run_id"]].assign(cpu_percent=12.5, memory_mb=256.0)
    resources.to_csv(tmp_path / "resources.csv", index=False)
    loaded = load_runs(tmp_path)
    assert (loaded["cpu_percent"] == 12.5).all()


def test_missing_files_give_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="DATA_FORMAT.md"):
        load_runs(tmp_path)
