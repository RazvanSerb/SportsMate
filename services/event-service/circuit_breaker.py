import threading
import time


class CircuitBreakerOpenError(Exception):
    pass


class CircuitBreaker:
    """Stops calling an unavailable service for a while (Circuit Breaker pattern).

    closed    -> calls go through; after failure_threshold consecutive failures it opens
    open      -> calls are rejected right away until reset_timeout seconds have passed
    half_open -> one trial call; success closes the circuit, failure opens it again
    """

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

    def __init__(self, name, failure_threshold=3, reset_timeout=30, logger=None):
        self.name = name
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.logger = logger
        self.state = self.CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._lock = threading.Lock()

    def call(self, func, *args, **kwargs):
        with self._lock:
            if self.state == self.OPEN:
                if time.monotonic() - self._opened_at < self.reset_timeout:
                    raise CircuitBreakerOpenError(f"circuit '{self.name}' is open")
                self.state = self.HALF_OPEN
        try:
            result = func(*args, **kwargs)
        except Exception:
            self._on_failure()
            raise
        self._on_success()
        return result

    def _on_success(self):
        with self._lock:
            self._failures = 0
            self.state = self.CLOSED

    def _on_failure(self):
        with self._lock:
            self._failures += 1
            if self.state == self.HALF_OPEN or self._failures >= self.failure_threshold:
                self.state = self.OPEN
                self._opened_at = time.monotonic()
                if self.logger:
                    self.logger.warning(f"circuit '{self.name}' opened after {self._failures} failures")
