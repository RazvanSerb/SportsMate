import json
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as cfg
from . import stack
from .seed import event_ids, friends_of, player_ids

GROUPS = ["auth", "events", "trust", "social", "join"]
OWNED_GROUPS = {
    "auth-service": {"auth"},
    "event-service": {"events", "join"},
    "trust-service": {"trust"},
    "social-service": {"social"},
    "io-service": set(),
    "monolith": set(GROUPS),
}
RESULT_FILES = ["load_runs.csv", "startup_runs.csv", "fault_runs.csv", "recovery_runs.csv", "ramp_steps.csv"]
COMPONENT_OF = {
    "auth-service": "auth",
    "event-service": "event",
    "trust-service": "trust",
    "social-service": "social",
    "io-service": "date",
}


def protocol(name):
    return cfg.PROTOCOLS[name]


def results_dir(name):
    path = cfg.RESULTS / name
    (path / "raw").mkdir(parents=True, exist_ok=True)
    return path


def cached(name):
    return all((cfg.RESULTS / name / f).exists() for f in RESULT_FILES)


def environment(name, rerun=False):
    path = results_dir(name) / "environment.json"
    if path.exists() and cached(name) and not rerun:
        return json.loads(path.read_text())
    info = {
        "protocol": name,
        "sistem": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": sys.version.split()[0],
        **{f"docker_{k}": v for k, v in stack.docker_info().items()},
    }
    path.write_text(json.dumps(info))
    return info


def rotated(run):
    k = (run - 1) % len(cfg.ORDER)
    return cfg.ORDER[k:] + cfg.ORDER[:k]


def users_needed(p):
    return max(max(p["levels"]), max(p["ramp_steps"]), p["fault_probes"] * len(GROUPS))


def tokens(name, p, max_age_h=20):
    path = results_dir(name) / "tokens.json"
    if path.exists():
        cached = json.loads(path.read_text())
        if time.time() - cached["created"] < max_age_h * 3600 and len(cached["tokens"]) >= users_needed(p):
            return {int(k): v for k, v in cached["tokens"].items()}
    uids = player_ids()[: users_needed(p)]
    fresh = stack.login_all(uids)
    path.write_text(json.dumps({"created": time.time(), "tokens": fresh}))
    return fresh


def load_users(token_map):
    return [{"uid": uid, "friend": friends_of(uid)[0], **token_map[uid]} for uid in sorted(token_map)]


def run_load(config, timeout):
    with tempfile.TemporaryDirectory() as tmp:
        cfg_path, out_path = Path(tmp) / "config.json", Path(tmp) / "out.json"
        cfg_path.write_text(json.dumps(config))
        subprocess.run([sys.executable, "-m", "sportsbench.load", str(cfg_path), str(out_path)],
                       cwd=cfg.BENCH, check=True, timeout=timeout)
        return json.loads(out_path.read_text())


def requests_frame(result):
    frame = pd.DataFrame(result["requests"], columns=["t", "latency_ms", "endpoint", "status"])
    frame["ok"] = frame["status"].between(200, 299)
    return frame


def save_raw(name, kind, key, frame, extra=None):
    path = results_dir(name) / "raw" / kind
    path.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path / f"{key}.csv.gz", index=False)
    if extra is not None:
        (path / f"{key}.json").write_text(json.dumps(extra))


def latency_summary(frame, duration):
    if frame.empty:
        return {"requests": 0, "errors": 0, "error_rate": np.nan, "throughput_rps": 0.0,
                "latency_p50_ms": np.nan, "latency_p95_ms": np.nan, "latency_p99_ms": np.nan}
    lat = frame["latency_ms"].to_numpy()
    errors = int((~frame["ok"]).sum())
    return {
        "requests": len(frame),
        "errors": errors,
        "error_rate": errors / len(frame),
        "throughput_rps": int(frame["ok"].sum()) / duration,
        "latency_p50_ms": float(np.percentile(lat, 50)),
        "latency_p95_ms": float(np.percentile(lat, 95)),
        "latency_p99_ms": float(np.percentile(lat, 99)),
    }


def resource_summary(samples, variant):
    if not samples:
        return {}
    frame = pd.DataFrame(samples)
    per = frame.groupby("name")[["cpu", "mem_mb"]].mean()
    apps = [stack.container(variant, s) for s in stack.app_services(variant)]
    app = per.loc[per.index.intersection(apps)]
    return {
        "cpu_app_pct": float(app["cpu"].sum()),
        "mem_app_mb": float(app["mem_mb"].sum()),
        "cpu_total_pct": float(per["cpu"].sum()),
        "mem_total_mb": float(per["mem_mb"].sum()),
    }


def flow_config(p, users, vus, seed, duration):
    return {
        "mode": "flow", "base_url": cfg.BASE_URL, "users": users, "vus": vus, "seed": seed,
        "events": event_ids(), "sports": cfg.SPORTS, "think_s": list(p["think_s"]),
        "timeout_s": p["timeout_s"], "duration_s": duration,
    }


def load_campaign(name, rerun=False, log=print):
    out = results_dir(name) / "load_runs.csv"
    startup_out = results_dir(name) / "startup_runs.csv"
    if out.exists() and startup_out.exists() and not rerun:
        return pd.read_csv(out), pd.read_csv(startup_out)
    p = protocol(name)
    rows, startups = [], []
    duration = p["warmup_s"] + p["measure_s"]
    for run in range(1, p["runs"] + 1):
        for variant in rotated(run):
            stack.down_all()
            stack.up(variant)
            users = load_users(tokens(name, p))
            if run <= p["startup_runs"]:
                startups.append({"variant": variant, "run": run, "startup_s": stack.measure_startup(variant)})
            for level in p["levels"]:
                stack.reset_db(variant)
                with stack.ResourceSampler(stack.containers(variant)) as sampler:
                    result = run_load(flow_config(p, users, level, f"{run}-{level}", duration), timeout=duration + 600)
                frame = requests_frame(result)
                save_raw(name, "load", f"{variant}_{level}_{run}", frame)
                window = frame[(frame["t"] >= p["warmup_s"]) & (frame["t"] < duration)]
                t0 = result["t0"]
                resources = resource_summary(sampler.window(t0 + p["warmup_s"], t0 + duration), variant)
                rows.append({"variant": variant, "users": level, "run": run,
                             **latency_summary(window, p["measure_s"]), **resources})
                log(f"run {run} {variant} {level} users: p95={rows[-1]['latency_p95_ms']:.1f} ms, errors={rows[-1]['error_rate']:.2%}")
            stack.down(variant)
    frame = pd.DataFrame(rows)
    frame.to_csv(out, index=False)
    startup = pd.DataFrame(startups)
    startup.to_csv(startup_out, index=False)
    return frame, startup


def fault_targets(variant):
    return cfg.MS_SERVICES if stack.kind(variant) == "ms" else ["monolith"]


def down_groups(target):
    return OWNED_GROUPS[target] or set(GROUPS)


def recovery_times(frame, restarted, window):
    rows = []
    for group in GROUPS:
        g = frame[(frame["endpoint"] == group) & frame["ok"] & (frame["t"] >= restarted)]
        waited = g["t"] + g["latency_ms"] / 1000 - restarted
        censored = g.empty or waited.min() >= window
        rows.append({"group": group, "recovery_s": window if censored else float(waited.min()), "censored": bool(censored)})
    return rows


def fault_summary(frame, schedule, p):
    stop = next(s for s in schedule if s["label"] == "stop")
    restart = next(s for s in schedule if s["label"] == "start")
    end = p["fault_baseline_s"] + p["fault_window_s"] + p["fault_after_s"]
    phases = {
        "inainte": (1.0, stop["started"]),
        "defect": (stop["finished"] + 1.0, restart["started"]),
        "dupa": (restart["started"], end),
    }
    rows = []
    for group in GROUPS:
        endpoint = "join" if group == "join" else group
        g = frame[frame["endpoint"] == endpoint]
        for phase, (a, b) in phases.items():
            part = g[(g["t"] >= a) & (g["t"] < b)]
            rows.append({"group": group, "phase": phase, "requests": len(part),
                         "availability": part["ok"].mean() if len(part) else np.nan})
    return rows, recovery_times(frame, restart["started"], p["fault_after_s"])


def fault_campaign(name, rerun=False, log=print):
    out = results_dir(name) / "fault_runs.csv"
    rec_out = results_dir(name) / "recovery_runs.csv"
    if out.exists() and rec_out.exists() and not rerun:
        return pd.read_csv(out), pd.read_csv(rec_out)
    p = protocol(name)
    rows, recoveries = [], []
    duration = p["fault_baseline_s"] + p["fault_window_s"] + p["fault_after_s"]
    for run in range(1, p["fault_runs"] + 1):
        for variant in rotated(run):
            stack.down_all()
            stack.up(variant)
            users = load_users(tokens(name, p))
            for target in fault_targets(variant):
                stack.reset_db(variant)
                name_ = stack.container(variant, target)
                config = {
                    "mode": "faults", "base_url": cfg.BASE_URL, "users": users, "seed": f"{run}-{target}",
                    "groups": GROUPS, "probes": p["fault_probes"], "events": event_ids(), "sports": cfg.SPORTS,
                    "think_s": [0.1, 0.3], "timeout_s": 5, "duration_s": duration,
                    "schedule": [
                        {"at": p["fault_baseline_s"], "label": "stop", "cmd": ["docker", "stop", "-t", "0", name_]},
                        {"at": p["fault_baseline_s"] + p["fault_window_s"], "label": "start", "cmd": ["docker", "start", name_]},
                    ],
                }
                result = run_load(config, timeout=duration + 300)
                frame = requests_frame(result)
                save_raw(name, "faults", f"{variant}_{target}_{run}", frame, result["schedule"])
                phase_rows, recovery = fault_summary(frame, result["schedule"], p)
                rows += [{"variant": variant, "target": target, "run": run, **r} for r in phase_rows]
                recoveries += [{"variant": variant, "target": target, "run": run, **r} for r in recovery]
                slowest = max(r["recovery_s"] for r in recovery if r["group"] in down_groups(target))
                log(f"run {run} {variant} stop {target}: recovery {slowest:.2f} s")
                stack.wait_ready(timeout=240)
            stack.down(variant)
    frame = pd.DataFrame(rows)
    frame.to_csv(out, index=False)
    recovery = pd.DataFrame(recoveries)
    recovery.to_csv(rec_out, index=False)
    return frame, recovery


def component_isolation(faults):
    during = faults[faults["phase"] == "defect"]
    rows = []
    for target, component in COMPONENT_OF.items():
        others = [g for g in GROUPS if g not in OWNED_GROUPS[target]]
        for variant in cfg.ORDER:
            source = target if stack.kind(variant) == "ms" else "monolith"
            part = during[(during["variant"] == variant) & (during["target"] == source) & during["group"].isin(others)]
            for run, g in part.groupby("run"):
                rows.append({"variant": variant, "componenta": component, "run": run,
                             "disponibilitate": g["availability"].mean()})
    return pd.DataFrame(rows)


def component_recovery(recovery):
    rows = []
    for target, component in COMPONENT_OF.items():
        groups = down_groups(target)
        for variant in cfg.ORDER:
            source = target if stack.kind(variant) == "ms" else "monolith"
            part = recovery[(recovery["variant"] == variant) & (recovery["target"] == source) & recovery["group"].isin(groups)]
            for run, g in part.groupby("run"):
                rows.append({"variant": variant, "componenta": component, "run": run,
                             "recovery_s": g["recovery_s"].max(), "cenzurat": bool(g["censored"].any())})
    return pd.DataFrame(rows)


def ramp_campaign(name, rerun=False, log=print):
    out = results_dir(name) / "ramp_steps.csv"
    if out.exists() and not rerun:
        return pd.read_csv(out)
    p = protocol(name)
    rows = []
    for run in range(1, p["ramp_runs"] + 1):
        for variant in rotated(run):
            stack.down_all()
            stack.up(variant)
            users = load_users(tokens(name, p))
            stack.reset_db(variant)
            config = flow_config(p, users, 0, f"ramp-{run}", 0)
            config.update({"mode": "ramp", "steps": p["ramp_steps"], "settle_s": p["ramp_settle_s"], "stagger_s": p["ramp_stagger_s"],
                           "measure_s": p["ramp_measure_s"], "slo_p95_ms": p["slo_p95_ms"],
                           "slo_error_rate": p["slo_error_rate"]})
            step_time = p["ramp_settle_s"] + p["ramp_measure_s"]
            with stack.ResourceSampler(stack.containers(variant)) as sampler:
                result = run_load(config, timeout=len(p["ramp_steps"]) * (step_time + 60) + p["timeout_s"] + 600)
            frame = requests_frame(result)
            save_raw(name, "ramp", f"{variant}_{run}", frame)
            t0 = result["t0"]
            for step in result["steps"]:
                window = frame[(frame["t"] >= step["start"]) & (frame["t"] < step["end"])]
                summary = latency_summary(window, step["end"] - step["start"])
                resources = resource_summary(sampler.window(t0 + step["start"], t0 + step["end"]), variant)
                passed = summary["latency_p95_ms"] <= p["slo_p95_ms"] and summary["error_rate"] <= p["slo_error_rate"]
                rows.append({"variant": variant, "run": run, "users": step["users"], "slo_ok": passed, **summary, **resources})
            last_ok = [r["users"] for r in rows if r["variant"] == variant and r["run"] == run and r["slo_ok"]]
            log(f"run {run} {variant}: capacity {max(last_ok) if last_ok else 0} users")
            stack.down(variant)
    frame = pd.DataFrame(rows)
    frame.to_csv(out, index=False)
    return frame


def capacities(steps, p):
    rows = []
    for (variant, run), g in steps.groupby(["variant", "run"]):
        g = g.sort_values("users")
        failed = g[~g["slo_ok"]]
        ok = g[g["slo_ok"]]
        if not failed.empty:
            ok = ok[ok["users"] < failed["users"].min()]
        capacity = int(ok["users"].max()) if not ok.empty else 0
        rows.append({
            "variant": variant, "run": run, "capacity_users": capacity,
            "censored": failed.empty and capacity == max(p["ramp_steps"]),
            "throughput_at_capacity_rps": float(ok.loc[ok["users"] == capacity, "throughput_rps"].iloc[0]) if capacity else 0.0,
        })
    return pd.DataFrame(rows)
