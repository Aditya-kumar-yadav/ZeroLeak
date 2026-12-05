from toolkit import clamp, normalize_slug, compute_backoff

def test_baseline():
    assert clamp(5, 0, 10) == 5
    assert normalize_slug('Hello World!') == 'hello-world'
    assert compute_backoff(2, 0.5) == 2.0
