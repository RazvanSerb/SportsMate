from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
ROOT = BENCH.parent
RESULTS = BENCH / "results"
SCENARIOS = BENCH / "scenarios"

VARIANTS = {
    "microservices": {"architecture": "microservicii", "patterns": "fara DP", "kind": "ms"},
    "monolith": {"architecture": "monolit", "patterns": "fara DP", "kind": "mono"},
    "microservices-design-patterns": {"architecture": "microservicii", "patterns": "cu DP", "kind": "ms"},
    "monolith-design-patterns": {"architecture": "monolit", "patterns": "cu DP", "kind": "mono"},
}
LABELS = {
    "microservices": "Microservicii",
    "monolith": "Monolit",
    "microservices-design-patterns": "Microservicii + DP",
    "monolith-design-patterns": "Monolit + DP",
}
ORDER = list(VARIANTS)

MS_SERVICES = ["io-service", "auth-service", "event-service", "trust-service", "social-service"]
APP_SERVICES = {"ms": MS_SERVICES, "mono": ["monolith"]}
INFRA_SERVICES = ["postgres", "kong"]

ARCHITECTURE_PAIRS = [
    ("fara DP", "monolith", "microservices"),
    ("cu DP", "monolith-design-patterns", "microservices-design-patterns"),
]
PATTERN_PAIRS = [
    ("microservicii", "microservices", "microservices-design-patterns"),
    ("monolit", "monolith", "monolith-design-patterns"),
]

BASE_URL = "http://localhost:8000"
JWT_SECRET = "sportsbench_jwt_secret_7f3c2a9e41b84d0c9a6e5f1d2b3c4a5e"
REFRESH_SECRET = "sportsbench_refresh_secret_0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e"
DB_PASSWORD = "sportsmate_secret"
PASSWORD = "benchpass1"

ORGANIZERS = 30
PLAYERS = 600
EVENTS = 150
FRIENDS_PER_PLAYER = 4
MESSAGES_PER_EVENT = 10
LOW_TRUST_SHARE = 0.15
SPORTS = ["football", "basketball", "tennis", "volleyball", "padel", "running"]
CITIES = ["Bucuresti", "Cluj", "Iasi", "Timisoara", "Brasov", "Constanta"]

PROTOCOLS = {
    "complet": {
        "warmup_s": 60,
        "measure_s": 60,
        "runs": 5,
        "levels": [10, 50, 100],
        "think_s": (0.5, 1.5),
        "timeout_s": 10,
        "startup_runs": 5,
        "fault_runs": 5,
        "fault_probes": 3,
        "fault_baseline_s": 15,
        "fault_window_s": 20,
        "fault_after_s": 20,
        "ramp_runs": 5,
        "ramp_steps": [10, 25, 50, 75, 100, 150, 200, 250, 300, 400],
        "ramp_stagger_s": 9,
        "ramp_settle_s": 20,
        "ramp_measure_s": 30,
        "slo_p95_ms": 500,
        "slo_error_rate": 0.01,
    },
    "short_run_results": {
        "warmup_s": 5,
        "measure_s": 10,
        "runs": 2,
        "levels": [10, 50, 100],
        "think_s": (0.5, 1.5),
        "timeout_s": 10,
        "startup_runs": 2,
        "fault_runs": 1,
        "fault_probes": 2,
        "fault_baseline_s": 4,
        "fault_window_s": 8,
        "fault_after_s": 8,
        "ramp_runs": 1,
        "ramp_steps": [10, 50, 100, 200, 400],
        "ramp_stagger_s": 3,
        "ramp_settle_s": 3,
        "ramp_measure_s": 8,
        "slo_p95_ms": 500,
        "slo_error_rate": 0.01,
    },
}
