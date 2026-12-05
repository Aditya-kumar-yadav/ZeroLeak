import pytest
from toolkit.retry import compute_backoff

def test_cap():
    assert compute_backoff(0, base=2.0, max_delay=5.0) == 2.0
    assert compute_backoff(0, base=2.0, max_delay=2.0) == 2.0
    assert compute_backoff(1, base=2.0, max_delay=4.0) == 4.0
    assert compute_backoff(3, base=1.0, max_delay=5.0) == 5.0

def test_errors():
    with pytest.raises(ValueError, match='base'):
        compute_backoff(1, base=0.0)
    with pytest.raises(ValueError, match='max_delay'):
        compute_backoff(1, base=1.0, max_delay=0.0)
    with pytest.raises(ValueError, match='attempt'):
        compute_backoff(-1, base=1.0)
