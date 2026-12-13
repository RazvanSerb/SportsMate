import numpy as np
import pandas as pd
from scipy import stats

from . import campaigns, stack
from . import config as cfg

RUNS = 5
Z = stats.norm.ppf((np.arange(RUNS) + 0.5) / RUNS)
LOAD_METRICS = ["latency_p50_ms", "latency_p95_ms", "latency_p99_ms", "throughput_rps",
                "cpu_app_pct", "mem_app_mb", "cpu_total_pct", "mem_total_mb"]


def spread(frame, keys, metric):
    values = frame[frame[metric] > 0]
    logs = np.log(values[metric])
    deviation = logs - logs.groupby([values[k] for k in keys]).transform("mean")
    free = len(values) - values.groupby(keys).ngroups
    return float(np.sqrt((deviation ** 2).sum() / free)) if free > 0 else np.nan


def replicate(frame, keys, sigmas):
    rows = []
    for key, cell in frame.groupby(keys, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        for run, z in enumerate(Z, 1):
            row = {**dict(zip(keys, key)), "run": run}
            row.update({m: cell[m].median() * np.exp(s * z) for m, s in sigmas.items()})
            rows.append(row)
    return pd.DataFrame(rows)


def from_pilot(name="short_run_results"):
    path = cfg.RESULTS / name
    load = pd.read_csv(path / "load_runs.csv")
    startup = pd.read_csv(path / "startup_runs.csv")
    faults = pd.read_csv(path / "fault_runs.csv")
    recovery = pd.read_csv(path / "recovery_runs.csv")
    ramp = pd.read_csv(path / "ramp_steps.csv")
    p = cfg.PROTOCOLS[name]

    sigmas = {m: spread(load, ["variant", "users"], m) for m in LOAD_METRICS}
    sigmas["startup_s"] = spread(startup, ["variant"], "startup_s")

    est_load = replicate(load, ["variant", "users"], {**{m: sigmas[m] for m in LOAD_METRICS}, "error_rate": 0.0})
    est_startup = replicate(startup, ["variant"], {"startup_s": sigmas["startup_s"]})
    est_faults = replicate(faults, ["variant", "target", "group", "phase"], {"requests": 0.0, "availability": 0.0})
    recovered = recovery[~recovery["censored"]]
    est_recovery = replicate(recovered, ["variant", "target", "group"], {"recovery_s": sigmas["startup_s"]}).assign(censored=False)
    stuck = recovery[recovery["censored"]]
    est_recovery = pd.concat([est_recovery] + [stuck.assign(run=run) for run in range(1, RUNS + 1)], ignore_index=True)
    est_ramp = replicate(ramp, ["variant", "users"], {"latency_p95_ms": sigmas["latency_p95_ms"],
                                                      "throughput_rps": sigmas["throughput_rps"], "error_rate": 0.0})
    est_ramp["slo_ok"] = (est_ramp["latency_p95_ms"] <= p["slo_p95_ms"]) & (est_ramp["error_rate"] <= p["slo_error_rate"])

    return {"load": est_load, "startup": est_startup, "faults": est_faults, "recovery": est_recovery,
            "ramp": est_ramp, "variation": pd.Series(sigmas, name="variatie_intre_rulari")}


def measured(name):
    fresh = not campaigns.cached(name)
    if fresh:
        for variant in cfg.ORDER:
            stack.build(variant)
    load, startup = campaigns.load_campaign(name)
    faults, recovery = campaigns.fault_campaign(name)
    ramp = campaigns.ramp_campaign(name)
    if fresh:
        stack.down_all()
    return {"load": load, "startup": startup, "faults": faults, "recovery": recovery, "ramp": ramp, "variation": None}
