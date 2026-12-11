from dataclasses import dataclass

VARIANTS = {
    "monolith": ("monolith", "fără patterns"),
    "monolith-design-patterns": ("monolith", "cu patterns"),
    "microservices": ("microservices", "fără patterns"),
    "microservices-design-patterns": ("microservices", "cu patterns"),
}
VARIANT_ORDER = list(VARIANTS)
ARCHITECTURES = ["monolith", "microservices"]
PATTERN_LEVELS = ["fără patterns", "cu patterns"]

ARCHITECTURE_LABELS = {"monolith": "Monolit", "microservices": "Microservicii"}
VARIANT_LABELS = {
    "monolith": "Monolit",
    "monolith-design-patterns": "Monolit + DP",
    "microservices": "Microservicii",
    "microservices-design-patterns": "Microservicii + DP",
}


@dataclass(frozen=True)
class Metric:
    label: str
    unit: str
    lower_is_better: bool
    relative: bool = True


METRICS = {
    "latency_p50_ms": Metric("Latență p50", "ms", True),
    "latency_p95_ms": Metric("Latență p95", "ms", True),
    "latency_p99_ms": Metric("Latență p99", "ms", True),
    "throughput_rps": Metric("Debit", "req/s", False),
    "error_rate": Metric("Rată de erori", "proporție", True, relative=False),
    "cpu_percent": Metric("Utilizare CPU", "%", True),
    "memory_mb": Metric("Memorie", "MB", True),
}

CONTRASTS = [
    ("Arhitectură (fără patterns)", "monolith", "microservices"),
    ("Arhitectură (cu patterns)", "monolith-design-patterns", "microservices-design-patterns"),
    ("Design patterns (monolit)", "monolith", "monolith-design-patterns"),
    ("Design patterns (microservicii)", "microservices", "microservices-design-patterns"),
]

ALPHA = 0.05
MIN_RUNS_RECOMMENDED = 10
N_BOOTSTRAP = 5000
SEED = 42
