# Add EnumParamType for Python enum choices

Add `click.types.EnumParamType`, a `ParamType` subclass for converting command line values to members of a Python `enum.Enum` class.

## Public API

```python
class EnumParamType(ParamType):
    name = 'enum'

    def __init__(
        self,
        enum: type[enum.Enum],
        case_sensitive: bool = True,
    ) -> None: ...
```

- `enum` must be an `enum.Enum` subclass. Passing a non-class or a class that is not an `enum.Enum` subclass raises `TypeError`.
- Passing an enum class with no canonical members raises `ValueError`.
- When `case_sensitive=False`, member names are matched using `str.casefold()`. If two different canonical enum members have names that collide after casefolding, raise `ValueError`.
- Enum aliases are not separate choices. They must not be repeated in `choices`, `get_metavar()`, or the invalid-value message.
- Instances expose a `choices` attribute: a `list` of canonical enum member names in enum definition order, excluding aliases. For example, an enum with members `RED`, `GREEN`, and an alias `CRIMSON` of `RED` has `choices == ['RED', 'GREEN']`.

## Conversion

`convert(value, param, ctx)` behaves as follows:

- If `value` is already a member of the configured enum, return it unchanged. This works for both case-sensitive and case-insensitive instances.
- If `value` is a string matching a member name, return that enum member. When `case_sensitive=False`, compare the input and member names with `casefold()` and return the canonical enum member.
- Any other value is invalid: call `self.fail(...)` with a `click.exceptions.BadParameter` whose message includes the valid canonical member names.

## Display and information

- `get_metavar(param=None)` accepts `None` for `param` and returns the canonical member names in square brackets separated by pipes, for example `[RED|GREEN|BLUE]`.
- `to_info_dict()` returns a dict that includes the base `ParamType` keys `'param_type': 'Enum'` and `'name': 'enum'`, plus:
  - `'enum'`: the fully qualified enum path in the form `module.qualname`.
  - `'choices'`: the canonical enum member names.
  - `'case_sensitive'`: the configured boolean.

## Edge cases

- Reject non-`enum.Enum` classes at construction with `TypeError`.
- Reject enums with no canonical members at construction with `ValueError`.
- Reject case-insensitive member-name collisions at construction with `ValueError`.
- Enum aliases must not appear more than once in `choices` or `get_metavar()`.
- Existing enum members are accepted regardless of `case_sensitive`.

## Non-goals

- Do not modify `Choice` or other existing `ParamType` subclasses.
- Do not add top-level `click` exports beyond the `click.types` module.
- Do not change conversion behavior for values that are neither strings nor enum members.
