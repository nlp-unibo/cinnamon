# Copyright (c) 2023-2026 Federico Ruggeri
# SPDX-License-Identifier: MIT
from __future__ import annotations

import copy
import inspect
import itertools
import logging
import re
import warnings
from collections.abc import Mapping
from dataclasses import dataclass
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    ClassVar,
    TypeVar,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    PydanticSchemaGenerationError,
    PydanticUndefinedAnnotation,
    PydanticUserError,
    model_validator,
)
from pydantic.fields import FieldInfo
from pydantic_core import PydanticUndefined
from typing_extensions import Self

import cinnamon.registry
from cinnamon.utility.dependencies import (
    DependencyShape,
    dependency_members,
    dependency_shape,
)
from cinnamon.utility.exceptions import (
    UnresolvedDependencyException,
    UnresolvedKeyTypeException,
    UnsupportedFieldTypeException,
    ValidationFailureException,
    ValidationResult,
)
from cinnamon.utility.registration import Tags

C = TypeVar("C", bound="Configuration")

Constructor = Callable[[Any], C]
Condition = Callable[["Configuration"], bool]

__all__ = ["Configuration", "C", "Param", "condition"]

logger = logging.getLogger(__name__)


@dataclass
class ConditionInfo:
    condition: Condition
    tags: Tags
    description: str | None = None

    # Here and in ``ParamMeta``, a direct copy avoids the generic ``deepcopy``
    # protocol, which dominated the time of resolution.
    def __deepcopy__(self, memo: dict[int, Any]) -> ConditionInfo:
        return ConditionInfo(
            condition=copy.deepcopy(self.condition, memo),
            tags=None if self.tags is None else set(self.tags),
            description=self.description,
        )


F = TypeVar("F", bound=Callable[[Any], bool])


def condition(func: F) -> F:
    """
    Declare a method of a ``Configuration`` as one of its conditions.

    .. code-block:: python

       class ModelConfig(Configuration):
           hidden_size: int = Param(64, ge=1)
           num_heads: int = Param(4, ge=1)

           @condition
           def heads_divide_hidden_size(self) -> bool:
               \"\"\"Every head gets the same share of the hidden size.\"\"\"
               return self.hidden_size % self.num_heads == 0

    The method name is the name of the condition, and the docstring its
    description. Every instance of the class and of its subclasses holds the
    condition, which is evaluated when :meth:`Configuration.add_condition` ones
    are. A subclass replaces it by defining a method of the same name, decorated
    or not.
    """
    func._cinnamon_condition = True  # type: ignore[attr-defined]
    return func


class ParamMeta:
    def __init__(
        self, tags: set[str], variants: list[Any], own_constraints: bool = False
    ):
        self.tags = tags
        self.variants = variants
        #: Whether ``Param`` named a constraint, even as ``None``. Such a field
        #: inherits none from the field it overrides.
        self.own_constraints = own_constraints

    def __deepcopy__(self, memo: dict[int, Any]) -> ParamMeta:
        return ParamMeta(
            tags=set(self.tags),
            variants=copy.deepcopy(self.variants, memo),
            own_constraints=self.own_constraints,
        )

    def __call__(self, schema: dict) -> None:
        pass


def Param(
    default: Any = PydanticUndefined,
    *,
    description: str | None = None,
    tags: set[str] | None = None,
    variants: list[Any] | None = None,
    **kwargs: Any,
) -> Any:
    return Field(
        default,
        description=description,
        json_schema_extra=ParamMeta(
            tags=tags or set(),
            variants=variants or [],
            own_constraints=not kwargs.keys().isdisjoint(FieldInfo.metadata_lookup),
        ),
        **kwargs,
    )


class FieldMetaProxy:
    """Navigates your metadata maps depending on context."""

    def __init__(self, source_dict: dict, is_instance: bool):
        self._source = source_dict
        self._is_instance = is_instance

    def __getattr__(self, field_name: str) -> ParamMeta:
        if field_name not in self._source:
            raise AttributeError(f"No field named '{field_name}'")

        if self._is_instance:
            return self._source[field_name]
        else:
            field_info = self._source[field_name]
            if field_info.json_schema_extra is None:
                field_info.json_schema_extra = ParamMeta(tags=set(), variants=[])
            return field_info.json_schema_extra

    def get(self, field_name: str) -> ParamMeta:
        """Allows dynamic string access via .get()"""
        try:
            return self.__getattr__(field_name)
        except AttributeError:
            raise KeyError(f"No field named '{field_name}'")

    def __getitem__(self, field_name: str) -> ParamMeta:
        """Allows dictionary bracket access: self.meta[field_name]"""
        return self.get(field_name)


class MetaDescriptor:
    """
    A descriptor that automatically distinguishes class-level vs instance-level access.
    """

    def __get__(self, instance: Any, owner: type[Any]) -> FieldMetaProxy:
        if instance is None:
            # Triggered by: MyConfig.meta.x.variants (Class context)
            return FieldMetaProxy(owner.model_fields, is_instance=False)
        else:
            # Triggered by: config.meta.x.variants (Instance context)
            return FieldMetaProxy(instance._instance_meta, is_instance=True)


if TYPE_CHECKING:  # pragma: no cover - type checkers only
    from pydantic._internal._model_construction import ModelMetaclass

    _ModelMetaclass = ModelMetaclass
else:
    #: Obtained from ``BaseModel`` rather than imported from
    #: ``pydantic._internal``: the same object, reached through public API only,
    #: so a move of that private module cannot break cinnamon at import time.
    #: Type checkers cannot follow ``type(BaseModel)`` as a base class, hence
    #: the TYPE_CHECKING branch above.
    _ModelMetaclass = type(BaseModel)

#: The pydantic error code for "this annotation is not a type I can schema".
_UNKNOWN_TYPE_CODE = "schema-for-unknown-type"


def _class_body_annotations(namespace: dict[str, Any]) -> dict[str, Any]:
    """Read a class body's annotations across Python versions.

    Python 3.14 (PEP 649) defers annotation evaluation: the namespace carries an
    ``__annotate_func__`` instead of a ready ``__annotations__`` dict. Calling it
    can raise when an annotation names something undefined, so failure just means
    "no annotations available" rather than an error.
    """
    annotations = namespace.get("__annotations__")
    if annotations:
        return annotations

    annotate = namespace.get("__annotate_func__") or namespace.get("__annotate__")
    if annotate is None:
        return {}
    try:
        return annotate(1)  # annotationlib.Format.VALUE
    except Exception:  # pragma: no cover - defensive, unresolvable annotations
        return {}


def _offending_field(namespace: dict[str, Any], field_type: str | None) -> str | None:
    """Best-effort: name the annotation pydantic choked on."""
    if field_type is None:
        return None

    for field_name, annotation in _class_body_annotations(namespace).items():
        module = getattr(annotation, "__module__", None)
        qualname = getattr(annotation, "__qualname__", None)
        if module and qualname and f"{module}.{qualname}" == field_type:
            return field_name
        # `from __future__ import annotations` leaves the annotation as source
        # text, so fall back to matching the bare class name.
        if isinstance(annotation, str) and annotation == field_type.rsplit(".", 1)[-1]:
            return field_name
    return None


def _unresolved_key_field(cls: type[BaseModel]) -> tuple[str, str] | None:
    """Name the key field whose type parameter left ``cls`` incomplete.

    Returns the field and the undefined name, or ``None`` when the undefined
    name sits outside every ``RegistrationKey[...]`` annotation.
    """
    try:
        cls.model_rebuild(raise_errors=True)
    except PydanticUndefinedAnnotation as error:
        undefined = str(error.name)  # NameError types it Optional; pydantic sets it
    else:  # pragma: no cover - defined between the failed build and this one
        return None

    pattern = re.compile(rf"RegistrationKey\[.*\b{re.escape(undefined)}\b")
    for field_name, field in cls.model_fields.items():
        annotation = field.annotation
        text = getattr(annotation, "__forward_arg__", None) or repr(annotation)
        if pattern.search(text):
            return field_name, undefined
    return None


class ConfigurationMeta(_ModelMetaclass):
    """Turns pydantic's "unknown type" error into cinnamon's explanation.

    Only that one error code is intercepted; every other schema problem is left
    to pydantic, whose messages for those are good.
    """

    def __new__(
        mcs,
        name: str,
        bases: tuple[type, ...],
        namespace: dict[str, Any],
        **kwargs: Any,
    ) -> type:
        try:
            return super().__new__(mcs, name, bases, namespace, **kwargs)
        except PydanticSchemaGenerationError as error:
            if getattr(error, "code", None) != _UNKNOWN_TYPE_CODE:
                raise
            match = re.search(r"schema for <class '([^']+)'>", str(error))
            field_type = match.group(1) if match else None
            raise UnsupportedFieldTypeException(
                configuration_name=name,
                field_type=field_type,
                field_name=_offending_field(namespace, field_type),
            ) from error


class Configuration(BaseModel, metaclass=ConfigurationMeta):
    """
    A Configuration specifies the parameters of a Component.
    Configurations store parameters and allow flow control via conditions.
    """

    _conditions: dict[str, ConditionInfo] = PrivateAttr(default_factory=dict)
    _expanded: bool = PrivateAttr(default=False)

    # ignore this variable during serialization
    _instance_meta: dict[str, ParamMeta] = PrivateAttr(default_factory=dict)

    meta: ClassVar[MetaDescriptor] = MetaDescriptor()

    #: The methods decorated with ``condition``, by name.
    _declared_conditions: ClassVar[dict[str, ConditionInfo]] = {}

    model_config = ConfigDict(
        validate_default=True, validate_assignment=True, extra="forbid"
    )

    def __init__(self, /, **data: Any) -> None:
        try:
            super().__init__(**data)
        except PydanticUserError as error:
            if error.code != "class-not-fully-defined":
                raise
            unresolved = _unresolved_key_field(type(self))
            if unresolved is None:
                raise
            raise UnresolvedKeyTypeException(
                type(self).__name__, *unresolved
            ) from error

    def model_post_init(self, __context: Any) -> None:
        """Runs automatically right after Pydantic instantiates an object."""
        instance_map = {}
        for field_name, field_info in self.fields.items():
            extra = field_info.json_schema_extra or ParamMeta(tags=set(), variants=[])
            instance_map[field_name] = copy.deepcopy(extra)

        # Safely assign to our private attribute using object.__setattr__
        object.__setattr__(self, "_instance_meta", instance_map)
        self._conditions.update(self._declared_conditions)

    @classmethod
    def retrieve(
        cls: type[C],
        registration_key: cinnamon.registry.Registration | None = None,
        name: str | None = None,
        namespace: str | None = None,
        tags: Tags = None,
    ) -> C:
        """
        Syntactic sugar for retrieving a `Configuration` from a
        ``RegistrationKey`` in implicit format.

        Args:
            registration_key: the ``RegistrationKey`` used to register the
                ``Configuration`` class.
            name: the ``name`` field of ``RegistrationKey``
            tags: the ``tags`` field of ``RegistrationKey``
            namespace: the ``namespace`` field of ``RegistrationKey``

        Returns:
            A ``Configuration`` instance

        Raises:
            ``InvalidConfigurationTypeException``: if there's a mismatch
                between the ``Configuration`` class used
            during registration and the type of the built ``Configuration``
            instance using the registered
            ``constructor`` method (see ``ConfigurationInfo`` arguments).
        """
        config: Configuration = cinnamon.registry.Registry.retrieve_configuration(
            registration_key=registration_key, name=name, tags=tags, namespace=namespace
        )
        if not isinstance(config, cls):
            raise RuntimeError(
                f"The instantiated config is not an instance of {cls}."
                f" Got {config.__class__.__name__}"
            )

        return config

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)

        # The names come from every base and the functions from this class, so an
        # override that is not decorated still replaces the condition rather than
        # silently removing it. Base classes come first.
        names = dict.fromkeys(
            name
            for base in reversed(cls.__mro__)
            for name, value in vars(base).items()
            # Pydantic's placeholders in an incomplete class rebuild it when read.
            if inspect.isfunction(value)
            and getattr(value, "_cinnamon_condition", False)
        )
        cls._declared_conditions = {
            name: ConditionInfo(
                condition=getattr(cls, name),
                description=inspect.getdoc(getattr(cls, name)),
                tags=None,
            )
            for name in names
        }

        inherited = False
        for field_name, field_info in cls.model_fields.items():
            if field_info.json_schema_extra is None:
                field_info.json_schema_extra = ParamMeta(tags=set(), variants=[])
            # An override that only changes the default keeps the description
            # and the constraints of the nearest base declaring the field.
            base_field = next(
                (
                    base.model_fields[field_name]
                    for base in cls.__mro__[1:]
                    if issubclass(base, BaseModel) and field_name in base.model_fields
                ),
                None,
            )
            if base_field is None:
                continue
            if field_info.description is None and base_field.description is not None:
                field_info.description = base_field.description
                inherited = True
            # A constraint of its own, or another type, redefines the range.
            # ``ge=None`` counts as one, and leaves the field unconstrained.
            own_constraints = getattr(
                field_info.json_schema_extra, "own_constraints", False
            )
            if (
                not own_constraints
                and not field_info.metadata
                and base_field.metadata
                and field_info.annotation == base_field.annotation
            ):
                field_info.metadata = list(base_field.metadata)
                inherited = True
        if inherited:
            # The schema was generated before this hook ran.
            cls.model_rebuild(force=True, raise_errors=False)

    @model_validator(mode="after")
    def validate_variants(self) -> Self:
        if not self.has_variants:
            return self

        for field_name, field_info in self.fields.items():
            field_variants = self.meta[field_name].variants
            if not field_variants:
                continue

            default_value = field_info.default
            if (
                default_value is PydanticUndefined
                or field_info.default_factory is not None
            ):
                continue  # required fields have no default to check

            if default_value in field_variants:
                raise ValueError(
                    f"Default value '{default_value}' for field '{field_name}' "
                    f"is also reported in variants. This is not allowed."
                )
        return self

    def model_copy(
        self, *, update: Mapping[str, Any] | None = None, deep: bool = False
    ) -> Self:
        """
        Copy this configuration, validating any values supplied via *update*.

        ``BaseModel.model_copy`` does not run validators, so an ``update`` has to
        be pushed back through ``model_validate`` -- that round-trip is what lets
        ``Registry.expand_configuration`` reject invalid variants. With no update
        there are no unvalidated values, and the round-trip costs roughly 4x a
        plain deep copy on the hottest call in ``Registry.build``, so it is
        skipped.

        The two paths differ in one visible way: ``model_validate`` rebuilds
        ``_instance_meta`` from the *class* defaults, discarding per-instance
        metadata, whereas the no-update path keeps pydantic's copy of it
        (isolated when ``deep``, shared otherwise). Preserving is the expected
        behaviour for a copy; the update path keeps the reset because the
        registry's DAG construction depends on variant metadata coming from the
        class.
        """
        if update is None:
            validated = super().model_copy(deep=deep)
        else:
            # ``model_validate`` below rebuilds ``_instance_meta`` from the class,
            # so a deep copy of this instance's metadata would be discarded unread.
            # It is also the expensive part: a configuration whose dependency
            # derives N keys holds those N keys as variants, and every one of its
            # N derived copies used to copy all of them, which made resolution
            # quadratic in N. The memo maps the metadata to an empty dict instead;
            # field values and conditions are deep-copied exactly as before.
            source = (
                copy.deepcopy(self, {id(self._instance_meta): {}}) if deep else self
            )
            model_copy = super(Configuration, source).model_copy(update=update)
            validated = self.model_validate(model_copy.model_dump(mode="python"))

        # propagate private attributes that model_validate doesn't touch
        conditions = copy.deepcopy(self._conditions) if deep else dict(self._conditions)
        object.__setattr__(validated, "_conditions", conditions)
        object.__setattr__(validated, "_expanded", self._expanded)

        return validated

    def dependency_shape(
        self, field_name: str, field: FieldInfo
    ) -> DependencyShape | None:
        """
        Classify *field* as a scalar, list or dict dependency, or ``None``.

        See ``cinnamon.utility.dependencies`` for the supported shapes.
        """
        return dependency_shape(
            field_name=field_name,
            annotation=field.annotation,
            value=getattr(self, field_name),
        )

    def is_dependency(self, field_name: str, field: FieldInfo) -> bool:
        """
        Report whether *field* declares a dependency on another registration.

        A dependency is a ``RegistrationKey`` (or ``Configuration``) field, a
        ``list`` of them, or a ``dict`` of them keyed by string -- optionally
        wrapped in ``Optional[...]``. Nested containers raise ``TypeError``.
        """
        return self.dependency_shape(field_name=field_name, field=field) is not None

    @property
    def expanded(self) -> bool:
        return self._expanded

    @expanded.setter
    def expanded(self, expanded: bool) -> None:
        """Set the expanded flag."""
        self._expanded = expanded

    @property
    def fields(self) -> dict[str, FieldInfo]:
        return self.__class__.model_fields

    @property
    def values(self) -> dict[str, Any]:
        return {
            field_name: getattr(self, field_name)
            for field_name, field in self.fields.items()
        }

    @property
    def dependencies(self) -> dict[str, Any]:
        """
        Map every dependency field to its value, container shape intact.

        Values are whatever the field holds: a single ``RegistrationKey``, a
        ``list`` of them, a ``dict`` of them, or ``None`` for an unset optional
        dependency. Use ``cinnamon.utility.dependencies.iter_dependency_keys``
        to walk the keys without caring which.
        """
        return {
            field_name: getattr(self, field_name)
            for field_name, field in self.fields.items()
            if self.is_dependency(field_name=field_name, field=field)
        }

    def add_condition(
        self,
        condition: Condition,
        name: str,
        description: str | None = None,
        tags: Tags = None,
    ):
        """
        Adds a condition to be validated.

        Args:
            condition: a function that receives as input the current
                ``Configuration`` instance and returns a boolean.
            name: unique identifier.
            description: a string description for readability purposes.
            tags: a set of string tags to mark the condition with metadata.

        Warns:
            ``RuntimeWarning``: if the provided `name` already exists in the
                Configuration instance. The new condition replaces the old one.
        """
        if name in self._conditions:
            warnings.warn(
                f"Condition with name {name} already exists! Overwriting...",
                RuntimeWarning,
            )

        self._conditions[name] = ConditionInfo(
            condition=condition, description=description, tags=tags
        )

    def validate_conditions(self, strict: bool = True) -> ValidationResult:
        """
        Validates all provided conditions related to the ``Configuration`` instance.

         Args:
             strict: if True, a failed validation process will raise
                 ``InvalidConfigurationException``

         Returns:
             A ``ValidationResult`` that stores the boolean result of the validation
             process along with an error message if the result is ``False``.

         Raises:
             ``ValidationFailureException``: if ``strict = True`` and the validation
                 process failed
        """

        # ``dependency_members`` and not ``isinstance(dependency, ...)``: it
        # yields a scalar dependency as itself, a list's or dict's members one
        # by one, and nothing at all for an unset optional one. Recursing only
        # into scalars left every child of a list or dict dependency
        # unvalidated, so the registry removed an invalid child while its
        # parent stayed valid and went on pointing at a key that no longer
        # resolved.
        for dependency in self.dependencies.values():
            for member in dependency_members(dependency):
                if isinstance(member, Configuration):
                    child_validation = member.validate_conditions(strict=strict)
                    if not child_validation.passed:
                        return child_validation

        return self._validate_own_conditions(strict=strict)

    def _validate_own_conditions(self, strict: bool = True) -> ValidationResult:
        """
        Validates the conditions of this ``Configuration`` only.

        Resolution calls it directly. It checks every dependency before the
        configurations that use it, and resolves dependencies one level deep, so
        the conditions of a dependency would see the keys of its own dependencies.
        """
        for condition_name, condition_info in self._conditions.items():
            try:
                passed = condition_info.condition(self)
            except AttributeError as error:
                if not isinstance(error.obj, cinnamon.registry.RegistrationKey):
                    raise
                raise UnresolvedDependencyException(
                    condition_name=condition_name,
                    source=self.__class__.__name__,
                    attribute=error.name,
                    registration_key=error.obj,
                ) from error

            if not passed:
                validation_result = ValidationResult(
                    passed=False,
                    error_message=f"Condition {condition_name} failed!",
                    source=self.__class__.__name__,
                )
                if strict:
                    raise ValidationFailureException(
                        validation_result=validation_result
                    )

                return validation_result

        return ValidationResult(passed=True, source=self.__class__.__name__)

    @classmethod
    def default(cls: type[C]) -> C:
        """
        Returns the default ``Configuration`` instance.

        Returns:
            ``Configuration`` instance.
        """
        return cls()

    @property
    def has_variants(self) -> bool:
        return any(self.meta[field_name].variants for field_name in self.fields)

    @property
    def has_at_least_two_variants(self) -> bool:
        field_with_variants = 0
        for field_name in self.fields:
            if self.meta[field_name].variants:
                field_with_variants += 1
                if field_with_variants >= 2:
                    return True
        return False

    @property
    def variants(
        self,
    ) -> list[dict[str, dict[str, Any]]]:
        """
        Computes all unique combinations of a configuration's fields along
        with their indices.
        The baseline/default value always gets index 0.
        Subsequent unique variants get an increasing index (1, 2, ...).
        """
        field_choices = {}

        if not self.has_variants:
            return []

        for field_name in self.fields.keys():
            current_value = getattr(self, field_name)
            variants = self.meta[field_name].variants or []

            field_choices[field_name] = [
                (item, idx + 1) for idx, item in enumerate(variants)
            ]
            # Index 0 is the field's current value. For a single-field config it
            # is the all-zero combination that gets filtered out below, so the
            # result is the same either way -- inserting unconditionally keeps
            # the two cases from diverging.
            field_choices[field_name].insert(0, (current_value, 0))

        # Unpack keys and their list of (value, index) tuples
        keys = list(field_choices.keys())
        value_lists = list(field_choices.values())

        combinations = []
        # ((val_x, idx_x), (val_y, idx_y), ...)
        for combination_tuple in itertools.product(*value_lists):
            combo_values = {}
            combo_indexes = {}

            for key, (val, idx) in zip(keys, combination_tuple):
                combo_values[key] = val
                combo_indexes[key] = idx

            # exclude default configuration
            if sum(list(combo_indexes.values())) == 0:
                continue

            combinations.append({"values": combo_values, "indexes": combo_indexes})

        return combinations
