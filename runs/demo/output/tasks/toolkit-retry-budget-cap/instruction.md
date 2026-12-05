# Add max_delay cap to compute_backoff

Extend `compute_backoff(attempt: int, base: float = 1.0, max_delay: float | None = None) -> float` in `src/toolkit/retry.py`. Raise `ValueError` when `attempt < 0`, `base <= 0`, or `max_delay <= 0`, and cap delay at `max_delay`.
