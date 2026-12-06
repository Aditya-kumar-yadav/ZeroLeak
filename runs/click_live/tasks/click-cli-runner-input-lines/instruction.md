# Allow CliRunner input to be provided as an iterable of lines

`click.testing.make_input_stream` must accept a sequence of lines in addition to `None`, `str`, `bytes`, and binary/text file-like objects.

## Public API

```python
make_input_stream(
    input: str | bytes | Sequence[str] | Sequence[bytes] | IO[Any] | None,
    charset: str,
) -> BinaryIO
```

The same sequence values must be usable wherever `CliRunner.isolation` and `CliRunner.invoke` accept an `input` value; passing them through must not require callers to pre-encode or pre-join lines.

## Behavior

- Existing input kinds keep their current exact behavior:
  - `None` produces an empty binary stream (reading it yields `b""`).
  - A `str` is encoded using `charset`.
  - `bytes` are passed through unchanged and are not re-encoded.
  - A file-like object is read through unchanged (for example, a binary stream's contents are returned by reading the result).
- A non-empty sequence containing only `str` is joined with `"\n"` and has a trailing `"\n"` appended, then encoded with `charset`. Lists and tuples are sequence-like inputs and are accepted.
- A non-empty sequence containing only `bytes` is joined with `b"\n"` and has a trailing `b"\n"` appended. The bytes are not re-encoded through `charset`.
- An empty sequence produces an empty binary stream.
- Embedded newlines inside sequence elements are preserved; the join-and-append rule is applied to the elements as provided.
- `TypeError` is raised when a non-empty sequence mixes `str` and `bytes` elements or contains an element that is neither `str` nor `bytes`.
- Non-ASCII `str` sequence content uses the requested `charset`.
- Arbitrary iterables/generators are out of scope; only sequence-like input is required.
- When a valid `str` or `bytes` sequence is passed to `CliRunner.invoke`, it supplies prompt input in the same joined form without caller pre-encoding or pre-joining; a command that consumes those lines should receive them and complete successfully.
