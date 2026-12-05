def compute_backoff(attempt: int, base: float = 1.0) -> float:
    if attempt < 0:
        raise ValueError('attempt must be non-negative')
    return base * (2 ** attempt)
