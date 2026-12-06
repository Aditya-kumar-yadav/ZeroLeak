import io

import pytest

import click
from click.testing import CliRunner, make_input_stream


def read_input(value, charset='utf-8'):
    return make_input_stream(value, charset).read()


def test_existing_inputs_are_unchanged():
    assert read_input(None) == b''
    assert read_input('hello') == b'hello'
    assert read_input('café', 'latin-1') == 'café'.encode('latin-1')
    assert read_input(b'\xff') == b'\xff'
    assert read_input(io.BytesIO(b'stream')) == b'stream'


def test_str_sequence_is_newline_joined_with_trailing_newline():
    assert read_input(['alice', 'blue']) == b'alice\nblue\n'
    assert read_input(('alice', 'blue')) == b'alice\nblue\n'


def test_bytes_sequence_is_newline_joined_with_trailing_newline():
    assert read_input([b'alice', b'blue']) == b'alice\nblue\n'
    assert read_input((b'alice', b'blue')) == b'alice\nblue\n'


@pytest.mark.parametrize('value', [[], ()])
def test_empty_sequence_is_empty_stream(value):
    assert read_input(value) == b''


def test_embedded_newlines_are_preserved():
    assert read_input(['a\nb', 'c\n']) == b'a\nb\nc\n\n'
    assert read_input([b'a\nb', b'c\n']) == b'a\nb\nc\n\n'


def test_non_ascii_str_sequence_uses_requested_charset():
    assert (
        read_input(['café', 'naïve'], 'latin-1')
        == b'caf\xe9\nna\xefve\n'
    )


def test_bytes_sequence_bypasses_charset():
    assert read_input([b'caf\xe9'], 'ascii') == b'caf\xe9\n'


@pytest.mark.parametrize(
    'value',
    [
        ['a', b'b'],
        [b'a', 'b'],
        ['a', 1],
        [b'a', 1],
        ['a', bytearray(b'b')],
        [object()],
    ],
)
def test_invalid_sequences_raise_type_error(value):
    with pytest.raises(TypeError):
        make_input_stream(value, 'utf-8')


@click.command()
def two_prompts():
    first = click.prompt('First')
    second = click.prompt('Second')
    click.echo(f'{first}:{second}')


def test_cli_runner_invoke_accepts_str_sequence():
    result = CliRunner().invoke(two_prompts, input=['alpha', 'beta'])
    assert result.exit_code == 0, result.output
    assert 'alpha:beta' in result.output


def test_cli_runner_invoke_accepts_bytes_sequence():
    result = CliRunner().invoke(two_prompts, input=[b'alpha', b'beta'])
    assert result.exit_code == 0, result.output
    assert 'alpha:beta' in result.output
