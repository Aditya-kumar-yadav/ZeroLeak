import pytest
from toolkit.sizes import parse_byte_size

def test_units():
    assert parse_byte_size('0B') == 0
    assert parse_byte_size('2kb') == 2048
    assert parse_byte_size('1 MB') == 1048576
    assert parse_byte_size('1GB') == 1073741824

def test_errors():
    with pytest.raises(ValueError, match='empty'):
        parse_byte_size('  ')
    with pytest.raises(ValueError, match='negative'):
        parse_byte_size('-1KB')
    with pytest.raises(ValueError, match='unknown'):
        parse_byte_size('5X')
