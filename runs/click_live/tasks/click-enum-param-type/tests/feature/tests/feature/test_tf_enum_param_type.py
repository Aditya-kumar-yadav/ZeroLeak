import enum

import pytest

from click.exceptions import BadParameter
from click.types import EnumParamType
from click.types import ParamType


class Color(enum.Enum):
    RED = 1
    GREEN = 2
    BLUE = 3


class AliasColor(enum.Enum):
    RED = 1
    GREEN = 2
    CRIMSON = 1


class CaseCollision(enum.Enum):
    RED = 1
    red = 2


class Empty(enum.Enum):
    pass


def test_enum_param_type_is_param_type_with_name():
    param_type = EnumParamType(Color)
    assert isinstance(param_type, ParamType)
    assert param_type.name == 'enum'
    assert param_type.choices == ['RED', 'GREEN', 'BLUE']


def test_convert_member_name_case_sensitive():
    param_type = EnumParamType(Color)
    assert param_type.convert('RED', None, None) is Color.RED
    assert param_type.convert('GREEN', None, None) is Color.GREEN
    assert param_type('BLUE') is Color.BLUE


def test_convert_existing_member():
    param_type = EnumParamType(Color)
    assert param_type.convert(Color.BLUE, None, None) is Color.BLUE

    ci_param_type = EnumParamType(Color, case_sensitive=False)
    assert ci_param_type.convert(Color.GREEN, None, None) is Color.GREEN


def test_convert_case_sensitive_rejects_other_case():
    param_type = EnumParamType(Color)

    with pytest.raises(BadParameter) as exc_info:
        param_type.convert('red', None, None)

    message = exc_info.value.message
    assert 'RED' in message
    assert 'GREEN' in message
    assert 'BLUE' in message


def test_convert_case_insensitive_returns_canonical_member():
    param_type = EnumParamType(Color, case_sensitive=False)
    assert param_type.convert('red', None, None) is Color.RED
    assert param_type.convert('ReD', None, None) is Color.RED
    assert param_type.convert('blue', None, None) is Color.BLUE


def test_aliases_are_not_duplicated_in_choices_or_metavar():
    param_type = EnumParamType(AliasColor)
    assert param_type.choices == ['RED', 'GREEN']
    assert param_type.get_metavar(None) == '[RED|GREEN]'
    assert param_type.to_info_dict()['choices'] == ['RED', 'GREEN']


def test_get_metavar_lists_canonical_member_names():
    assert EnumParamType(Color).get_metavar(None) == '[RED|GREEN|BLUE]'


def test_to_info_dict():
    param_type = EnumParamType(Color)
    info = param_type.to_info_dict()
    assert info['param_type'] == 'Enum'
    assert info['name'] == 'enum'
    assert info['enum'] == f'{Color.__module__}.{Color.__qualname__}'
    assert info['choices'] == ['RED', 'GREEN', 'BLUE']
    assert info['case_sensitive'] is True

    ci_info = EnumParamType(Color, case_sensitive=False).to_info_dict()
    assert ci_info['enum'] == f'{Color.__module__}.{Color.__qualname__}'
    assert ci_info['choices'] == ['RED', 'GREEN', 'BLUE']
    assert ci_info['case_sensitive'] is False


def test_invalid_value_message_lists_choices():
    param_type = EnumParamType(Color)

    with pytest.raises(BadParameter) as exc_info:
        param_type.convert('PURPLE', None, None)

    message = exc_info.value.message
    for name in ['RED', 'GREEN', 'BLUE']:
        assert name in message


def test_invalid_non_string_value_fails():
    param_type = EnumParamType(Color)

    with pytest.raises(BadParameter) as exc_info:
        param_type.convert(1, None, None)

    assert 'RED' in exc_info.value.message


@pytest.mark.parametrize('value', [int, str, object, 'not a class', Color.RED])
def test_non_enum_class_rejected(value):
    with pytest.raises(TypeError):
        EnumParamType(value)


def test_empty_enum_rejected():
    with pytest.raises(ValueError):
        EnumParamType(Empty)


def test_case_insensitive_collision_rejected():
    with pytest.raises(ValueError):
        EnumParamType(CaseCollision, case_sensitive=False)


def test_case_sensitive_collision_allowed():
    param_type = EnumParamType(CaseCollision)
    assert param_type.convert('RED', None, None) is CaseCollision.RED
    assert param_type.convert('red', None, None) is CaseCollision.red
