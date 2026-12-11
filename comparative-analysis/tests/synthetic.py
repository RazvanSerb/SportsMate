import numpy as np
import pandas as pd

from sportsmate_stats.config import VARIANT_ORDER

def synthetic_runs(factors=None, scenarios=("list-events", "join-event"), concurrency=(10, 50),
                   runs=10, noise=0.08, seed=0):
    factors = factors or {}
    rng = np.random.default_rng(seed)
    rows = []
    for s_index, scenario in enumerate(scenarios):
        for users in concurrency:
            base = 20 * (s_index + 1) * (1 + users / 50)
            for variant in VARIANT_ORDER:
                factor = factors.get(variant, 1.0)
                for run in range(runs):
                    p50 = base * factor * rng.lognormal(0, noise)
                    total = 3000
                    failed = int(rng.binomial(total, 0.002))
                    rows.append({
                        "variant": variant,
                        "scenario": scenario,
                        "concurrency": users,
                        "run_id": f"r{run + 1:02d}",
                        "duration_s": 60.0,
                        "requests_total": total,
                        "requests_failed": failed,
                        "latency_mean_ms": p50 * 1.1,
                        "latency_p50_ms": p50,
                        "latency_p95_ms": p50 * 2.2,
                        "latency_p99_ms": p50 * 3.5,
                        "throughput_rps": (total - failed) / 60.0 / factor,
                        "cpu_percent": 40 * factor * rng.lognormal(0, noise),
                        "memory_mb": 300 * factor * rng.lognormal(0, noise),
                    })
    return pd.DataFrame(rows)


def synthetic_requests(seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for variant in VARIANT_ORDER:
        for run in range(3):
            for i in range(200):
                rows.append({
                    "variant": variant,
                    "scenario": "list-events",
                    "concurrency": 10,
                    "run_id": run + 1,
                    "timestamp": 1_700_000_000 + i * 0.1,
                    "latency_ms": float(rng.lognormal(3, 0.3)),
                    "success": "true" if i % 50 else "false",
                })
    return pd.DataFrame(rows)
