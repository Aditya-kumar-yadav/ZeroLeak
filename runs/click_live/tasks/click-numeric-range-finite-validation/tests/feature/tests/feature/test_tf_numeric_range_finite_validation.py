import pytest

import click
from click.types import FloatRange
from click.types import IntRange


def make_param_and_ctx():
    param = click.Option(["--value"])
    ctx = click.Context(click.Command("test"))
    return param, ctx


@pytest.mark.parametrize("range_type", [IntRange, FloatRange])
def test_open_bound_requires_corresponding_bound(range_type):
    with pytest.raises(ValueError):
        range_type(min_open=True)

    with pytest.raises(ValueError):
        range_type(max_open=True)

    with pytest.raises(ValueError):
        range_type(min=None, min_open=True)

    with pytest.raises(ValueError):
        range_type(max=None, max_open=True)


def test_float_range_open_bound_with_none_takes_precedence_over_clamp():
    with pytest.raises(ValueError):
        FloatRange(min_open=True, clamp=True)

    with pytest.raises(ValueError):
        FloatRange(max_open=True, clamp=True)


def test_float_range_open_bound_with_clamp_still_rejects_open_clamp():
    with pytest.raises(TypeError):
        FloatRange(min=0, min_open=True, clamp=True)

    with pytest.raises(TypeError):
        FloatRange(max=1, max_open=True, clamp=True)


def test_int_range_accepts_integer_bounds_only():
    IntRange(min=0, max=10)

    with pytest.raises(TypeError):
        IntRange(min=True)

    with pytest.raises(TypeError):
        IntRange(max=False)

    with pytest.raises(TypeError):
        IntRange(min=1.0)

    with pytest.raises(TypeError):
        IntRange(max=10.5)

    with pytest.raises(TypeError):
        IntRange(min=float("nan"))


def test_float_range_accepts_int_and_float_bounds():
    FloatRange(min=0, max=1.5)
    FloatRange(min=0.0, max=1)

    with pytest.raises(TypeError):
        FloatRange(min=True)

    with pytest.raises(TypeError):
        FloatRange(max=False)

    with pytest.raises(TypeError):
        FloatRange(min="0")

    with pytest.raises(TypeError):
        FloatRange(max="1")


@pytest.mark.parametrize("bound", [float("nan"), float("inf"), float("-inf")])
def test_float_range_rejects_non_finite_bounds(bound):
    with pytest.raises(ValueError):
        FloatRange(min=bound)

    with pytest.raises(ValueError):
        FloatRange(max=bound)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("clamp", [False, True])
def test_float_range_rejects_non_finite_values(value, clamp):
    range_type = FloatRange(clamp=clamp)
    param, ctx = make_param_and_ctx()

    with pytest.raises(click.BadParameter) as exc_info:
        range_type.convert(value, param, ctx)

    assert exc_info.value.param is param
    assert exc_info.value.ctx is ctx
    assert "finite" in exc_info.value.message


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_float_range_rejects_non_finite_string_values(value):
    with pytest.raises(click.BadParameter):
        FloatRange().convert(value, None, None)


def test_non_finite_values_fail_before_clamping():
    range_type = FloatRange(min=0, max=10, clamp=True)

    for value in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(click.BadParameter):
            range_type.convert(value, None, None)


def test_negative_infinity_does_not_pass_without_a_lower_bound():
    with pytest.raises(click.BadParameter):
        FloatRange().convert(float("-inf"), None, None)

    with pytest.raises(click.BadParameter):
        FloatRange(clamp=True).convert(float("-inf"), None, None)


def test_float_range_open_lower_bound_behavior_is_preserved():
    range_type = FloatRange(min=0, min_open=True)

    assert range_type.convert(1.0, None, None) == 1.0

    with pytest.raises(click.BadParameter) as exc_info:
        range_type.convert(0.0, None, None)

    assert exc_info.value.message == "0.0 is not in the range x>0."


def test_float_range_open_upper_bound_behavior_is_preserved():
    range_type = FloatRange(max=1, max_open=True)

    assert range_type.convert(0.5, None, None) == 0.5

    with pytest.raises(click.BadParameter) as exc_info:
        range_type.convert(1.0, None, None)

    assert exc_info.value.message == "1.0 is not in the range x<1."


def test_int_range_open_interval_validation_is_unchanged():
    range_type = IntRange(min=1, max=1, min_open=True)

    with pytest.raises(click.BadParameter) as exc_info:
        range_type.convert(1, None, None)

    assert exc_info.value.message == "1 is not in the range 1<x<=1."

    with pytest.raises(click.BadParameter) as exc_info:
        range_type.convert(2, None, None)

    assert exc_info.value.message == "2 is not in the range 1<x<=1."


def test_clamp_preserves_finite_int_range_behavior():
    range_type = IntRange(min=1, max=3, clamp=True)

    assert range_type.convert(0, None, None) == 1
    assert range_type.convert(2, None, None) == 2
    assert range_type.convert(4, None, None) == 3


def test_clamp_preserves_finite_float_range_behavior():
    range_type = FloatRange(min=1, max=3, clamp=True)

    assert range_type.convert(0.5, None, None) == 1.0
    assert range_type.convert(2.0, None, None) == 2.0
    assert range_type.convert(4.0, None, None) == 3.0


def test_clamp_preserves_open_int_range_behavior():
    range_type = IntRange(min=1, min_open=True, clamp=True)

    assert range_type.convert(0, None, None) == 2
    assert range_type.convert(2, None, None) == 2


def test_ordinary_out_of_range_messages_are_stable():
    with pytest.raises(click.BadParameter) as exc_info:
        IntRange(min=1, max=3).convert(0, None, None)

    assert exc_info.value.message == "0 is not in the range 1<=x<=3."

    with pytest.raises(click.BadParameter) as exc_info:
        FloatRange(min=0, max=1).convert(2.0, None, None)

    assert exc_info.value.message == "2.0 is not in the range 0<=x<=1."
