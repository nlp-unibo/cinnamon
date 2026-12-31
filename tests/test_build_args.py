"""Parameters supplied by the caller of Registry.from_key, not a configuration."""

import pickle

import pytest

from cinnamon.configuration import Configuration
from cinnamon.registry import RegistrationKey, Registry
from cinnamon.utility.static_analyzer import analyze_registry
from tests.fixtures import ConfigWithVariants

COMPONENT = "tests.fixtures.BaseComponent"


def test_declarations_follow_the_registration_variants_and_runtime(reset_registry):
    names = {"y"}
    Registry.register_configuration(
        config=ConfigWithVariants.default(),
        name="part",
        namespace="built",
        component=COMPONENT,
        build_args=names,
    )
    names.clear()
    valid, _ = Registry.dag_resolution()
    assert len(valid) == 3
    assert all(ok for ok, _, _ in analyze_registry(deep=True).values())

    frozen = pickle.loads(pickle.dumps(Registry.freeze_runtime()))
    Registry.install_runtime(frozen)
    for key in valid:
        with pytest.raises(TypeError, match="missing.*'y'"):
            Registry.from_key(key)
    assert {Registry.from_key(key, y=0).x for key in valid} == {1, 2, 3}
    assert all(Registry.from_key(key, y=0).y == 0 for key in valid)


def test_undeclared_and_misspelt_parameters_still_fail_the_deep_check(reset_registry):
    Registry.register_configuration(
        config=Configuration.default(),
        name="part",
        namespace="built",
        component=COMPONENT,
        build_args={"y", "typo"},
    )
    Registry.dag_resolution()
    valid, errors, _ = next(iter(analyze_registry(deep=True).values()))
    assert not valid
    assert any("requires parameters ['x']" in error for error in errors)
    assert any("typo" in error for error in errors)


def test_a_string_is_not_a_set_of_parameter_names(reset_registry):
    with pytest.raises(TypeError, match="build_args must be a set"):
        Registry.register_configuration(
            config=Configuration.default(),
            name="part",
            namespace="built",
            component=COMPONENT,
            build_args="input_size",
        )


def test_decorators_require_declared_arguments_even_with_a_default(
    tmp_path, reset_registry
):
    (tmp_path / "configurations").mkdir()
    (tmp_path / "configurations" / "regs.py").write_text(
        """\
from cinnamon.configuration import Configuration
from cinnamon.registry import register_class, register_method

@register_class(
    name="one", namespace="built", component="builtins.dict", build_args={"size"}
)
class Part(Configuration):
    @classmethod
    @register_method(
        name="two", namespace="built", component="builtins.dict", build_args={"size"}
    )
    def two(cls):
        return cls()
"""
    )
    _, invalid = Registry.build(directory=tmp_path)
    assert not invalid
    for name in ("one", "two"):
        key = RegistrationKey(name=name, namespace="built")
        with pytest.raises(TypeError, match="missing.*'size'"):
            Registry.from_key(key)
        assert Registry.from_key(key, size=None) == {"size": None}
