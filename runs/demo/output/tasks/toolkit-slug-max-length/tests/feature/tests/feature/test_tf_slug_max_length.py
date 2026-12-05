import pytest
from toolkit.slugs import normalize_slug

def test_truncate():
    assert normalize_slug('Hello World Test', max_length=6) == 'hello'
    assert normalize_slug('Hello World', max_length=1) == 'h'

def test_invalid():
    with pytest.raises(ValueError, match='positive'):
        normalize_slug('abc', max_length=0)
    with pytest.raises(ValueError, match='empty'):
        normalize_slug('---', max_length=5)
