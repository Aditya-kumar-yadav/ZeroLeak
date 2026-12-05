# Reject non-finite bounds and values in numeric range parameters

`click.IntRange` and `click.FloatRange` must validate constructor bounds and reject non-finite input values for `FloatRange`.

## Constructor validation

- `IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False)` accepts `min` and `max` values that are integers only. `bool` must be rejected even though it subclasses `int`; any non-integer bound, including a float such as `float("nan")`, must raise `TypeError`.
- `FloatRange(min=None, max=None, min_open=False, max_open=False, clamp=False)` accepts `min` and `max` values that are `int` or `float`. `bool` must be rejected.
- Wrong bound types must raise `TypeError`, for example `IntRange(min=True)`, `IntRange(max=1.5)`, or `FloatRange(min="0")`.
- Numeric float bounds must be finite. `NaN`, positive infinity, and negative infinity must raise `ValueError`, for example `FloatRange(min=float("nan"))` or `FloatRange(max=float("inf"))`.
- If `min_open` is true, `min` must not be `None`; otherwise raise `ValueError`. This applies even when `clamp=True`, so `FloatRange(min_open=True, clamp=True)` raises `ValueError` because the missing bound is checked before the open-bound/clamp conflict.
- If `max_open` is true, `max` must not be `None`; otherwise raise `ValueError`, including `FloatRange(max_open=True, clamp=True)`.
- Existing `FloatRange` behavior where an open bound together with `clamp=True` and a non-`None` bound raises `TypeError` must remain unchanged, for example `FloatRange(min=0, min_open=True, clamp=True)` and `FloatRange(max=1, max_open=True, clamp=True)`.

## Conversion validation

- `FloatRange.convert(value, param, ctx)` must reject `NaN`, `inf`, and `-inf`, including string inputs such as `"nan"`, `"inf"`, and `"-inf"`. The `param` and `ctx` arguments may be `None`.
- Non-finite conversion failures must raise `click.BadParameter`; when supplied, the exception's `.param` attribute must be the supplied `param` and `.ctx` attribute must be the supplied `ctx`. The exception message must include the substring `"finite"`.
- Non-finite values must be rejected before clamping or range comparison, so `clamp=True` cannot turn `NaN` or infinity into a valid value.
- `FloatRange.convert(float("-inf"))` must raise `BadParameter` even when there is no lower bound and it would otherwise pass range comparisons.

## Preserved behavior

- Finite values retain open and closed interval semantics. In particular, `FloatRange(min=0, min_open=True).convert(1.0)` returns `1.0`, and `FloatRange(max=1, max_open=True).convert(0.5)` returns `0.5`.
- Finite out-of-range values retain existing clamping behavior. In particular:
  - `IntRange(min=1, max=3, clamp=True)` converts `0` to `1`, `2` to `2`, and `4` to `3`.
  - `FloatRange(min=1, max=3, clamp=True)` converts `0.5` to `1.0`, `2.0` to `2.0`, and `4.0` to `3.0`.
  - `IntRange(min=1, min_open=True, clamp=True)` converts `0` to `2` and `2` to `2`.
- Existing out-of-range error messages for finite values remain unchanged. Exact messages include:
  - `FloatRange(min=0, min_open=True).convert(0.0)` raises `BadParameter` with message `0.0 is not in the range x>0.`
  - `FloatRange(max=1, max_open=True).convert(1.0)` raises `BadParameter` with message `1.0 is not in the range x<1.`
  - `IntRange(min=1, max=1, min_open=True).convert(1)` raises `BadParameter` with message `1 is not in the range 1<x<=1.` and `.convert(2)` raises with message `2 is not in the range 1<x<=1.`
  - `IntRange(min=1, max=3).convert(0)` raises `BadParameter` with message `0 is not in the range 1<=x<=3.`
  - `FloatRange(min=0, max=1).convert(2.0)` raises `BadParameter` with message `2.0 is not in the range 0<=x<=1.`
- `IntRange(min=1, max=1, min_open=True)` continues to use its existing open interval validation behavior during conversion.
