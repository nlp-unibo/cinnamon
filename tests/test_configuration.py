from typing import Callable, Optional

import pydantic
import pytest

from cinnamon.configuration import Configuration, Param, ParamMeta, condition
from cinnamon.registry import RegistrationKey, Registry
from cinnamon.utility.dependencies import DependencyShape
from cinnamon.utility.exceptions import ValidationFailureException
from tests.fixtures import (
    BaseConfig,
    ConfigWithMultipleVariants,
    ConfigWithVariants,
    InvalidConfig,
    InvalidVariantConfig,
    NestedConfig,
)


def test_empty_configuration():
    config = Configuration.default()
    assert len(config._conditions) == 0
    assert len(config.dependencies) == 0


def test_one_field_configuration():
    config = BaseConfig.default()
    assert config.x == 5
    assert config.y == 10


def test_invalid_configuration():
    with pytest.raises(pydantic.ValidationError):
        InvalidConfig.default()


def test_add_condition():
    """
    Add condition to configuration and validate it,
    both with valid and invalid parameter values.
    """
    config = BaseConfig.default()
    config.add_condition(name="x_y_pairing", condition=lambda c: c.x == c.y / 2)
    config.validate_conditions()

    with pytest.raises(ValidationFailureException):
        copy_config = config.model_copy(update={"x": 10})
        copy_config.validate_conditions()


def test_add_existing_condition():
    config = BaseConfig.default()
    config.add_condition(name="x_y_pairing", condition=lambda c: c.x == c.y / 2)

    with pytest.warns(RuntimeWarning):
        config.add_condition(name="x_y_pairing", condition=lambda c: c.x == c.y / 2)


def test_add_condition_conflicting_name():
    """Re-using a condition name warns and replaces the previous condition."""
    config = BaseConfig.default()
    config.add_condition(name="x", condition=lambda c: c.x > 1)

    with pytest.warns(RuntimeWarning):
        config.add_condition(name="x", condition=lambda c: c.x > 100)

    # the second condition won, so validation against x=5 now fails
    assert len(config._conditions) == 1
    assert config.validate_conditions(strict=False).passed is False


def test_validate_empty():
    """
    Validate empty configuration successfully
    """
    config = Configuration.default()
    result = config.validate_conditions()
    assert result.passed is True


def test_variants():
    config = ConfigWithMultipleVariants.default()

    v_combinations = config.variants
    assert len(v_combinations) == 8
    for comb in v_combinations:
        alt_config = config.model_copy(update=comb["values"])
        for key, value in comb["values"].items():
            assert getattr(alt_config, key) == value


def test_copy_with_custom_condition():
    config = Configuration.default()
    config.add_condition(name="test-condition", condition=lambda c: True)
    assert "test-condition" in config._conditions
    assert config._conditions["test-condition"].condition(config) is True
    assert isinstance(config._conditions["test-condition"].condition, Callable)

    copy_config = config.model_copy(deep=True)
    assert "test-condition" in copy_config._conditions
    assert copy_config._conditions["test-condition"].condition(copy_config) is True
    assert isinstance(copy_config._conditions["test-condition"].condition, Callable)


def test_get_delta_copy_built():
    """
    Testing configuration.get_delta_copy()
    """
    config = BaseConfig.default()
    copy_config = config.model_copy(update={"x": 10})
    assert copy_config.x == 10
    copy_config.x = 20
    assert config.x == 5
    assert copy_config.x == 20


def test_get_delta_copy_built_nested():
    """
    Delta copy is not meant for hierarchy propagation
    """
    config = NestedConfig.default()
    copy_config = config.model_copy(deep=True)
    assert config.x == 10
    assert copy_config.x == 10
    assert id(config.child) != id(copy_config.child)

    copy_config.x = 5
    assert config.x == 10
    assert copy_config.x == 5

    copy_config.child.y = 20
    assert config.child.y == 10
    assert copy_config.child.y == 20


def test_to_value_dict():
    config = BaseConfig.default()
    value_dict = config.model_dump()
    assert value_dict == {"x": 5, "y": 10}


def test_nested_to_value_dict():
    config = NestedConfig.default()
    value_dict = config.model_dump()
    assert value_dict == {"x": 10, "child": {"x": 5, "y": 10}}


def test_validate_nested_config():
    parent = NestedConfig.default()
    parent.add_condition(name="check_x", condition=lambda c: c.x > 0)
    parent.child.add_condition(name="check_x", condition=lambda c: c.x > 3)

    parent.validate_conditions()

    parent.child.x = 1
    with pytest.raises(ValidationFailureException):
        parent.child.validate_conditions(strict=True)

    with pytest.raises(ValidationFailureException):
        parent.validate_conditions(strict=True)


def test_configuration_variant_keys():
    config = ConfigWithVariants.default()
    key = RegistrationKey(name="config", namespace="testing")

    for variant_info in config.variants:
        variant_key = key.from_variant(
            variant_kwargs=variant_info["values"],
            variant_indexes=variant_info["indexes"],
        )
        assert f"y{key.KEY_VALUE_SEPARATOR}5" not in variant_key.tags
        assert len(variant_key.tags) == 1
        assert variant_key.tags == {
            f"x{key.KEY_VALUE_SEPARATOR}{variant_info['values']['x']}"
        }


def test_configuration_with_multiple_variant_keys():
    config = ConfigWithMultipleVariants.default()
    key = RegistrationKey(name="config", namespace="testing")

    for variant_info in config.variants:
        variant_key = key.from_variant(
            variant_kwargs=variant_info["values"],
            variant_indexes=variant_info["indexes"],
        )
        if variant_info["indexes"]["x"] != 0:
            assert (
                f"x{key.KEY_VALUE_SEPARATOR}{variant_info['values']['x']}"
                in variant_key.tags
            )
        if variant_info["indexes"]["y"] != 0:
            assert (
                f"y{key.KEY_VALUE_SEPARATOR}{variant_info['values']['y']}"
                in variant_key.tags
            )


# -- has_at_least_two_variants --


def test_has_at_least_two_variants_two_fields():
    config = ConfigWithMultipleVariants.default()
    assert config.has_at_least_two_variants is True


def test_has_at_least_two_variants_single_field():
    config = ConfigWithVariants.default()
    assert config.has_at_least_two_variants is False


# -- FieldMetaProxy error paths --


def test_meta_bracket_missing_field_raises():
    config = BaseConfig.default()
    with pytest.raises(KeyError):
        config.meta["nope"]


def test_meta_attribute_missing_field_raises():
    config = BaseConfig.default()
    with pytest.raises(AttributeError):
        config.meta.nope


# -- MetaDescriptor class-level access --


def test_meta_class_context_variants():
    # Class context (instance is None): owner.model_fields is used.
    assert ConfigWithVariants.meta.x.variants == [2, 3]


def test_meta_class_context_missing_field_raises():
    with pytest.raises(AttributeError):
        ConfigWithVariants.meta.nope


# -- Configuration.retrieve type mismatch --


def test_retrieve_type_mismatch_raises(reset_registry):
    """
    Retrieve a config whose registered type is not an instance of the
     requesting Configuration subclass.
    """
    Registry.register_configuration(
        config=Configuration.default(), name="x", namespace="testing"
    )
    with pytest.raises(RuntimeError):
        BaseConfig.retrieve(name="x", namespace="testing")


# -- validate_variants: default value also in variants --


def test_validate_variants_default_in_variants_raises():
    """
    A default value that is also listed in its own ``variants`` is rejected.
    """

    class BadVariantConfig(Configuration):
        x: int = Param(5, variants=[5, 6])

    with pytest.raises(ValueError):
        BadVariantConfig.default()


def test_validate_variants_required_field_skipped():
    """
    A required (no-default) field with variants is not checked against the
     default value: the ``PydanticUndefined`` branch short-circuits cleanly.
    """

    class RequiredVariantConfig(Configuration):
        x: int = Param(variants=[1, 2])

    config = RequiredVariantConfig(x=1)
    assert config.x == 1


# -- validate_conditions nested early-return with strict=False --


def test_validate_nested_failure_returns_child_result(reset_registry):
    """
    When a child dependency fails and ``strict=False``, the result of the
    failing child is returned early (the parent's own conditions are not
    evaluated).
    """
    parent = NestedConfig.default()
    parent.child.add_condition(name="child_fail", condition=lambda c: c.x > 100)
    parent.add_condition(name="parent_fail", condition=lambda c: c.y > 100)

    result = parent.validate_conditions(strict=False)
    assert result.passed is False
    assert result.source == "BaseConfig"  # child failing first, early-return


# -- ParamMeta / FieldMetaProxy leftovers --


def test_param_meta_call_no_op():
    """ParamMeta.__call__ is the pydantic json_schema_extra hook: it mutates
    nothing and returns nothing."""
    schema = {"untouched": True}
    meta = ParamMeta(tags=set(), variants=[])

    assert meta(schema) is None
    assert schema == {"untouched": True}


def test_meta_class_context_none_schema_extra():
    """
    Class-context meta access on a field whose json_schema_extra is None
     lazily materializes a ParamMeta.
    """
    BaseConfig.model_fields["x"].json_schema_extra = None
    meta = BaseConfig.meta.x
    assert meta.variants == []
    assert BaseConfig.model_fields["x"].json_schema_extra is not None


# -- dependency detection --


def test_list_and_dict_of_keys_are_dependencies():
    """Flat containers of registration keys are dependency fields."""

    class ListDependency(Configuration):
        children: list[RegistrationKey] = []

    class DictDependency(Configuration):
        children: dict[str, RegistrationKey] = {}

    for config_class in (ListDependency, DictDependency):
        assert list(config_class().dependencies) == ["children"]


def test_container_shape_is_reported():
    """dependency_shape() distinguishes the three supported layouts."""
    key = RegistrationKey(name="n", namespace="ns")

    class Shapes(Configuration):
        scalar: RegistrationKey = key
        listed: list[RegistrationKey] = [key]
        mapped: dict[str, RegistrationKey] = {"a": key}
        plain: int = 1

    config = Shapes()
    shapes = {
        name: config.dependency_shape(field_name=name, field=field)
        for name, field in config.fields.items()
    }
    assert shapes == {
        "scalar": DependencyShape.SCALAR,
        "listed": DependencyShape.LIST,
        "mapped": DependencyShape.DICT,
        "plain": None,
    }


def test_parameterised_key_annotation_is_detected():
    """RegistrationKey[T] is a dependency even when the value is unset.

    The generic parameter is documentation for readers and type checkers; it
    must not hide the field from dependency detection.
    """

    class Marker:
        pass

    class Parameterised(Configuration):
        scalar: Optional[RegistrationKey[Marker]] = None
        listed: Optional[list[RegistrationKey[Marker]]] = None
        mapped: Optional[dict[str, RegistrationKey[Marker]]] = None

    config = Parameterised()
    shapes = {
        name: config.dependency_shape(field_name=name, field=field)
        for name, field in config.fields.items()
    }
    assert shapes == {
        "scalar": DependencyShape.SCALAR,
        "listed": DependencyShape.LIST,
        "mapped": DependencyShape.DICT,
    }


def test_nested_containers_are_rejected():
    """Only one level of nesting is supported, and the error says so."""

    class NestedList(Configuration):
        children: list[list[RegistrationKey]] = []

    class NestedDict(Configuration):
        children: dict[str, list[RegistrationKey]] = {}

    for config_class in (NestedList, NestedDict):
        with pytest.raises(TypeError, match="Nested containers"):
            config_class().dependencies


def test_optional_key_is_still_a_dependency():
    """Optional[RegistrationKey] is a scalar dependency, not a container."""

    class OptionalDependency(Configuration):
        child: Optional[RegistrationKey] = None

    class UnionDependency(Configuration):
        child: RegistrationKey | None = None

    assert list(OptionalDependency().dependencies) == ["child"]
    assert list(UnionDependency().dependencies) == ["child"]


def test_plain_container_is_not_a_dependency():
    """Containers of ordinary values are left alone."""

    class PlainConfig(Configuration):
        numbers: list[int] = [1, 2]

    assert PlainConfig().dependencies == {}


def test_model_copy_without_update_preserves_instance_metadata():
    """A copy keeps per-instance metadata and stays isolated from its source.

    ``model_validate`` rebuilds metadata from the class, so the no-update path
    must not go through it.
    """
    config = ConfigWithVariants()
    config.meta["x"].variants = ["instance-only"]

    copied = config.model_copy(deep=True)
    assert copied.meta["x"].variants == ["instance-only"]

    copied.meta["x"].variants.append("copy-only")
    assert config.meta["x"].variants == ["instance-only"]


def test_model_copy_with_update_does_not_copy_instance_metadata():
    """The update path rebuilds metadata from the class, so it never copies it.

    Copying it was discarded work that grew with the number of variants, and
    made resolving one wide sweep quadratic in its width.
    """

    class Uncopyable:
        def __deepcopy__(self, memo):
            raise AssertionError("the instance metadata was deep-copied")

    config = ConfigWithVariants()
    config.meta["x"].variants = [Uncopyable()]

    copied = config.model_copy(update={"x": 2}, deep=True)

    assert copied.x == 2
    assert copied.meta["x"].variants == [2, 3]
    assert isinstance(config.meta["x"].variants[0], Uncopyable)


def test_model_copy_with_update_still_validates():
    """An update is validated: model_copy does not bypass field constraints."""
    with pytest.raises(pydantic.ValidationError):
        InvalidVariantConfig().model_copy(update={"x": 99})


def test_has_at_least_two_variants_skips_plain_fields():
    """Fields without variants are counted over, not counted."""

    class OneVariantAmongPlainFields(Configuration):
        plain: int = 1
        varied: int = Param(2, variants=[3])
        also_plain: int = 4

    assert OneVariantAmongPlainFields().has_at_least_two_variants is False
    assert ConfigWithMultipleVariants().has_at_least_two_variants is True


def test_misspelled_parameter_is_rejected():
    """A misspelled keyword must not silently fall back to the default."""

    class ModelConfig(Configuration):
        hidden_size: int = Param(64, ge=1)

    with pytest.raises(pydantic.ValidationError, match="hiden_size"):
        ModelConfig(hiden_size=128)


def test_assignment_is_validated():
    """Setting a value after construction goes through the same checks."""

    class ModelConfig(Configuration):
        hidden_size: int = Param(64, ge=1)
        dropout: float = Param(0.1, ge=0, lt=1)

    config = ModelConfig()
    with pytest.raises(pydantic.ValidationError):
        config.hidden_size = "sixteen"
    with pytest.raises(pydantic.ValidationError):
        config.dropout = 1.5
    config.dropout = 0.5
    assert config.dropout == 0.5


def test_override_inherits_description():
    """A subclass that only changes a default keeps the parent's description."""

    class ModelConfig(Configuration):
        hidden_size: int = Param(64, ge=1, description="Width of each layer.")
        name: str = Param(description="Model identifier.")

    class SmallConfig(ModelConfig):
        hidden_size: int = Param(16, ge=1)
        name: str = Param("small", description="Small model identifier.")

    class TinyConfig(SmallConfig):
        hidden_size: int = Param(4, ge=1)

    assert TinyConfig.model_fields["hidden_size"].description == "Width of each layer."
    assert TinyConfig.model_fields["name"].description == "Small model identifier."
    assert (
        TinyConfig.model_json_schema()["properties"]["hidden_size"]["description"]
        == "Width of each layer."
    )
    assert TinyConfig().hidden_size == 4


def test_override_inherits_constraints():
    """A subclass that only changes a default keeps the parent's constraints."""

    class ModelConfig(Configuration):
        hidden_size: int = Param(64, ge=1)
        dropout: float = Param(0.1, ge=0, lt=1)
        name: str = Param("base", min_length=2)

    class SmallConfig(ModelConfig):
        hidden_size: int = Param(16)
        dropout: float = 0.2
        name: str = Param("s", min_length=1)

    class TinyConfig(SmallConfig):
        hidden_size: int = Param(4)

    assert TinyConfig().values == {"hidden_size": 4, "dropout": 0.2, "name": "s"}
    for invalid in ({"hidden_size": 0}, {"dropout": 1.0}, {"name": ""}):
        with pytest.raises(pydantic.ValidationError):
            TinyConfig(**invalid)
    schema = TinyConfig.model_json_schema()["properties"]
    assert schema["hidden_size"]["minimum"] == 1

    class InvalidConfig(ModelConfig):
        hidden_size: int = Param(0)

    with pytest.raises(pydantic.ValidationError):
        InvalidConfig()


def test_override_drops_constraints_explicitly():
    """Naming a constraint as ``None`` leaves the field unconstrained."""

    class LossConfig(Configuration):
        coefficient: float = Param(1.0, ge=0, description="Weight.")

    class MaximizedConfig(LossConfig):
        coefficient: float = Param(-1.0, ge=None)

    class StrongerConfig(MaximizedConfig):
        coefficient: float = Param(-2.0)

    assert MaximizedConfig().coefficient == -1.0
    assert StrongerConfig().coefficient == -2.0
    assert MaximizedConfig.model_fields["coefficient"].description == "Weight."


def test_override_with_another_type_drops_constraints():
    """A new annotation redefines the field, so no constraint carries over."""

    class ModelConfig(Configuration):
        size: int = Param(64, ge=1)

    class NamedConfig(ModelConfig):
        size: str = Param("large")

    assert NamedConfig().size == "large"
    assert NamedConfig.model_fields["size"].metadata == []


class HeadsConfig(Configuration):
    hidden_size: int = Param(64, variants=[100])
    num_heads: int = Param(4, variants=[8])

    @condition
    def heads_divide_hidden_size(self) -> bool:
        """Every head gets the same share."""
        return self.hidden_size % self.num_heads == 0


def test_a_decorated_condition_holds_for_every_instance():
    """However the instance is created, unlike a condition added in ``default``."""
    assert HeadsConfig().validate_conditions().passed
    assert HeadsConfig._declared_conditions["heads_divide_hidden_size"].description == (
        "Every head gets the same share."
    )
    invalid = HeadsConfig(num_heads=5)
    for config in (
        invalid,
        invalid.model_copy(deep=True),
        HeadsConfig().model_copy(update={"num_heads": 5}),
    ):
        result = config.validate_conditions(strict=False)
        assert not result.passed
        assert result.error_message == "Condition heads_divide_hidden_size failed!"


def test_a_decorated_condition_is_inherited_and_replaced_by_name():
    class SmallConfig(HeadsConfig):
        hidden_size: int = Param(16)

        @condition
        def is_small(self) -> bool:
            return self.hidden_size < 32

    class AnyHeadsConfig(SmallConfig):
        def heads_divide_hidden_size(self) -> bool:
            return self.num_heads != 7

    assert list(SmallConfig._declared_conditions) == [
        "heads_divide_hidden_size",
        "is_small",
    ]
    assert not SmallConfig(num_heads=5).validate_conditions(strict=False).passed
    assert not SmallConfig(hidden_size=64).validate_conditions(strict=False).passed
    # Replaced without the decorator, and still evaluated.
    assert AnyHeadsConfig(num_heads=5).validate_conditions(strict=False).passed
    assert not AnyHeadsConfig(num_heads=7).validate_conditions(strict=False).passed
    # The parent is untouched.
    assert not HeadsConfig(num_heads=5).validate_conditions(strict=False).passed


def test_an_added_condition_stays_on_its_instance():
    config = HeadsConfig()
    config.add_condition(lambda c: False, name="never")

    assert not config.validate_conditions(strict=False).passed
    assert HeadsConfig().validate_conditions().passed
    assert list(HeadsConfig._declared_conditions) == ["heads_divide_hidden_size"]


def test_a_decorated_condition_reads_dependencies_during_resolution(reset_registry):
    """It rejects the failing combinations, and sees dependencies resolved."""

    class TaskConfig(Configuration):
        model: RegistrationKey = Param(RegistrationKey(name="model", namespace="cond"))

        @condition
        def model_is_not_small(self) -> bool:
            return self.model.hidden_size > 64

    Registry.register_configuration(HeadsConfig(), name="model", namespace="cond")
    Registry.register_configuration(TaskConfig(), name="task", namespace="cond")
    valid, invalid = Registry.dag_resolution()

    assert {(key.name, *sorted(key.tags)) for key in valid} == {
        ("model",),
        ("model", "num_heads=8"),
        ("model", "hidden_size=100"),
        ("task", "model.hidden_size=100"),
    }
    assert len(invalid) == 4
