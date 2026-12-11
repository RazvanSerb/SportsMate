from math import comb
from pathlib import Path

import numpy as np
import pandas as pd

from .config import ALPHA, CONTRASTS, MIN_RUNS_RECOMMENDED, VARIANT_ORDER, VARIANTS

KEYS = ["variant", "scenario", "concurrency", "run_id"]
RUN_REQUIRED = KEYS + [
    "duration_s",
    "requests_total",
    "requests_failed",
    "latency_p50_ms",
    "latency_p95_ms",
    "latency_p99_ms",
]
RUN_OPTIONAL = ["latency_mean_ms", "throughput_rps", "cpu_percent", "memory_mb"]
REQUEST_REQUIRED = KEYS + ["timestamp", "latency_ms", "success"]
RESOURCE_COLUMNS = KEYS + ["cpu_percent", "memory_mb"]


def load_runs(data_dir, warmup_s=0.0):
    data_dir = Path(data_dir)
    runs_path = data_dir / "runs.csv"
    requests_path = data_dir / "requests.csv"
    if runs_path.exists():
        runs = pd.read_csv(runs_path)
    elif requests_path.exists():
        runs = summarize_requests(load_requests(data_dir, warmup_s))
    else:
        raise FileNotFoundError(
            f"Nu există {runs_path} sau {requests_path}. "
            "Formatul așteptat este descris în DATA_FORMAT.md."
        )
    resources_path = data_dir / "resources.csv"
    if resources_path.exists():
        resources = pd.read_csv(resources_path)
        check_columns(resources, KEYS, "resources.csv")
        runs = runs.drop(columns=["cpu_percent", "memory_mb"], errors="ignore")
        runs = runs.merge(resources[[c for c in RESOURCE_COLUMNS if c in resources]], on=KEYS, how="left")
    return prepare_runs(runs)


def load_requests(data_dir, warmup_s=0.0):
    path = Path(data_dir) / "requests.csv"
    if not path.exists():
        return None
    requests = pd.read_csv(path)
    check_columns(requests, REQUEST_REQUIRED, "requests.csv")
    check_variants(requests)
    requests["success"] = parse_bool(requests["success"])
    requests["timestamp"] = parse_timestamp(requests["timestamp"])
    if (requests["latency_ms"] < 0).any():
        raise ValueError("requests.csv: latency_ms conține valori negative")
    run_start = requests.groupby(KEYS)["timestamp"].transform("min")
    return requests[requests["timestamp"] >= run_start + warmup_s].reset_index(drop=True)


def summarize_requests(requests):
    rows = []
    for key, run in requests.groupby(KEYS, sort=False):
        ok = run.loc[run["success"], "latency_ms"].to_numpy()
        finish = (run["timestamp"] + run["latency_ms"] / 1000).max()
        duration = finish - run["timestamp"].min()
        row = dict(zip(KEYS, key))
        row.update(
            duration_s=duration,
            requests_total=len(run),
            requests_failed=int((~run["success"]).sum()),
            latency_mean_ms=ok.mean() if len(ok) else np.nan,
            latency_p50_ms=np.percentile(ok, 50) if len(ok) else np.nan,
            latency_p95_ms=np.percentile(ok, 95) if len(ok) else np.nan,
            latency_p99_ms=np.percentile(ok, 99) if len(ok) else np.nan,
        )
        rows.append(row)
    return pd.DataFrame(rows)


def prepare_runs(runs):
    runs = runs.copy()
    check_columns(runs, RUN_REQUIRED, "runs.csv")
    check_variants(runs)

    missing = runs[RUN_REQUIRED].isna().any(axis=1)
    if missing.any():
        raise ValueError(f"runs.csv: {missing.sum()} rânduri au valori lipsă în coloanele obligatorii")
    duplicated = runs.duplicated(KEYS)
    if duplicated.any():
        raise ValueError(f"runs.csv: {duplicated.sum()} rulări duplicate (aceeași cheie {KEYS})")
    numeric = [c for c in RUN_REQUIRED + RUN_OPTIONAL if c in runs and c not in ("variant", "scenario", "run_id")]
    if (runs[numeric] < 0).any().any():
        raise ValueError("runs.csv: există valori numerice negative")
    if (runs["duration_s"] <= 0).any() or (runs["requests_total"] <= 0).any():
        raise ValueError("runs.csv: duration_s și requests_total trebuie să fie pozitive")
    if (runs["requests_failed"] > runs["requests_total"]).any():
        raise ValueError("runs.csv: requests_failed nu poate depăși requests_total")
    if ((runs["latency_p50_ms"] > runs["latency_p95_ms"]) | (runs["latency_p95_ms"] > runs["latency_p99_ms"])).any():
        raise ValueError("runs.csv: percentilele trebuie să respecte p50 <= p95 <= p99")

    runs["scenario"] = runs["scenario"].astype(str)
    runs["run_id"] = runs["run_id"].astype(str)
    runs["concurrency"] = runs["concurrency"].astype(int)
    runs["architecture"] = runs["variant"].map(lambda v: VARIANTS[v][0])
    runs["patterns"] = runs["variant"].map(lambda v: VARIANTS[v][1])
    runs["error_rate"] = runs["requests_failed"] / runs["requests_total"]
    if "throughput_rps" not in runs:
        runs["throughput_rps"] = (runs["requests_total"] - runs["requests_failed"]) / runs["duration_s"]
    runs["variant"] = pd.Categorical(runs["variant"], categories=VARIANT_ORDER, ordered=True)
    return runs.sort_values(["scenario", "concurrency", "variant", "run_id"]).reset_index(drop=True)


def validate_design(runs):
    warnings = []
    counts = runs.groupby(["scenario", "concurrency", "variant"], observed=False).size().unstack("variant")
    for (scenario, concurrency), row in counts.iterrows():
        cell = f"{scenario} / {concurrency} utilizatori"
        absent = [v for v in VARIANT_ORDER if row.get(v, 0) == 0]
        if absent:
            warnings.append(f"{cell}: lipsesc variantele {', '.join(absent)}; comparațiile lor sunt omise")
        present = row[row > 0]
        if present.empty:
            continue
        if present.min() < MIN_RUNS_RECOMMENDED:
            warnings.append(
                f"{cell}: doar {int(present.min())} rulări pentru cel puțin o variantă "
                f"(recomandat >= {MIN_RUNS_RECOMMENDED})"
            )
        if present.nunique() > 1:
            warnings.append(f"{cell}: design neechilibrat ({dict(present.astype(int))})")
        smallest = int(present.min())
        if smallest > 0 and min_holm_p(smallest, smallest) > ALPHA:
            warnings.append(
                f"{cell}: cu {smallest} rulări per variantă, testul Mann–Whitney corectat Holm "
                f"nu poate atinge p < {ALPHA} (p minim posibil = {min_holm_p(smallest, smallest):.3f})"
            )
    high_errors = runs[runs["error_rate"] > 0.05]
    if not high_errors.empty:
        warnings.append(
            f"{len(high_errors)} rulări au rata de erori > 5%; latențele acestora "
            "descriu doar cererile reușite și trebuie interpretate cu prudență"
        )
    return warnings


def min_holm_p(n1, n2):
    return min(1.0, len(CONTRASTS) * 2 / comb(n1 + n2, n1))


def design_table(runs):
    return (
        runs.groupby(["scenario", "concurrency", "variant"], observed=False)
        .size()
        .unstack("variant")
        .reindex(columns=VARIANT_ORDER)
    )


def check_columns(df, required, name):
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name}: lipsesc coloanele {', '.join(missing)}")


def check_variants(df):
    unknown = sorted(set(df["variant"].astype(str)) - set(VARIANTS))
    if unknown:
        raise ValueError(f"variante necunoscute: {', '.join(unknown)}; valori permise: {', '.join(VARIANTS)}")


def parse_bool(values):
    if values.dtype == bool:
        return values
    mapping = {"true": True, "false": False, "1": True, "0": False, "yes": True, "no": False}
    parsed = values.astype(str).str.strip().str.lower().map(mapping)
    if parsed.isna().any():
        raise ValueError("requests.csv: coloana success trebuie să conțină true/false sau 1/0")
    return parsed.astype(bool)


def parse_timestamp(values):
    if pd.api.types.is_numeric_dtype(values):
        return values.astype(float)
    parsed = pd.to_datetime(values, utc=True, format="ISO8601")
    return (parsed - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds()
