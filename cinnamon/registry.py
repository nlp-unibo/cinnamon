# Copyright (c) 2023-2026 Federico Ruggeri
# SPDX-License-Identifier: MIT
from __future__ import annotations

import ast
import functools
import importlib.util
import itertools
import logging
import os
import pickle
import re
import sys
import types
import typing
from collections.abc import ItemsView, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from logging import getLogger
from pathlib import Path
from typing import (
    Any,
    Callable,
    Dict,
    Generic,
    Iterable,
    List,
    Set,
    Tuple,
    TypeVar,
    Union,
    cast,
)

import networkx as nx
import pydantic
from pydantic import GetCoreSchemaHandler
from pydantic_core import core_schema

import cinnamon.configuration
from cinnamon.utility.configuration import batched
from cinnamon.utility.dependencies import (
    DependencyShape,
    dependency_members,
    iter_dependency_keys,
    map_dependency_keys,
)
from cinnamon.utility.exceptions import (
    AlreadyExpandedException,
    AlreadyRegisteredException,
    ComponentModuleConflictException,
    DisconnectedGraphException,
    DuplicateNamespaceException,
    InvalidDirectoryException,
    NamespaceNotFoundException,
    NotADAGException,
    NotBoundException,
    NotExpandedException,
    NotRegisteredException,
    UnserializableRuntimeException,
    VariantKeyCollisionException,
)
from cinnamon.utility.registration import (
    TAGGABLE_TYPES,
    NamespaceExtractor,
    Tags,
    import_class_from_string,
    locate_module,
    match_name,
    match_namespace,
    match_tags,
    qualified_package,
)
from cinnamon.utility.sanity import check_directory, time_it
from cinnamon.utility.suggestions import suggest_keys

logger = getLogger(__name__)

Constructor = Callable[[], "cinnamon.configuration.Configuration"]
T = TypeVar("T")

__all__ = [
    "Namespace",
    "RegistrationKey",
    "register",
    "register_method",
    "register_class",
    "setup",
    "Registry",
    "Registration",
    "json_default",
]


class RegistrationKey(Generic[T]):
    """
    Compound key used for registration.
    """

    # Declared for type checkers and IDEs. These are assigned through
    # ``object.__setattr__`` in ``__init__`` to bypass the immutability guard in
    # ``__setattr__``; without the annotations they are invisible to static
    # analysis even though every caller reads them.
    name: str
    namespace: str
    tags: frozenset[str]

    #: Free-form documentation for the key.
    description: str | None
    #: Why a key was rejected, filled in by resolution for invalid keys.
    metadata: str | None
    #: Internal markers such as ``__runnable``; not part of the key's identity.
    special_tags: set[str]

    _IMMUTABLE = frozenset({"name", "namespace", "tags"})

    KEY_VALUE_SEPARATOR: str = "="
    ATTRIBUTE_SEPARATOR: str = "--"
    HIERARCHY_SEPARATOR: str = "."
    MAX_TAGS_PER_LINE: int = 6

    #: Parses the string form. Anchored on the attribute names rather than
    #: splitting on ``--``: a tag may legitimately contain the separator, and
    #: splitting cut ``['a--b']`` in half and then failed to evaluate it.
    _STRING_FORMAT = re.compile(
        r"name=(?P<name>.*?)"
        r"(?:--tags=(?P<tags>\[.*\]))?"
        r"--namespace=(?P<namespace>.*)"
    )

    def __init__(
        self,
        name: str,
        namespace: str | None = None,
        tags: Tags = None,
        description: str | None = None,
        metadata: str | None = None,
        special_tags: Tags = None,
    ):
        """

        Args:
            name: A general identifier of the ``Configuration`` being registered.
            namespace: The namespace is a high-level identifier used to distinguish
            macro groups of registered Configuration. For example, a group of models
            may be implemented in Tensorflow and another one in Torch.
            You can distinguish between these two groups by specifying two distinct
            namespaces. Additionally, the namespace can also be used to
            distinguish among multiple users' registrations.
            In this case, the recommended naming convention is like the
            Huggingface's one: ``user/namespace``.
            tags: metadata for quick inspection of a registered ``Configuration``.
            In the case of ``Configuration`` with the same name and namespace
            (e.g., multiple models implemented by the same user), tags are used
            to distinguish among them.
            description: natural language description of a ``RegistrationKey``.
            metadata: optionally contains information about the invalidity of the
                ``RegistrationKey``
            special_tags: set of special tags for internal use.
        """

        namespace = namespace if namespace is not None else "default"
        tags = frozenset(tags) if tags is not None else frozenset()
        self._reject_reserved_separator(name=name, namespace=namespace, tags=tags)

        object.__setattr__(self, "name", name)
        object.__setattr__(self, "namespace", namespace)
        object.__setattr__(self, "tags", tags)

        self.description = description
        self.metadata = metadata
        # Copied, not aliased: ``from_variant`` passes the parent's set straight
        # through, so sharing the object would make every key derived from a
        # common ancestor mutate together.
        self.special_tags = set(special_tags) if special_tags is not None else set()

        self._hash = hash(str(self))

    @classmethod
    def _reject_reserved_separator(
        cls, name: str, namespace: str, tags: "frozenset[str]"
    ) -> None:
        """
        Refuse components containing the attribute separator.

        ``str(key)`` joins the three components with ``--``, and a component
        containing it makes the result ambiguous: a key named ``x--tags=['a']``
        with no tags produces exactly the same string as a key named ``x`` with
        the tag ``a``. No parser can tell those apart, so the only way to keep
        the string form total is to keep the separator out of the components.

        Note that a *single* hyphen is fine -- ``tf-idf`` is a perfectly good
        tag. So are ``=`` and ``.``, which variant expansion generates itself
        (``weight=2.0``, ``loss.weight=2.0``).
        """
        separator = cls.ATTRIBUTE_SEPARATOR
        offenders = []
        if separator in name:
            offenders.append(f"name '{name}'")
        if separator in namespace:
            offenders.append(f"namespace '{namespace}'")
        offenders += [f"tag '{tag}'" for tag in sorted(tags) if separator in tag]

        if offenders:
            raise ValueError(
                f"{', '.join(offenders)} contains '{separator}', which separates "
                f"the parts of a key's string form and cannot appear inside one. "
                f"A single '-' is fine, as are '=' and '.'."
            )

    def __setattr__(self, attr: str, value: Any) -> None:
        if attr in RegistrationKey._IMMUTABLE:
            raise AttributeError(
                f"RegistrationKey.{attr!r} is immutable and cannot be reassigned."
            )
        super().__setattr__(attr, value)

    @classmethod
    def _validate(cls, value: Any) -> "RegistrationKey[Any]":
        """Accept a key as-is, or parse one from its canonical string form.

        Anything else raises ``ValueError`` rather than being coerced through
        ``str()``. That matters inside a union such as
        ``RegistrationKey | list[RegistrationKey]``: pydantic only falls through
        to the next member when this one reports a validation failure, so a
        blanket ``str()`` coercion would swallow the list and then die parsing
        its repr.
        """
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            return cls.from_string(value)
        raise ValueError(
            f"Cannot build a {cls.__name__} from {type(value).__name__}; "
            f"expected a {cls.__name__} or its string form."
        )

    def __class_getitem__(cls, item: Any) -> Any:
        """Keep a string type parameter as text.

        ``RegistrationKey["pkg.heads.Head"]`` names the expected component by
        its dotted import path, the same form as a component binding, so a
        configuration module does not import the component module to annotate
        a key. Typing would wrap the string in a ``ForwardRef``, which pydantic
        tries to resolve and cannot. Nothing reads the parameter at run time:
        validation ignores it and dependency detection reads only the origin.

        ``typing._GenericAlias`` is private. The public ``types.GenericAlias``
        converts a string argument to a ``ForwardRef`` on Python 3.11 and later.
        """
        if isinstance(item, str):
            return typing._GenericAlias(cls, (item,))  # type: ignore[attr-defined]
        return super().__class_getitem__(item)  # type: ignore[misc]

    @classmethod
    def __get_pydantic_core_schema__(
        cls, source_type: Any, handler: GetCoreSchemaHandler
    ):
        return core_schema.no_info_plain_validator_function(
            function=cls._validate,
            serialization=core_schema.plain_serializer_function_ser_schema(
                function=str, return_schema=core_schema.str_schema(), when_used="json"
            ),
        )

    def __hash__(self) -> int:
        return self._hash

    def __setstate__(self, state: Dict[str, Any]) -> None:
        """Recompute the cached hash when unpickled or copied.

        String hashes differ between processes, so a pickled hash is stale in any
        process with another seed: an equal key created there would not be found
        in a runtime installed from another process.
        """
        self.__dict__.update(state)
        self._hash = hash(str(self))

    def __deepcopy__(self, memo: Dict[int, Any]) -> RegistrationKey[T]:
        """Copy the key without the generic, much slower, ``deepcopy`` protocol.

        Resolution copies every key a configuration holds. All attributes are
        immutable except ``special_tags``.
        """
        copied = object.__new__(type(self))
        copied.__dict__.update(self.__dict__)
        copied.special_tags = set(self.special_tags)
        memo[id(self)] = copied
        return copied

    def __str__(self) -> str:
        to_return = [f"name{self.KEY_VALUE_SEPARATOR}{self.name}"]

        if self.tags:
            tags = sorted(self.tags)
            to_return.append(
                f"{self.ATTRIBUTE_SEPARATOR}tags{self.KEY_VALUE_SEPARATOR}{tags}"
            )

        to_return.append(
            f"{self.ATTRIBUTE_SEPARATOR}namespace{self.KEY_VALUE_SEPARATOR}{self.namespace}"
        )
        return "".join(to_return)

    def __repr__(self) -> str:
        return (
            f"{RegistrationKey.__name__}(name={self.name}, namespace={self.namespace},"
            f" tags={self.tags}, description={self.description})"
        )

    def check_name(self, name: str) -> bool:
        return self.name == name

    def check_tags(self, tags: Tags) -> bool:
        # ``self.tags`` is normalised to a frozenset in __init__ and is never
        # None, so only the incoming value needs guarding.
        return tags is not None and self.tags == tags

    def check_namespace(self, namespace: str) -> bool:
        # ``self.namespace`` defaults to "default" in __init__ and is never None.
        return namespace is not None and self.namespace == namespace

    def __eq__(self, other) -> bool:
        if other is None or not isinstance(other, RegistrationKey):
            return False

        return (
            self.check_name(other.name)
            and self.check_tags(other.tags)
            and self.check_namespace(other.namespace)
        )

    @property
    def compound_tags(self):
        return {tag for tag in self.tags if self.KEY_VALUE_SEPARATOR in tag}

    @property
    def hierarchy_tags(self):
        return {tag for tag in self.tags if self.HIERARCHY_SEPARATOR in tag}

    def sanitize_variant_tag(
        self, param_name: str, param_index: int, param_value: Any
    ) -> str:
        if isinstance(param_value, tuple(TAGGABLE_TYPES)):
            sanitized_tag = f"{param_name}{self.KEY_VALUE_SEPARATOR}{param_value}"
        else:
            variant_value = f"variant-{param_index}"
            sanitized_tag = f"{param_name}{self.KEY_VALUE_SEPARATOR}{variant_value}"

        return sanitized_tag

    def from_variant(
        self,
        variant_kwargs: Dict[str, Any],
        variant_indexes: Dict[str, int] | None = None,
    ) -> RegistrationKey[T]:
        variant_tags = []
        variant_indexes = (
            {key: 1 for key in variant_kwargs}
            if variant_indexes is None
            else variant_indexes
        )
        for param_name, variant_value in variant_kwargs.items():
            if variant_indexes[param_name] == 0:
                continue

            if isinstance(variant_value, RegistrationKey):
                # The recursive approach of dag resolution ensures tag hierarchy
                for tag in variant_value.tags:
                    variant_tags.append(f"{param_name}{self.HIERARCHY_SEPARATOR}{tag}")
            else:
                variant_tags.append(
                    self.sanitize_variant_tag(
                        param_name=param_name,
                        param_index=variant_indexes[param_name],
                        param_value=variant_value,
                    )
                )

        return RegistrationKey[T](
            name=self.name,
            tags=self.tags.union(set(variant_tags)),
            namespace=self.namespace,
            special_tags=self.special_tags,
            description=self.description,
            metadata=self.metadata,
        )

    def from_tags_simplification(self, tags: Tags) -> RegistrationKey[T]:
        """
        Builds a new ``RegistrationKey`` from current instance
        by removing provided tags.

        Args:
            tags: a Tag set containing tags to remove

        Returns:
            A ``RegistrationKey`` instance that is the same as the current instance
            but with ``tags`` removed.

        """
        tags = tags or set()
        remaining_tags = self.tags.difference(tags)
        return RegistrationKey[T](
            name=self.name,
            tags=remaining_tags,
            namespace=self.namespace,
            description=self.description,
            special_tags=self.special_tags,
            metadata=self.metadata,
        )

    @classmethod
    def from_string(cls, string_format: str) -> RegistrationKey[Any]:
        """
        Parses a ``RegistrationKey`` instance from its string format.

        Args:
            string_format: the string format of a ``RegistrationKey`` instance.

        Returns:
            The corresponding parsed ``RegistrationKey`` instance
        """

        match = cls._STRING_FORMAT.fullmatch(string_format)
        if match is None:
            logger.error(
                f"Failed parsing registration key from string: {string_format}"
            )
            raise ValueError(
                f"'{string_format}' is not a registration key. Expected "
                f"name=<name>[--tags=[...]]--namespace=<namespace>."
            )

        raw_tags = match.group("tags")
        try:
            tags = set(ast.literal_eval(raw_tags)) if raw_tags is not None else None
        except (ValueError, SyntaxError) as error:
            logger.error(f"Failed parsing registration key tags: {string_format}")
            raise ValueError(
                f"Could not read the tags of '{string_format}': {error}"
            ) from error

        return RegistrationKey[Any](
            name=match.group("name"),
            tags=tags,
            namespace=match.group("namespace"),
        )

    @classmethod
    def parse(
        cls,
        registration_key: Registration | None = None,
        name: str | None = None,
        namespace: str | None = None,
        tags: Tags = None,
    ) -> RegistrationKey[Any]:
        """
        Parses a given ``RegistrationKey`` instance.
        If the given ``registration_key`` is in its string format, it is converted
        to ``RegistrationKey`` instance

        Args:
            registration_key: a ``RegistrationKey`` instance in its class instance
                or string format
            name: the ``name`` field of ``RegistrationKey``
            namespace: the ``namespace`` field of ``RegistrationKey``
            tags: the ``tags`` field of ``RegistrationKey``

        Returns:
            The parsed ``RegistrationKey`` instance
        """

        if registration_key is None and name is None:
            raise AttributeError("Expected either a registration key or its arguments")

        if isinstance(registration_key, RegistrationKey):
            return registration_key
        elif isinstance(registration_key, str):
            registration_key = RegistrationKey.from_string(
                string_format=registration_key
            )
        else:
            if name is None:
                raise AttributeError("Expected at least a registration key name")

            registration_key = RegistrationKey[Any](
                name=name,
                tags=set(tags) if tags is not None else tags,
                namespace=namespace,
            )

        return registration_key

    def match(self, key: RegistrationKey, tags: Tags) -> bool:
        return self.tags.intersection(key.tags) == tags

    def to_dict(self) -> Dict[str, Any]:
        """
        The key as plain JSON-compatible data.

        ``{"name": ..., "namespace": ..., "tags": [...]}``, with tags sorted so
        the result is stable across runs and comparable byte for byte.

        Only the three components that make up the key's identity are included
        -- ``description`` and ``metadata`` annotate a key rather than identify
        it, and two keys differing only in those are equal.

        Prefer this to the string form for anything that has to survive a round
        trip: the string form has to be parsed back out of a single line, while
        this cannot be ambiguous no matter what a tag contains.
        """
        return {
            "name": self.name,
            "namespace": self.namespace,
            "tags": sorted(self.tags),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RegistrationKey[Any]:
        """Rebuild a key from :meth:`to_dict` output."""
        try:
            name = data["name"]
        except KeyError as error:
            raise ValueError(
                f"A registration key needs a name. Got: {dict(data)}"
            ) from error

        tags = data.get("tags")
        return RegistrationKey[Any](
            name=name,
            namespace=data.get("namespace"),
            tags=set(tags) if tags is not None else None,
        )

    def to_pretty_string(self) -> str:
        # batched() takes a chunk *size*, so pass the per-line budget directly;
        # handing it the chunk count produced MAX_TAGS_PER_LINE lines of
        # len(tags) / MAX_TAGS_PER_LINE tags each -- the transpose of the intent.
        splits = batched(sorted(self.tags), RegistrationKey.MAX_TAGS_PER_LINE)
        tags = "\n                      ".join(", ".join(item) for item in splits)

        return (
            f"[\n"
            f"                name: {self.name}\n"
            f"                tags: {tags}\n"
            f"                namespace: {self.namespace}\n"
            f"            ]\n        "
        )


class Namespace(str):
    """
    A namespace that builds the keys registered into it.

    A project declares one, ``NAMESPACE = Namespace("myproject")``, and writes
    each key once, ``FR = NAMESPACE.key("model", "fr")``. ``register_class``
    and ``register_method`` then take that key, so the name, the tags and the
    namespace are never restated next to the configuration.

    ``Registry.build`` reads namespaces before importing anything, so the
    constructor must receive a string literal, bound to a module-level name.
    A ``Namespace`` is a ``str``, so it also fits the ``namespace=`` argument
    of every registration.
    """

    def key(
        self, name: str, *tags: str, description: str | None = None
    ) -> RegistrationKey[Any]:
        return RegistrationKey(
            name=name, tags=set(tags), namespace=str(self), description=description
        )


def json_default(value: Any) -> Any:
    """
    ``default=`` hook that teaches :mod:`json` about registration keys.

    A class cannot make itself serializable to :func:`json.dumps` -- the encoder
    dispatches on a fixed set of types and consults ``default`` only for what it
    does not recognise. So this is the hook rather than a method::

        json.dumps({"losses": [key_a, key_b]}, default=json_default)

    Keys become the mapping from :meth:`RegistrationKey.to_dict`, whatever they
    are nested inside. Anything else is passed on to the normal ``TypeError``,
    so unrelated unserializable objects still fail where they should.

    Inside a ``Configuration`` none of this is needed: pydantic already knows how
    to serialize a key, and ``config.model_dump_json()`` writes its string form.
    """
    if isinstance(value, RegistrationKey):
        return value.to_dict()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


class DeclarationSite:
    """Where a buffered registration was declared. Set by :func:`_buffer`."""

    file: str
    line: int
    module_globals: Dict[str, Any]


class BufferedRegistration(DeclarationSite):
    def __init__(
        self,
        func: Callable,
        key: RegistrationKey[Any],
        component: str | None = None,
        run_method: str | None = None,
        build_dependencies: BuildDependencies = False,
    ):
        self.func = func
        self.key = key
        self.component = component
        self.run_method = run_method
        self.build_dependencies = build_dependencies

    def config(self) -> cinnamon.configuration.Configuration:
        """Build the configuration by calling the method that was decorated.

        A decorator sees the function, not the class it will end up on, so the
        class is found back through the qualified name: the first part is
        looked up in the *decorated function's* globals rather than in the
        module being executed, because a configuration script that imports a
        sibling buffers that sibling's registrations too, and those classes are
        defined over there. The rest of the qualified name is then walked, so a
        configuration nested inside another class is found as well.
        """
        qual_parts = self.func.__qualname__.split(".")
        owner = self.func.__globals__[qual_parts[0]]
        for attribute in qual_parts[1:-1]:
            owner = getattr(owner, attribute)
        return getattr(owner, qual_parts[-1])()


class BufferedClassRegistration(DeclarationSite):
    """A ``Configuration`` subclass buffered by :func:`register_class`.

    Holds the class itself, because a class decorator is handed the class. So
    there is no qualified name to walk back, and no ``default`` for the class
    to declare: one that only overrides parameters inherits the ``default`` its
    parent already has, which is what the method it would have written did.
    """

    def __init__(
        self,
        configuration: type[cinnamon.configuration.Configuration],
        key: RegistrationKey[Any],
        component: str | None = None,
        run_method: str | None = None,
        build_dependencies: BuildDependencies = False,
    ):
        self.configuration = configuration
        self.key = key
        self.component = component
        self.run_method = run_method
        self.build_dependencies = build_dependencies

    def config(self) -> cinnamon.configuration.Configuration:
        return self.configuration.default()


#: The dependencies built for a component: none, all, or the named ones.
BuildDependencies = Union[bool, AbstractSet[str]]


#: What :meth:`Registry.build` resolves into a registration rather than calls.
Buffered = Union[BufferedRegistration, BufferedClassRegistration]


def _declaring_module() -> types.FrameType:
    """The frame of the module whose execution reached this registration."""
    frame = sys._getframe(1)
    while frame.f_code.co_name != "<module>" and frame.f_back is not None:
        frame = frame.f_back
    return frame


def _buffer(registration: Buffered) -> None:
    """Hold a registration until ``Registry.build`` reaches its key.

    A script can run twice in one build: a sibling imports it, and the loader
    executes it. Each run has its own globals, so the same file with other
    globals is the same declaration again, and is ignored. Any other
    registration of a buffered key is a second declaration.
    """
    if not (
        hasattr(Registry, "REGISTRATION_CONTEXT")
        and Registry.REGISTRATION_CONTEXT.is_registering
    ):
        return

    module = _declaring_module()
    registration.file = os.path.realpath(module.f_code.co_filename)
    registration.line = module.f_lineno
    registration.module_globals = module.f_globals

    key = str(registration.key)
    first = Registry.REGISTRATION_METHODS.setdefault(key, registration)
    if first is registration:
        return
    first = cast(Buffered, first)
    if (
        first.file != registration.file
        or first.module_globals is registration.module_globals
    ):
        raise AlreadyRegisteredException(
            registration_key=registration.key,
            locations=[
                f"{first.file}:{first.line}",
                f"{registration.file}:{registration.line}",
            ],
        )


#: A registration key, or its canonical string form. Defined after the class so
#: the alias holds the real type: a forward reference here cannot be resolved
#: from other modules' namespaces, which broke the generated API docs.
Registration = Union[RegistrationKey, str]


def _registration_key(
    key: RegistrationKey[Any] | None,
    name: str | None,
    namespace: str | None,
    tags: Tags,
) -> RegistrationKey[Any]:
    """The key a registration names, given once.

    A key passed in is copied with its ``description`` and ``special_tags``,
    because registration marks a runnable key in ``special_tags``, and the
    caller's key is typically a module-level constant other code reads.
    """
    if key is None:
        if name is None or namespace is None:
            raise TypeError("a registration needs a key, or a name and a namespace")
        return RegistrationKey[Any](name=name, tags=tags, namespace=namespace)
    if name is not None or namespace is not None or tags is not None:
        raise TypeError(
            f"{key} is registered by its key, so name, namespace and tags "
            f"cannot be passed as well"
        )
    return RegistrationKey[Any](
        name=key.name,
        tags=key.tags,
        namespace=key.namespace,
        description=key.description,
        special_tags=key.special_tags,
    )


def register_method(
    name: str | None = None,
    namespace: str | None = None,
    tags: Tags = None,
    component: str | None = None,
    run_method: str | None = None,
    key: RegistrationKey[Any] | None = None,
    build_dependencies: BuildDependencies = False,
) -> Callable:
    """
    Register the configuration a ``default`` classmethod builds.

    Takes either ``key`` or ``name``, ``namespace`` and ``tags``, as
    :func:`register_class` does.
    """
    registration_key = _registration_key(
        key=key, name=name, namespace=namespace, tags=tags
    )

    def register_wrapper(func):
        _buffer(
            BufferedRegistration(
                func=func,
                key=registration_key,
                component=component,
                run_method=run_method,
                build_dependencies=build_dependencies,
            )
        )
        return func

    return register_wrapper


def register_class(
    name: str | None = None,
    namespace: str | None = None,
    tags: Tags = None,
    component: str | None = None,
    run_method: str | None = None,
    key: RegistrationKey[Any] | None = None,
    build_dependencies: BuildDependencies = False,
) -> Callable:
    """
    Register a ``Configuration`` subclass, as a decorator on the class itself.

    :func:`register_method` needs a method to hang on, so a configuration that
    changes nothing but its parameters still has to write one out:

    .. code-block:: python

       class TransformerFRConfig(GRUFRConfig):
           backbone: RegistrationKey = Param(TRANSFORMER)

           @classmethod
           @register_method(
               name="model",
               tags={"fr", "transformer"},
               namespace=NAMESPACE,
               component="myproject.models.FR",
           )
           def default(cls):
               return super().default()

    That method says nothing the class does not already say. Decorating the
    class says the same thing and stops there:

    .. code-block:: python

       @register_class(
           name="model",
           tags={"fr", "transformer"},
           namespace=NAMESPACE,
           component="myproject.models.FR",
       )
       class TransformerFRConfig(GRUFRConfig):
           backbone: RegistrationKey = Param(TRANSFORMER)

    A configuration whose ``default`` does real work -- adding a condition,
    say -- writes it as an ordinary classmethod; that is the one the
    registration builds from, since it is the one the class has.

    A project that keeps its keys in one module passes the key instead, so
    its name, tags and namespace are written only where the key is declared:

    .. code-block:: python

       # keys.py
       NAMESPACE = Namespace("myproject")
       TRANSFORMER_FR = NAMESPACE.key("model", "fr", "transformer")

       # models.py
       @register_class(key=TRANSFORMER_FR, component="myproject.models.FR")
       class TransformerFRConfig(GRUFRConfig):
           backbone: RegistrationKey = Param(TRANSFORMER)

    Args:
        name: name of the registration key.
        namespace: namespace of the registration key. Pass it as a keyword,
            named by a literal or a module-level constant: ``Registry.build``
            reads namespaces out of the source before importing anything, so a
            namespace it cannot see statically leaves the directory looking as
            though it registers nothing.
        tags: tags of the registration key.
        component: import path of the component the configuration describes.
        run_method: name of the component method a runner invokes.
        key: the registration key, in place of ``name``, ``namespace`` and
            ``tags``. Pass it as a keyword, named by a module-level constant
            built with :meth:`Namespace.key`, so ``Registry.build`` can follow
            it back to its namespace statically.
        build_dependencies: the dependencies the component receives built.
            By default it receives their keys and builds them itself. ``True``
            means every dependency, and a set of parameter names only those.

    Returns:
        The class, unchanged.

    Raises:
        ``TypeError``: if ``key`` is passed together with ``name``,
            ``namespace`` or ``tags``, or if neither ``key`` nor both ``name``
            and ``namespace`` are passed.
    """
    registration_key = _registration_key(
        key=key, name=name, namespace=namespace, tags=tags
    )

    def register_wrapper(configuration):
        _buffer(
            BufferedClassRegistration(
                configuration=configuration,
                key=registration_key,
                component=component,
                run_method=run_method,
                build_dependencies=build_dependencies,
            )
        )
        return configuration

    return register_wrapper


def setup(
    directory: Union[Path, str] | None = None,
    external_directories: List[Union[str, Path]] | None = None,
    logging_level: int | None = logging.INFO,
) -> Callable:
    """
    Build the registry around an entry point, and run it.

    Every script that uses cinnamon opens the same four lines::

        if __name__ == '__main__':
            directory = Path(__file__).parent.parent.resolve()
            Registry.build(directory=directory)
            logging.basicConfig(level=logging.INFO)
            logger = getLogger(__name__)

    which this replaces with::

        @setup(directory=Path(__file__).parent.parent)
        def main():
            benchmark = Registry.instantiate(name='benchmark', namespace='examples')
            benchmark.run()

    **The decorated function runs immediately when its module is** ``__main__``,
    which is what removes the ``if __name__`` guard rather than merely moving the
    build call into a decorator. Imported from anywhere else it does not run, so
    a module keeps its ordinary behaviour under ``import`` and under test; the
    decorated function stays callable, and calling it rebuilds the registry.

    Because it runs at decoration time, put it where you would have put the
    ``if __name__`` block: after everything it refers to. That is the same
    discipline, not a new one.

    Args:
        directory: the project directory to build from. Defaults to the working
            directory, matching the ``-dir`` flag of the ``cmn-*`` commands.
        external_directories: external directories containing configurations.
        logging_level: level to pass to ``logging.basicConfig``. Pass ``None`` to
            leave logging alone, for a script that configures its own.

    Returns:
        The decorator, which returns the function unchanged apart from the build
        that precedes each call.
    """

    def setup_wrapper(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if logging_level is not None:
                logging.basicConfig(level=logging_level)
            Registry.build(
                directory=check_directory(directory_path=directory),
                external_directories=external_directories,
            )
            return func(*args, **kwargs)

        # ``__main__`` means this file is the script being run -- by path or by
        # ``python -m``. Anywhere else the module has been imported, and running
        # somebody's entry point as a side effect of importing their module
        # would be indefensible.
        if func.__module__ == "__main__":
            wrapper()

        return wrapper

    return setup_wrapper


def register(func: Callable) -> Callable:
    filename = func.__code__.co_filename
    qualifier_name = func.__qualname__
    method_name = f"{filename}-{qualifier_name}"

    if (
        hasattr(Registry, "REGISTRATION_CONTEXT")
        and Registry.REGISTRATION_CONTEXT.is_registering
        and method_name not in Registry.REGISTRATION_METHODS
    ):
        Registry.REGISTRATION_METHODS[method_name] = func
    return func


class RegistrationContext:
    """Marks the window in which ``register_method`` buffers registrations.

    Re-entrant, because ``load_registrations`` re-enters it: registering a
    configuration whose dependency lives in another namespace loads that
    namespace's directory, and the nested load runs inside the outer one. A
    plain flag would be cleared on the way out of the nested load, and every
    configuration script the outer loop had not reached yet would then execute
    with registration switched off -- silently, since a script that registers
    nothing raises nothing.
    """

    def __init__(self):
        self._depth: int = 0

    @property
    def is_registering(self) -> bool:
        return self._depth > 0

    def __enter__(self):
        self._depth += 1

    def __exit__(self, exc_type, exc_val, exc_tb):
        self._depth = max(0, self._depth - 1)


@dataclass
class ConfigurationInfo:
    """
    Utility dataclass used for registration.
    The ``Configuration`` class is stored in the Registry via its corresponding
    ``ConfigurationInfo`` wrapper.

    This wrapper contains:
        - config: ``Configuration`` instance
        - component: the ``Component`` class type as string
        - run_method: if any, the ``Component`` method to execute when instantiating the
        ``Component`` as runnable
        - root: the scanned directory that registered the configuration, if any
        - build_dependencies: the dependencies the component receives built
    """

    config: cinnamon.configuration.Configuration
    component: str | None = None
    run_method: str | None = None
    root: Path | None = None
    build_dependencies: BuildDependencies = False

    def builds(self, name: str) -> bool:
        """Whether the component receives the dependency *name* built."""
        if isinstance(self.build_dependencies, bool):
            return self.build_dependencies
        return name in self.build_dependencies


@dataclass
class RuntimeValues:
    """A configuration reduced to what building a component needs.

    :meth:`Registry.instantiate` reads ``config.values`` and nothing else, so a
    registry that only has to *build* needs neither the ``Configuration``
    classes nor the graph that resolved them -- which is what makes it small
    enough, and portable enough, to hand to another process.
    """

    values: Dict[str, Any]

    #: Everything else a ``Configuration`` offers -- its fields, its
    #: validation, its analyzers -- belongs to the build that produced this
    #: and is not carried. A process that installed a runtime can build
    #: components and nothing else, which is all a worker does.


class Registry:
    """
    The registration registry.
    The registry has three main functionalities:
    - Storing/Retrieving registered ``Configuration``: via the ``ConfigurationInfo``
    internal wrapper.
    - Storing/Retrieving ``Configuration`` to ``Component`` bindings: the binding
    operation allows to build a ``Component`` instance from its
    registered ``Configuration``.
    - Storing/Retrieving registered built ``Component`` instances: a ``Component``
    instance can be registered as well to mimic Singleton behaviors.
    This functionality is useful is a single ``Component`` instance
    is used multiple times in a program.

    All the above functionalities require to specify a ``RegistrationKey``
    (either directly or indirectly).
    """

    _CONFIGURATION_FOLDER = "configurations"

    #: Directory names the scan refuses to walk into.
    #:
    #: A project that installs itself into its own tree ends up with a second
    #: copy of every registration script -- an editable install leaves
    #: ``build/lib/configurations/``, an in-tree virtual environment carries
    #: its dependencies' own ``configurations`` folders under
    #: ``site-packages``. Walking either of them registers every key twice, or
    #: maps a dependency's namespace to the project scanning it, and the
    #: symptom arrives far from the cause: ``AlreadyRegisteredException`` on
    #: whichever key ``rglob`` reached first, or ``Found duplicate namespace``
    #: for a library the project merely depends on.
    #:
    #: None of those directories is ever a place a person keeps source, so
    #: skipping them costs nothing and removes a class of failure that
    #: otherwise has to be worked around by every project in turn -- with
    #: ``--no-project``, or by keeping the environment outside the checkout.
    _SKIPPED_FOLDERS = frozenset(
        {
            "build",
            "dist",
            "site-packages",
            "dist-packages",
            "node_modules",
            "__pycache__",
        }
    )

    @classmethod
    def is_skipped(cls, path: Path, root: Path) -> bool:
        """Whether ``path`` lies inside a directory the scan does not walk.

        Judged on the part of the path *below* ``root``, never on the whole of
        it: a library installed under ``~/.cache/uv/...`` or a project inside a
        dotted directory is a perfectly ordinary place to scan from, and
        testing the absolute path would skip everything in it.
        """
        try:
            relative = path.relative_to(root)
        except ValueError:  # pragma: no cover - callers always pass a child
            return False
        return any(
            part in cls._SKIPPED_FOLDERS
            or (part.startswith(".") and part not in {".", ".."})
            or part.endswith(".egg-info")
            for part in relative.parts
        )

    _REGISTRY: Dict[RegistrationKey[Any], ConfigurationInfo]
    #: The value of every variant parameter of a key, its default included.
    #: Kept beside the key rather than in its tags, so a key's string form and
    #: identity stay what they were (issue #76).
    _VARIANT_VALUES: Dict[RegistrationKey[Any], Dict[str, Any]]
    #: The tags variant expansion added to a derived key, as opposed to the
    #: tags its registration was given (issue #59).
    _GENERATED_TAGS: Dict[RegistrationKey[Any], frozenset[str]]
    #: Every key resolution rejected, with the reason. A combination whose
    #: dependency is here is rejected in turn, at any depth. Kept on the
    #: registry rather than in a caller's buffers, so every expansion and
    #: resolution sees it, however it was called.
    _REJECTED: Dict[RegistrationKey[Any], str]

    _ROOT_KEY = RegistrationKey[Any](name="root", namespace="root")
    _DEPENDENCY_DAG: nx.DiGraph

    expanded: bool = False

    _EXP_MODULES: Set[Path]
    #: The entries ``load_registrations`` added to ``sys.path``, with whether
    #: each was appended rather than prepended. An external directory that is
    #: a package adds nothing, so these are not the same as ``_EXP_MODULES``.
    _SYS_PATH_ENTRIES: List[Tuple[str, bool]]
    #: Module names ``load_registrations`` put into ``sys.modules`` itself.
    #: Only the configuration modules among these are forgotten again: a module
    #: the caller imported, before or after the build, is the caller's, and
    #: dropping it hands them a second copy of every class in it.
    _LOADED_MODULES: Set[str]
    _MODULE_MAPPING: Dict[str, Path]
    _EXP_NAMESPACES: List[str]

    #: The directory whose registration scripts are running, if any.
    _LOADING_ROOT: Path | None = None
    #: Every directory this process ever loaded. Not reset: a component module
    #: outlives the build that imported it, and may shadow the same-named module
    #: of a project built later.
    _SEEN_ROOTS: Set[Path] = set()

    REGISTRATION_METHODS: Dict[str, Callable | Buffered]
    REGISTRATION_CONTEXT: RegistrationContext

    @classmethod
    def initialize(cls):
        """Reset registry to empty state."""
        cls.forget_loaded_modules()
        cls._REGISTRY = {}
        cls._VARIANT_VALUES = {}
        cls._GENERATED_TAGS = {}
        cls._REJECTED = {}

        cls.REGISTRATION_METHODS = {}
        cls.REGISTRATION_CONTEXT = RegistrationContext()
        cls._EXP_MODULES = set()
        cls._SYS_PATH_ENTRIES = []
        cls._LOADED_MODULES = set()
        cls._MODULE_MAPPING = {}
        cls._EXP_NAMESPACES = []

        cls.expanded = False

        cls._DEPENDENCY_DAG = nx.DiGraph()
        cls._DEPENDENCY_DAG.add_node(cls._ROOT_KEY)

    #: Every piece of class state ``initialize`` resets. Named once here so a
    #: field added later cannot be left out of a rollback and quietly survive
    #: one.
    _RESETTABLE = (
        "_REGISTRY",
        "_VARIANT_VALUES",
        "_GENERATED_TAGS",
        "_REJECTED",
        "REGISTRATION_METHODS",
        "REGISTRATION_CONTEXT",
        "_EXP_MODULES",
        "_SYS_PATH_ENTRIES",
        "_LOADED_MODULES",
        "_MODULE_MAPPING",
        "_EXP_NAMESPACES",
        "expanded",
        "_DEPENDENCY_DAG",
    )

    @classmethod
    def snapshot(cls) -> Dict[str, Any]:
        """The registry's whole state, shallow, plus the paths it put on ``sys.path``.

        Shallow on purpose. The point is to restore the *objects* a failed
        build replaced, not to defend against something mutating them: nothing
        mutates a registry while a build of another directory is running, and
        deep-copying a registration graph on every build would cost more than
        the build.
        """
        state = {name: getattr(cls, name, None) for name in cls._RESETTABLE}
        state["__sys_path__"] = list(getattr(cls, "_SYS_PATH_ENTRIES", ()))
        return state

    @classmethod
    def freeze_runtime(cls) -> Dict[RegistrationKey, Dict[str, Any]]:
        """The registry reduced to what another process needs in order to build.

        A built registry is two things at once: the machinery that produced it
        -- the dependency graph, the registration decorators, the record of
        which modules were imported -- and the answer that machinery arrived
        at. Only the answer is needed to build a component, and only the
        answer is portable. This returns it: per key, the component's import
        path, the values its configuration resolved to, and the method that
        runs it.

        The component is kept as a path and not as a class, deliberately. A
        worker importing that path gets the class its own interpreter defines,
        so an ``expected_type`` check compares classes that are genuinely the
        same -- where a pickled class would arrive as a second object that
        ``issubclass`` rejects. It is also what lets this work whatever the
        registration modules were loaded as: nothing here refers to them.

        Every value is pickled here, and one that cannot be raises
        :class:`UnserializableRuntimeException` naming the key and the field.
        A lambda in a configuration is the usual cause. Failing here is the
        point: the alternative is a worker failing to unpickle something, in a
        stack that says nothing about which registration it came from.

        Nothing is mutated: the registry this is read from is left as it was.
        """
        if not cls.expanded:
            raise NotExpandedException()

        runtime: Dict[RegistrationKey, Dict[str, Any]] = {}
        for key, info in cls._REGISTRY.items():
            values = dict(info.config.values)
            for field, value in values.items():
                try:
                    pickle.dumps(value)
                except Exception as error:
                    raise UnserializableRuntimeException(
                        registration_key=key, field=field, reason=error
                    ) from error
            runtime[key] = {
                "component": info.component,
                "run_method": info.run_method,
                "build_dependencies": info.build_dependencies,
                "values": values,
                "variants": dict(cls._VARIANT_VALUES.get(key, {})),
                "generated_tags": cls._GENERATED_TAGS.get(key, frozenset()),
            }
        return runtime

    @classmethod
    def install_runtime(cls, runtime: Dict[RegistrationKey, Dict[str, Any]]) -> None:
        """Make this process able to build from a frozen runtime.

        For a worker, which has to resolve keys and has no reason to scan
        anything: nothing is imported, no directory is walked, no
        configuration is registered a second time, and the dependency graph is
        neither rebuilt nor needed, having been resolved by whoever froze this.

        :meth:`from_key` then behaves as it does after a build, nested
        dependencies included -- those are keys held in the values, and they
        resolve through the same registry.
        """
        cls.initialize()
        cls._REGISTRY = {
            key: ConfigurationInfo(
                # Cast rather than widen the field: `instantiate` reads
                # `config.values` and nothing else, but every other caller of
                # `ConfigurationInfo.config` is entitled to a real
                # `Configuration`, and saying otherwise in the type would push
                # this compromise into thirteen call sites that do not make it.
                config=cast(
                    cinnamon.configuration.Configuration,
                    RuntimeValues(values=dict(entry["values"])),
                ),
                component=entry["component"],
                run_method=entry["run_method"],
                build_dependencies=entry.get("build_dependencies", False),
            )
            for key, entry in runtime.items()
        }
        cls._VARIANT_VALUES = {
            key: dict(entry.get("variants", {})) for key, entry in runtime.items()
        }
        cls._GENERATED_TAGS = {
            key: frozenset(entry.get("generated_tags", ()))
            for key, entry in runtime.items()
        }
        cls.expanded = True

    @classmethod
    def restore(cls, state: Dict[str, Any]) -> None:
        """Put back what ``snapshot`` took, ``sys.path`` included."""
        for name, value in state.items():
            if name != "__sys_path__":
                setattr(cls, name, value)
        # Unconditionally: ``initialize`` took these off on the way into the
        # build that then failed, so none of them is there to duplicate.
        prepended = [entry for entry, appended in state["__sys_path__"] if not appended]
        sys.path[:0] = prepended
        sys.path.extend(entry for entry, appended in state["__sys_path__"] if appended)

    @classmethod
    def forget_loaded_modules(cls) -> None:
        """Undo what ``load_registrations`` did to the interpreter.

        Loading a project puts its root on ``sys.path`` and executing its
        registration scripts leaves their packages in ``sys.modules``. Neither
        was ever taken back out, so a second project's ``configurations``
        resolved to the first one's -- the earlier ``sys.path`` entry wins, and
        an already-imported namespace package keeps the ``__path__`` it was
        found on. Two projects that both name a folder ``configurations`` is
        not an unusual arrangement; it is the only arrangement.

        **Only what a load imported is forgotten.** Deciding by file location
        alone drops modules the caller imported before the build, and a module
        re-imported afterwards is a *second* class object: a component held
        from before the reset then fails ``issubclass`` against its own class,
        with a message naming one class twice. A library whose tests scan its
        own package is exactly that arrangement.

        **And only configuration modules.** A registration script that imports
        its library puts that library's modules in ``sys.modules`` during the
        load. A caller that imports a class after the build holds that module's
        class, so forgetting the module hands the next build a second copy.
        Only modules inside a ``configurations`` folder collide between
        projects, so those are the only ones forgotten.

        **Of every scanned directory.** A registration script may import an
        external directory's configuration module, to subclass a configuration
        in it, without the build ever loading that directory. The import runs
        that module's registrations. Kept in ``sys.modules``, it would not run
        them again, and the next build would lack keys the first one had.

        Registrations are re-executed on every ``load``, so nothing here is a
        cache being thrown away.
        """

        # ``initialize`` is also how the class sets itself up the first time,
        # before there is anything to forget.
        added = {entry for entry, _ in getattr(cls, "_SYS_PATH_ENTRIES", ())}
        sys.path[:] = [entry for entry in sys.path if entry not in added]

        roots = {directory.as_posix() for directory in getattr(cls, "_EXP_MODULES", ())}
        if not roots:
            return

        def where_from(module) -> List[str]:
            located = [getattr(module, "__file__", None)]
            # A namespace package's ``__path__`` recomputes itself from its
            # parent's, so reading one whose parent is already gone raises
            # ``KeyError``. Which is why the modules to drop are decided in one
            # pass and dropped in another.
            try:
                located.extend(getattr(module, "__path__", None) or [])
            except Exception:  # pragma: no cover - only a half-purged parent
                pass
            return [str(where) for where in located if where is not None]

        scanned = roots | {
            Path(directory).as_posix()
            for directory in getattr(cls, "_MODULE_MAPPING", {}).values()
        }

        def configuration(where: str) -> bool:
            """Whether ``where`` lies in a scanned root's ``configurations`` folder."""
            for root in scanned:
                try:
                    relative = Path(where).relative_to(root)
                except ValueError:
                    continue
                if cls._CONFIGURATION_FOLDER in relative.parts:
                    return True
            return False

        loaded: Set[str] = getattr(cls, "_LOADED_MODULES", set())
        doomed = [
            name
            for name, module in list(sys.modules.items())
            if name in loaded
            and any(configuration(where) for where in where_from(module))
        ]

        for name in doomed:
            sys.modules.pop(name, None)

    @classmethod
    @time_it
    def load(
        cls,
        directory: Union[Path, str],
        external_directories: List[Union[str, Path]] | None = None,
    ) -> None:
        """
        Populate the registry and the dependency DAG, without resolving them.

        This is the first half of ``build``: after it returns, every
        registration has been executed and every referenced key is a node in the
        DAG -- including keys that were referenced but never registered. That
        makes it the point at which the whole set of broken references can be
        inspected at once, which ``dag_resolution`` cannot do because it stops
        at the first one.

        Args:
            directory: the main directory of the project containing configurations.
            external_directories: external directories containing configurations.
        """
        directory = Path(directory).resolve()

        cls.initialize()

        local_namespaces, local_module_mapping = cls.parse_configuration_files(
            directories=[directory]
        )
        cls.update_namespaces(
            namespaces=local_namespaces, module_mapping=local_module_mapping
        )

        if external_directories is not None:
            external_directories = cls.resolve_external_directories(
                external_directories=external_directories
            )
            ext_namespaces, ext_module_mapping = cls.parse_configuration_files(
                directories=external_directories
            )
            cls.update_namespaces(
                namespaces=ext_namespaces, module_mapping=ext_module_mapping
            )

        cls.load_registrations(directory=directory)

    @classmethod
    @time_it
    def build(
        cls,
        directory: Union[Path, str],
        external_directories: List[Union[str, Path]] | None = None,
    ) -> Tuple[Set[RegistrationKey[Any]], Set[RegistrationKey[Any]]]:
        """
        Main entrypoint of cinnamon.
        The registry checks provided directories for configurations to populate its
        internal registry and build the dependency DAG.
        Eventually, the dependency DAG is expanded to account for variants
        and invalid configurations.

        Args:
            directory: the main directory of the project containing configurations.
            external_directories: external directories containing configurations.

        Returns:
            valid_keys: a ``ResolutionInfo` containing valid ``RegistrationKey``
            invalid_keys: a ``ResolutionInfo` containing invalid ``RegistrationKey``

        Raises:
            DuplicateNamespaceException: if two directories claim one
                namespace.
            InvalidDirectoryException: if one of the provided directories does
                not exist or is not a directory.
            AlreadyExpandedException: if the dependency DAG has been expanded.
            NotADAGException: if the dependency DAG is not a DAG.
            DisconnectedGraphException: if the dependency DAG contains
                disconnected nodes. This should never happen through the
                cinnamon APIs, only through manual edits to the graph.
        """

        # A build starts by clearing everything, so a failure halfway through
        # used to leave neither the old workspace nor a new one: a typo in one
        # registration script of a second project destroyed the first, still
        # valid, registry. The exception is re-raised either way; what changes
        # is what the caller is holding when it arrives.
        previous = cls.snapshot()
        modules_before = dict(sys.modules)
        try:
            cls.load(directory=directory, external_directories=external_directories)
            valid_keys, invalid_keys = cls.dag_resolution()
        except BaseException:
            cls._LOADED_MODULES |= {
                name
                for name, module in sys.modules.items()
                if modules_before.get(name) is not module
            }
            cls.forget_loaded_modules()
            cls.restore(previous)
            raise

        # dag_resolution already pruned the rejected keys that were never
        # registered; the ones registered and now removed are left.
        removed_registered = any(key in cls._REGISTRY for key in invalid_keys)
        cls._REGISTRY = {
            key: value for key, value in cls._REGISTRY.items() if key in valid_keys
        }
        cls._VARIANT_VALUES = {
            key: value
            for key, value in cls._VARIANT_VALUES.items()
            if key in valid_keys
        }
        cls._GENERATED_TAGS = {
            key: value
            for key, value in cls._GENERATED_TAGS.items()
            if key in valid_keys
        }
        if removed_registered:
            cls._prune_variant_keys(keep=lambda key: key in valid_keys)

        return valid_keys, invalid_keys

    @classmethod
    @time_it
    def update_namespaces(cls, namespaces: List[str], module_mapping: Dict[str, Path]):
        """
        Merge namespaces into registry mappings.

        Raises:
            ``DuplicateNamespaceException``: if a namespace is already mapped
                to a directory.
                Two directories claiming one namespace makes resolution ambiguous,
             so the merge is refused rather than silently resolved.
        """
        for key in module_mapping:
            if key in cls._MODULE_MAPPING:
                raise DuplicateNamespaceException(
                    namespace=key,
                    claimed=cls._MODULE_MAPPING[key],
                    directory=module_mapping[key],
                )

        cls._EXP_NAMESPACES.extend(namespaces)
        cls._MODULE_MAPPING.update(module_mapping)

    @classmethod
    @time_it
    def parse_configuration_files(
        cls, directories: List[Path]
    ) -> Tuple[List[str], Dict[str, Path]]:
        """
        Runs a static code analyzer to inspect code scripts containing
        cinnamon registrations with the goal of determining unique namespaces.

        Args:
            directories: list of directories containing cinnamon registrations.

        Returns:
            namespaces: unique list of namespaces
            mapping: mapping from namespace to pathlib.Path directories.
        """

        extractor = NamespaceExtractor()
        namespaces: List[str] = []
        mapping: Dict[str, Path] = {}
        for directory in directories:
            for config_folder in directory.rglob(Registry._CONFIGURATION_FOLDER):
                if cls.is_skipped(config_folder, directory):
                    continue
                # rglob, not glob: ``load_registrations`` executes every script
                # under a configurations folder, nested ones included, so the
                # namespace scan has to look just as deep or those namespaces
                # are missing from the mapping.
                for python_script in config_folder.rglob("*.py"):
                    if cls.is_skipped(python_script, directory):
                        continue
                    dir_namespaces = extractor.process(filename=python_script)
                    namespaces.extend(dir_namespaces)
                    for namespace in dir_namespaces:
                        # ``update_namespaces`` refuses a namespace that is
                        # already mapped, but it only ever sees what this loop
                        # returns: two *external* directories claiming one
                        # namespace were merged here first, the later one
                        # overwriting the earlier, and the guard then had a
                        # single entry to look at. Two folders inside one
                        # directory map to that same directory and are not a
                        # collision.
                        claimed = mapping.get(namespace)
                        if claimed is not None and claimed != directory:
                            raise DuplicateNamespaceException(
                                namespace=namespace,
                                claimed=claimed,
                                directory=directory,
                            )
                        mapping[namespace] = directory

        namespaces = list(set(namespaces))
        return namespaces, mapping

    @classmethod
    @time_it
    def resolve_external_directories(
        cls,
        external_directories: List[Union[str, Path]],
    ) -> List[Path]:
        """
        Checks if provided directories are valid directories and exist.

        Args:
            external_directories: directories to validate.

        Returns:
            resolved_directories: validated directories as pathlib.Path instances

        Raises:
            ``InvalidDirectoryException``: if any of the provided directories is
                not a directory or does not exist.
        """

        resolved_directories = []
        for directory in external_directories:
            directory = Path(directory)
            if not directory.exists() or not directory.is_dir():
                raise InvalidDirectoryException(directory=directory)
            # Absolute, as ``load`` makes the main directory: module files are
            # absolute, and a relative root never contains one.
            resolved_directories.append(directory.resolve())

        return resolved_directories

    @classmethod
    def add_to_sys_path(cls, entry: str, append: bool) -> None:
        """Put ``entry`` on ``sys.path`` and remember it for the next reset.

        A prepended entry goes first even when ``sys.path`` already holds it,
        because it must win name lookups.
        """
        if append:
            sys.path.append(entry)
        else:
            sys.path.insert(0, entry)
        cls._SYS_PATH_ENTRIES.append((entry, append))

    @classmethod
    @time_it
    def load_registrations(
        cls,
        directory: Union[str, Path],
        external: bool = False,
    ):
        """
        Imports a Python's module for registration.
        The Registry looks for ``register()`` and ``register_method()`` decorators.
        These functions are the entry points for registrations: that is, where the
        ``Registry`` APIs are invoked to issue registrations.

        The main directory goes first on ``sys.path``, because its component
        paths are written relative to it. An external directory that is a
        package is not put on ``sys.path`` at all: its scripts run under their
        fully qualified names, such as ``library.configurations.models``, so a
        package inside it never shadows a top-level package of the project.
        An external directory that is not a package has no such name and still
        goes first on ``sys.path``.

        Args:
            directory: path of the module
            external: whether ``directory`` is an external directory

        Raises:
            ``InvalidDirectoryException``: if the provided directory is not a directory
                or does not exist.
        """
        directory = Path(directory)

        if not directory.exists() or not directory.is_dir():
            raise InvalidDirectoryException(directory=directory)

        if directory in cls._EXP_MODULES:
            return

        package = qualified_package(directory) if external else None
        if package is None:
            cls.add_to_sys_path(directory.as_posix(), append=False)
        else:
            name, parent = package
            # The package must be importable for its scripts' relative and
            # qualified imports to resolve. Appended, so that a checkout that is
            # not installed still cannot shadow anything of the project.
            if locate_module(name.split(".")[0])[1] is not None:
                cls.add_to_sys_path(parent.as_posix(), append=True)

        cls._EXP_MODULES.add(directory)
        cls._SEEN_ROOTS.add(directory)

        # What ``sys.modules`` held before this project was executed. Anything
        # that appears while the scripts run is this build's doing and is
        # forgotten at the next reset; anything already here belongs to
        # whoever imported it, and a library under its own scanned root --
        # which is what a test suite scanning its package is -- must survive.
        already_imported = set(sys.modules)

        outer_root, cls._LOADING_ROOT = cls._LOADING_ROOT, directory
        try:
            cls._run_registration_scripts(directory=directory, package=package)
        finally:
            cls._LOADING_ROOT = outer_root

        cls._LOADED_MODULES |= set(sys.modules) - already_imported

    @classmethod
    def _run_registration_scripts(
        cls, directory: Path, package: Tuple[str, Path] | None
    ) -> None:
        """Execute the registration scripts found below *directory*."""
        with cls.REGISTRATION_CONTEXT:
            for python_script in directory.rglob("*.py"):
                if cls._CONFIGURATION_FOLDER not in python_script.parts:
                    continue

                # The same directories the namespace scan refuses to walk.
                # Skipping them there and importing them here would register
                # keys whose namespace nothing mapped.
                if cls.is_skipped(python_script, directory):
                    continue

                # Package-qualified, and derived from the path below
                # ``directory`` -- which is already on ``sys.path``, two lines
                # up. The name used to be ``python_script.name``, extension
                # and all, so ``configurations/regs.py`` executed as a
                # top-level module called ``regs.py``: ``__package__`` came out
                # as ``regs``, and a relative import the namespace scanner
                # follows quite happily --
                #
                #     from .keys import NAMESPACE
                #
                # -- died with ``No module named 'regs'``. The scan found the
                # namespace and the build could not execute the file that
                # declared it.
                module_name = ".".join(
                    python_script.relative_to(directory).with_suffix("").parts
                )
                if package is not None:
                    module_name = f"{package[0]}.{module_name}"
                spec = importlib.util.spec_from_file_location(
                    name=module_name, location=python_script
                )

                # unreachable via rglob("*.py"); defensive guard kept for
                # non-standard loaders and excluded from coverage.
                if spec is None or spec.loader is None:  # pragma: no cover
                    logger.error(f"Could not load {python_script}.")
                    raise RuntimeError(f"Could not load {python_script}.")

                # import module and run registration methods
                current_keys = set(cls.REGISTRATION_METHODS.keys())

                try:
                    module = importlib.util.module_from_spec(spec=spec)
                    spec.loader.exec_module(module)
                except AlreadyRegisteredException:
                    raise
                except Exception as e:
                    logger.error(f"Failed to execute module {python_script.name}. {e}")
                    raise RuntimeError(
                        f"Failed to execute module {python_script.name}. {e}"
                    )

                new_keys = set(cls.REGISTRATION_METHODS.keys()).difference(current_keys)

                for key in new_keys:
                    key_method = cls.REGISTRATION_METHODS[key]
                    if isinstance(
                        key_method, (BufferedRegistration, BufferedClassRegistration)
                    ):
                        Registry.register_configuration_from_key(
                            config=key_method.config(),
                            registration_key=key_method.key,
                            component=key_method.component,
                            run_method=key_method.run_method,
                            build_dependencies=key_method.build_dependencies,
                        )
                    else:
                        key_method()

    @classmethod
    def in_registry(
        cls,
        registration_key: RegistrationKey[T],
    ) -> bool:
        """Return True if key is stored."""
        return registration_key in cls._REGISTRY

    @classmethod
    def is_namespace_covered(cls, registration_key: RegistrationKey[T]) -> bool:
        """Return True if namespace covered."""
        return registration_key.namespace in cls._EXP_NAMESPACES

    @classmethod
    def in_graph(
        cls,
        registration_key: Registration | None = None,
        name: str | None = None,
        namespace: str | None = None,
        tags: Tags = None,
    ) -> bool:
        """Return True if key in dependency DAG."""
        registration_key = RegistrationKey.parse(
            registration_key=registration_key, name=name, tags=tags, namespace=namespace
        )
        return registration_key in cls._DEPENDENCY_DAG

    # DAG Resolution APIs

    @classmethod
    def check_registration_graph(cls) -> bool:
        """
        Checks if the dependency DAG is valid.

        Raises:
            AlreadyExpandedException: if the dependency DAG has been expanded.
            NotADAGException: if the dependency DAG is not a DAG.
            DisconnectedGraphException: if the dependency DAG contains
                disconnected nodes. This should never happen through the
                cinnamon APIs, only through manual edits to the graph.
        """

        if cls.expanded:
            raise AlreadyExpandedException()

        cls.check_graph_topology()
        return True

    @classmethod
    def check_graph_topology(cls) -> None:
        """The two properties the graph has to hold, before *and* after expansion.

        Expansion adds a node and an edge per variant, so a graph that was a
        DAG on the way in is not necessarily one on the way out. Running these
        only before expansion is what let a variant's self-loop through.

        Raises:
            NotADAGException: if the dependency DAG is not a DAG.
            DisconnectedGraphException: if the dependency DAG contains
                disconnected nodes.
        """

        # check if DAG is DAG
        if not nx.is_directed_acyclic_graph(cls._DEPENDENCY_DAG):
            raise NotADAGException(edges=cls._DEPENDENCY_DAG.edges)

        # check if isolated nodes
        isolated_nodes = list(nx.isolates(cls._DEPENDENCY_DAG))
        if len(isolated_nodes) > 0 and len(cls._DEPENDENCY_DAG.nodes) > 1:
            raise DisconnectedGraphException(nodes=isolated_nodes)

    @classmethod
    @time_it
    def dag_resolution(
        cls,
    ) -> Tuple[Set[RegistrationKey[Any]], Set[RegistrationKey[Any]]]:
        """
        Expands and resolves every dependency in the registration DAG.

        Keys are expanded **children first**, in reverse topological order.
        ``expand_configuration`` recurses into a key's dependencies, so reaching
        a parent before its children makes the recursion as deep as the longest
        chain in the project -- and Python's stack limit then caps that chain at
        roughly 490 links.

        That cap used to depend on the order modules happened to register in: the
        same graph resolved when children were registered first (each expansion
        finding its children already done, so nesting stayed shallow) and hit
        ``RecursionError`` when parents came first. Taking the order from the
        graph rather than from registration removes both the depth limit and the
        dependence on something no user controls.

        Returns:
            valid_keys: the set of valid registration keys
            invalid_keys:the set of invalid registration keys
        """

        cls.check_registration_graph()

        # Variants expansion doesn't change the topology of the graph
        valid_key_buffer: Set[RegistrationKey[Any]] = set()
        invalid_key_buffer: Set[RegistrationKey[Any]] = set()
        logger.info(f"Resolving {len(cls._REGISTRY)} configurations...")

        # Materialised before expanding: expansion adds variant nodes to the
        # graph, and topological_sort is a generator over a live view.
        order = list(nx.topological_sort(cls._DEPENDENCY_DAG))
        for key in reversed(order):
            if key == cls._ROOT_KEY:
                continue
            Registry.expand_configuration(
                key=key,
                valid_key_buffer=valid_key_buffer,
                invalid_key_buffer=invalid_key_buffer,
            )

        cls.expanded = True
        cls.check_graph_topology()
        if any(cls._unregistered(key) for key in cls._REJECTED):
            cls._prune_variant_keys(keep=lambda key: not cls._unregistered(key))

        return valid_key_buffer, invalid_key_buffer

    @classmethod
    def expand_configuration(
        cls,
        key: RegistrationKey[T],
        valid_key_buffer: Set[RegistrationKey[T]] | None = None,
        invalid_key_buffer: Set[RegistrationKey[T]] | None = None,
    ) -> Set[RegistrationKey[Any]]:
        """Recursively expand configuration and dependencies.

        Dependencies are expanded first. Each derived key, and the key itself,
        is then validated and added to *valid_key_buffer* or
        *invalid_key_buffer*. A key whose dependency was rejected is rejected
        too, with that dependency's reason, however deep the dependency sits.

        Returns:
            the key plus every variant key derived from it, valid or not. Up to
            3.1.0 a first expansion returned only the valid keys.
        """
        valid_key_buffer = valid_key_buffer if valid_key_buffer is not None else set()
        invalid_key_buffer = (
            invalid_key_buffer if invalid_key_buffer is not None else set()
        )

        config_info = cls.retrieve_configuration_info(registration_key=key)
        config = config_info.config

        # Already expanded: return what the fresh path below returns.
        if config.expanded:
            return cls._expansion(key)

        # Every derived configuration has the same fields and component.
        binding_problem = cls._binding_problem(config_info)

        # dependencies
        dependencies = config.dependencies
        for dependency_name, field in config.fields.items():
            if dependency_name not in dependencies:
                continue

            dependency = dependencies[dependency_name]
            shape = config.dependency_shape(field_name=dependency_name, field=field)
            declared_variants = config.meta[dependency_name].variants

            def expand(dependency_key: RegistrationKey[Any]) -> Set[Any]:
                return Registry.expand_configuration(
                    key=dependency_key,
                    valid_key_buffer=valid_key_buffer,
                    invalid_key_buffer=invalid_key_buffer,
                )

            if shape is not DependencyShape.SCALAR:
                # Container dependency. Every member is expanded so its own
                # variants are registered and validated, but the field's variant
                # list is left alone: a container field varies as a whole
                # container, so injecting bare member keys here would make
                # ``config.variants`` offer a single key where a list belongs.
                for candidate in [dependency, *declared_variants]:
                    for member in iter_dependency_keys(candidate):
                        expand(member)
                continue

            # Scalar dependency. When the child expands to more than itself, the
            # extra keys become variants of this field, so the parent gains one
            # variant per child variant.
            dependency_variants: Set[Any] = set()
            if dependency is not None:
                dependency_variants |= expand(dependency)
                dependency_variants.discard(dependency)

            for key_variant in declared_variants:
                for member in iter_dependency_keys(key_variant):
                    dependency_variants |= expand(member)

            # Sorted, not ``list(set(...))``. Set iteration order varies with
            # ``PYTHONHASHSEED``, so the variant *indexes* -- and therefore the
            # ``variant-1`` / ``variant-2`` tags derived from them -- differed
            # between two runs of the same project.
            config.meta[dependency_name].variants = sorted(dependency_variants, key=str)

        # variants
        #
        # Two combinations deriving one key is a silent loss: the second
        # registration was skipped, the second ``add_edge`` was a no-op, and
        # the project came out with fewer keys than it declared and no way to
        # tell. When the derived key equals the parent's own it is also a
        # self-loop, which ``check_registration_graph`` cannot see because it
        # runs before expansion.
        # The parameters that vary, after dependency variants were added above.
        # The base key holds their defaults and each derived key its own values,
        # so a search can select a default value as well as any other.
        varied = [name for name in config.fields if config.meta[name].variants]
        if varied:
            cls._VARIANT_VALUES[key] = {name: getattr(config, name) for name in varied}

        derived: Dict[RegistrationKey[Any], Dict[str, Any]] = {}
        for variant_info in config.variants:
            variant_key = key.from_variant(
                variant_kwargs=variant_info["values"],
                variant_indexes=variant_info["indexes"],
            )

            if variant_key == key or variant_key in derived:
                raise VariantKeyCollisionException(
                    key=key,
                    variant_key=variant_key,
                    values=variant_info["values"],
                    previous=derived.get(variant_key),
                )
            derived[variant_key] = variant_info["values"]
            cls._VARIANT_VALUES[variant_key] = {
                name: variant_info["values"][name] for name in varied
            }
            cls._GENERATED_TAGS[variant_key] = variant_key.tags - key.tags

            if not cls.in_graph(variant_key):
                cls._DEPENDENCY_DAG.add_node(variant_key)
            cls._DEPENDENCY_DAG.add_edge(key, variant_key, type="variant")

            dependency_values = [
                variant_info["values"].get(name, value)
                for name, value in dependencies.items()
            ]

            # A combination using a dependency that was never registered is
            # rejected before its copy is built: resolving it would need a
            # configuration that does not exist, so it is not registered either.
            unregistered = cls._rejected_dependency(
                dependency_values, among=cls._unregistered
            )
            if unregistered is not None:
                cls._reject_for_dependency(
                    variant_key, unregistered, invalid_key_buffer
                )
                continue

            # A copy that fails pydantic validation is never registered.
            try:
                variant_config = config.model_copy(
                    update=variant_info["values"], deep=True
                )
            except pydantic.ValidationError as validation_error:
                cls._reject(variant_key, repr(validation_error), invalid_key_buffer)
                continue

            if not Registry.in_registry(variant_key):
                # The key already exists, so register under it rather than
                # taking it apart into three fields for a callee that would
                # rebuild it (issue #3).
                cls.register_configuration_from_key(
                    config=variant_config,
                    registration_key=variant_key,
                    component=config_info.component,
                    run_method=config_info.run_method,
                )
                variant_config_info = cls._REGISTRY[variant_key]
                variant_config_info.root = config_info.root
                variant_config_info.build_dependencies = config_info.build_dependencies

            # A combination using a dependency that failed a condition is
            # registered and rejected, as it was up to 3.1.0, but with the
            # dependency's reason, however deep the dependency sits.
            rejected = cls._rejected_dependency(dependency_values)
            if rejected is not None:
                cls._reject_for_dependency(variant_key, rejected, invalid_key_buffer)
                continue

            resolved_config = Registry.resolve_configuration(
                config=variant_config.model_copy(deep=True)
            )
            validation_result = resolved_config._validate_own_conditions(strict=False)

            problem = binding_problem or cls._unbound_dependency(
                config_info, variant_info["values"]
            )
            if problem is not None:
                cls._reject(variant_key, problem, invalid_key_buffer)
            elif validation_result.passed:
                valid_key_buffer.add(variant_key)
            else:
                cls._reject(
                    variant_key, validation_result.stack_trace, invalid_key_buffer
                )

        rejected = cls._rejected_dependency(dependencies.values())
        if rejected is not None:
            cls._reject_for_dependency(key, rejected, invalid_key_buffer)
        else:
            resolved_config = Registry.resolve_configuration(
                config=config.model_copy(deep=True)
            )
            validation_result = resolved_config._validate_own_conditions(strict=False)

            problem = binding_problem or cls._unbound_dependency(
                config_info, config.values
            )
            if problem is not None:
                cls._reject(key, problem, invalid_key_buffer)
            elif validation_result.passed:
                valid_key_buffer.add(key)
            else:
                cls._reject(key, validation_result.stack_trace, invalid_key_buffer)

        config.expanded = True

        # The same keys ``_expansion`` returns, without building a graph view:
        # this call added exactly the variant edges in ``derived``.
        return set(derived) | {key}

    @classmethod
    def _binding_problem(cls, config_info: ConfigurationInfo) -> str | None:
        """Why the component cannot be built from the configuration, if so."""
        # The analyzer imports this module.
        from cinnamon.utility.static_analyzer import binding_problem  # noqa: PLC0415

        if config_info.component is None:
            return None
        return binding_problem(
            component_path=config_info.component,
            config=config_info.config,
            load=lambda: cls._component_class(config_info),
        )

    @classmethod
    def _unbound_dependency(
        cls, config_info: ConfigurationInfo, values: Mapping[str, Any]
    ) -> str | None:
        """Why a dependency to build for the component cannot be, if so."""
        for name, value in values.items():
            if not config_info.builds(name):
                continue
            for key in iter_dependency_keys(value):
                if cls._REGISTRY[key].component is None:
                    return (
                        f"Dependency '{name}' is to be built for the component, "
                        f"but {key} is not bound to a component."
                    )
        return None

    @classmethod
    def _reject(
        cls,
        key: RegistrationKey[Any],
        reason: str,
        invalid_key_buffer: Set[RegistrationKey[Any]],
    ) -> None:
        """Mark *key* invalid for this call and record it for every later one."""
        key.metadata = reason
        cls._REJECTED[key] = reason
        invalid_key_buffer.add(key)

    @classmethod
    def _rejected_dependency(
        cls,
        dependency_values: Iterable[Any],
        among: Callable[[RegistrationKey[Any]], bool] | None = None,
    ) -> RegistrationKey[Any] | None:
        """The first rejected key among *dependency_values*, if any.

        Checking conditions alone does not reach this far: a parent's conditions
        see its dependencies resolved one level deep, so a key rejected two
        levels down left every ancestor above the first one valid, and
        ``build`` then removed a dependency that a valid key still named.
        Dependencies are expanded before their parents, so the record is
        complete by the time a parent is checked. The caller passes the values
        of the dependency fields, which it already knows, because computing
        ``Configuration.dependencies`` again for every key was measurable.

        Args:
            dependency_values: the values of the dependency fields.
            among: when given, only rejected keys it accepts count.
        """
        if not cls._REJECTED:
            return None
        return next(
            (
                member
                for value in dependency_values
                for member in iter_dependency_keys(value)
                if member in cls._REJECTED and (among is None or among(member))
            ),
            None,
        )

    @classmethod
    def _reject_for_dependency(
        cls,
        key: RegistrationKey[Any],
        dependency: RegistrationKey[Any],
        invalid_key_buffer: Set[RegistrationKey[Any]],
    ) -> None:
        """Reject *key* because *dependency* was rejected, with its reason."""
        cls._reject(
            key,
            f"Dependency {dependency} is invalid: {cls._REJECTED[dependency]}",
            invalid_key_buffer,
        )

    @classmethod
    def _unregistered(cls, key: RegistrationKey[Any]) -> bool:
        """Whether resolution rejected *key* before registering it."""
        return key in cls._REJECTED and not cls.in_registry(key)

    @classmethod
    def _expansion(cls, key: RegistrationKey[Any]) -> Set[RegistrationKey[Any]]:
        """A key plus the variant keys derived from it, valid or not.

        Invalid keys are included on purpose: a parent derives one combination
        per key its dependency expands to, and a combination using an invalid
        key is rejected with that key's reason. Returning only the valid keys
        from a first expansion, and every key from a cached one, made a parent's
        combinations depend on whether its dependency had been expanded before.

        Only "variant" edges count. Taking every out-edge also swept in the
        "child" edges to the key's dependencies, so a caller received another
        configuration's key as though it were an alternative to this one, and
        generated a spurious parent variant from it.
        """
        return {
            child
            for _, child, edge_type in cls._DEPENDENCY_DAG.out_edges(key, data="type")
            if edge_type == "variant"
        } | {key}

    @classmethod
    def _prune_variant_keys(cls, keep: Callable[[RegistrationKey[Any]], bool]) -> None:
        """Drop the keys that fail *keep* from every scalar dependency's variants.

        Expansion writes a dependency's derived keys into the variants of the
        parameter holding it, rejected ones included, because the parent needs
        them to derive and reject its own combinations. Once that is done, a
        rejected key left there is one that nothing can retrieve.

        Container dependencies are left alone. Their variants are declared, not
        derived, and their positions are the ``variant-<i>`` indexes of the
        derived keys' tags, so dropping one would shift what later ones mean.
        """
        for info in cls._REGISTRY.values():
            config = info.config
            if config is None:
                continue
            for name, field in config.fields.items():
                variants = config.meta[name].variants
                if not variants:
                    continue
                if config.dependency_shape(field_name=name, field=field) is not (
                    DependencyShape.SCALAR
                ):
                    continue
                kept = [
                    variant
                    for variant in variants
                    if not isinstance(variant, RegistrationKey) or keep(variant)
                ]
                if len(kept) != len(variants):
                    config.meta[name].variants = kept

    # Registration APIs

    # Component

    @classmethod
    def from_key(
        cls,
        registration_key: RegistrationKey[T],
        **build_args,
    ) -> T:
        """Build component from key."""
        instance: T = Registry.instantiate(
            registration_key=registration_key, **build_args
        )
        return instance

    @classmethod
    def from_keys(cls, dependency: Any, **build_args) -> Any:
        """
        Build every component in a dependency, keeping the shape it came in.

        A component receives its dependencies as keys, so that it decides when
        each child is built. When the dependency is a container that usually
        means a comprehension per field::

            self.losses = [Registry.from_key(key) for key in losses]
            self.metrics = {name: Registry.from_key(key)
                            for name, key in metrics.items()}

        which says nothing except "build these". ``from_keys`` says it once::

            self.losses = Registry.from_keys(losses)     # list  -> list, in order
            self.metrics = Registry.from_keys(metrics)   # dict  -> dict, same labels

        A single key builds a single component, so a field typed
        ``RegistrationKey | list[RegistrationKey]`` needs no branch. ``None``
        returns ``None``, which is what an unset optional dependency should do.
        Anything that is not a key is passed through untouched.

        ``build_args`` are forwarded to every component built.

        This builds **eagerly**. Keep the loop when a child should only be built
        under some condition -- the laziness is the reason components are handed
        keys rather than instances.
        """
        return map_dependency_keys(
            dependency, lambda key: cls.from_key(key, **build_args)
        )

    @classmethod
    def _component_class(cls, config_info: ConfigurationInfo) -> type:
        """Import the component of *config_info* from the project registering it.

        Raises:
            ``ComponentModuleConflictException``: if its module is already
                imported from another project.
        """
        try:
            return import_class_from_string(cast(str, config_info.component))
        finally:
            # Also when the import failed: the conflict is then the cause.
            cls._check_component_module(config_info)

    @classmethod
    def _check_component_module(cls, config_info: ConfigurationInfo) -> None:
        """Raise if the component module of *config_info* is another project's.

        Python keeps one module per name. When two projects hold a component
        module of the same name, the second one silently received the class of
        the first.
        """
        if config_info.root is None:
            return

        path = cast(str, config_info.component)
        segments = path.split(".")
        for split in range(1, len(segments)):
            module_path = ".".join(segments[:split])
            loaded = getattr(sys.modules.get(module_path), "__file__", None)
            expected, _ = locate_module(module_path, [str(config_info.root)])
            if loaded is None or expected is None:
                continue
            loaded_file = Path(loaded).resolve()
            # Only the module of another project is a conflict. A copy elsewhere,
            # such as the installed version of the scanned library, is a choice
            # of the caller.
            if loaded_file != Path(expected).resolve() and any(
                loaded_file.is_relative_to(root.resolve()) for root in cls._SEEN_ROOTS
            ):
                raise ComponentModuleConflictException(
                    component=path,
                    module=module_path,
                    expected=expected,
                    loaded=loaded,
                )

    @classmethod
    def instantiate(
        cls,
        registration_key: Registration | None = None,
        name: str | None = None,
        namespace: str | None = None,
        tags: Tags = None,
        expected_type: type | None = None,
        **build_args,
    ) -> Any:
        """
        Builds a ``Component`` instance from its bounded ``Configuration``
        via the implicit ``RegistrationKey``.

        Args:
            registration_key: the ``RegistrationKey`` used to register the
                ``Configuration`` class.
            name: the ``name`` attribute of ``RegistrationKey``
            tags: the ``tags`` attribute of ``RegistrationKey``
            namespace: the ``namespace`` attribute of ``RegistrationKey``
            expected_type: type of the component to be cast
            build_args: additional custom component constructor args

        Returns:
            The built component instance, carrying a ``registration_key``
            attribute with the key that built it and a ``build_args`` attribute
            with the overrides it was built with. Components that cannot hold
            attributes are returned without them.

        Raises:
            ``InvalidConfigurationTypeException``: if there's a mismatch between
                the ``Configuration`` class used during registration and the type of the
              built ``Configuration`` instance using the registered
            ``constructor`` method (see ``ConfigurationInfo`` arguments).

            ``NotBoundException``: if the ``Configuration`` is not bound to
                any component.
        """
        if not cls.expanded:
            raise NotExpandedException()

        registration_key = RegistrationKey.parse(
            registration_key=registration_key, name=name, tags=tags, namespace=namespace
        )

        if not cls.in_registry(registration_key=registration_key):
            raise NotRegisteredException(
                registration_key=registration_key,
                suggestions=suggest_keys(registration_key, cls._REGISTRY),
                reason=cls._REJECTED.get(registration_key),
            )

        config_info: ConfigurationInfo = cls._REGISTRY[registration_key]
        config = config_info.config

        if config_info.component is None:
            raise NotBoundException(registration_key=registration_key)

        component_class = cls._component_class(config_info)

        if expected_type is not None and not issubclass(component_class, expected_type):
            raise TypeError(
                f"'{config_info.component}' resolves to {component_class.__name__}, "
                f"which is not a subclass of {expected_type.__name__}."
            )

        # A build argument replaces its dependency, which is then not built.
        component_args = {
            name: cls.from_keys(value)
            if config_info.builds(name) and any(iter_dependency_keys(value))
            else value
            for name, value in config.values.items()
            if name not in build_args
        }
        component = component_class(**component_args, **build_args)

        # A built component is otherwise anonymous: it holds the values its
        # configuration carried, but nothing that says which key produced it or
        # what the caller overrode. Both are needed to write down a run that can
        # be repeated, and this is the only place that has the component and the
        # key at the same time. Components that cannot hold attributes (``__slots__``,
        # a restricted ``__setattr__``) are left as they are: failing to annotate
        # a component is not a reason to fail building it. Both refusals reject
        # the first assignment, so a component is annotated with both attributes
        # or with neither.
        #
        # The copy is shallow on purpose: these are the objects the constructor
        # was handed, and a deep copy would record something other than what was
        # built -- when it could be copied at all.
        try:
            component.registration_key = registration_key
            component.build_args = dict(build_args)
        except AttributeError:
            pass

        return component

    # Configuration

    @classmethod
    def register_configuration(
        cls,
        config: cinnamon.configuration.Configuration,
        name: str | None = None,
        namespace: str | None = None,
        tags: Tags = None,
        component: str | None = None,
        run_method: str | None = None,
        key: RegistrationKey[Any] | None = None,
        build_dependencies: BuildDependencies = False,
    ):
        """
        Registers a ``Configuration`` in the registry.
        In particular, a ``ConfigurationInfo`` wrapper is stored in the ``Registry``.

        Takes either ``key`` or ``name``, ``namespace`` and ``tags``, as
        :func:`register_class` does. A key passed in is copied, so
        registration never changes the caller's key.

        Args:
            config: `Configuration`` instance
            name: the ``name`` field of ``RegistrationKey``
            namespace: the ``namespace`` field of ``RegistrationKey``
            tags: the ``tags`` field of ``RegistrationKey``,
            component: ``Component`` module path as string
            run_method: ``Component`` method to run when instantiating
                the ``Component`` as runnable
            key: the registration key, in place of ``name``, ``namespace`` and
                ``tags``.
            build_dependencies: the dependencies the component receives built,
                as in :func:`register_class`.

        Returns:
            The built ``RegistrationKey`` instance that can be used to retrieve
            the registered ``ConfigurationInfo``.

        Raises:
            ``NotExpandedException``: if the dependency DAG has not been expanded yet.

            ``AlreadyRegisteredException``: if the ``RegistrationKey`` is already used

            ``NamespaceNotFoundException``: if one of the dependencies of
                ``RegistrationKey`` belongs to a namespace not covered.

            ``TypeError``: if ``key`` is passed together with ``name``,
                ``namespace`` or ``tags``, or if neither ``key`` nor both
                ``name`` and ``namespace`` are passed.
        """
        return cls.register_configuration_from_key(
            config=config,
            registration_key=_registration_key(
                key=key, name=name, namespace=namespace, tags=tags
            ),
            component=component,
            run_method=run_method,
            build_dependencies=build_dependencies,
        )

    @classmethod
    def register_configuration_from_key(
        cls,
        config: cinnamon.configuration.Configuration,
        registration_key: RegistrationKey[Any],
        component: str | None = None,
        run_method: str | None = None,
        build_dependencies: BuildDependencies = False,
    ) -> RegistrationKey[Any]:
        """
        Register a ``Configuration`` under a key you already hold.

        ``register_configuration`` takes ``name``, ``namespace`` and ``tags`` and
        assembles the key itself, which is right when that is what you have.
        Resolution is the other case: ``expand_configuration`` derives a variant
        key with ``key.from_variant(...)`` and then had to take it apart into
        three fields for a callee that put them straight back together.

        Registering a key a project declared goes through
        ``register_configuration(key=...)`` instead, which copies it.

        The key is used **as given**, not copied. It therefore keeps whatever
        ``description`` and ``special_tags`` it arrived with, where the
        rebuilt key lost them and started from empty.

        Args:
            config: the ``Configuration`` instance to register.
            registration_key: the key to register it under.
            component: component module path, as a string.
            run_method: component method to run when it is instantiated as
                runnable.
            build_dependencies: the dependencies the component receives built,
                as in :func:`register_class`.

        Returns:
            The key it registered, which is the one passed in.

        Raises:
            ``AlreadyExpandedException``: if the dependency DAG has been expanded.

            ``AlreadyRegisteredException``: if the key is already used.

            ``NamespaceNotFoundException``: if one of the dependencies belongs to
                a namespace not covered.

            ``ValueError``: if ``build_dependencies`` names a parameter that is
                not a dependency.
        """
        if cls.expanded:
            raise AlreadyExpandedException()

        if not isinstance(build_dependencies, bool):
            if isinstance(build_dependencies, str):
                raise TypeError(
                    f"build_dependencies is a set of names, such as "
                    f"{{'{build_dependencies}'}}, and not a string."
                )
            build_dependencies = frozenset(build_dependencies)
            unknown = build_dependencies - config.dependencies.keys()
            if unknown:
                raise ValueError(
                    f"build_dependencies of {registration_key} names "
                    f"{sorted(unknown)}, which are not dependencies of "
                    f"'{type(config).__name__}'. Its dependencies are "
                    f"{sorted(config.dependencies)}."
                )

        namespace = registration_key.namespace

        # Check if already registered
        if cls.in_registry(registration_key=registration_key):
            raise AlreadyRegisteredException(registration_key=registration_key)

        # Store configuration in registry
        cls._REGISTRY[registration_key] = ConfigurationInfo(
            config=config,
            component=component,
            run_method=run_method,
            root=cls._LOADING_ROOT,
            build_dependencies=build_dependencies,
        )
        if run_method is not None:
            registration_key.special_tags.add("__runnable")

        # Add to dependency graph
        cls._DEPENDENCY_DAG.add_node(registration_key)
        if not len(cls._DEPENDENCY_DAG.in_edges(registration_key)):
            cls._DEPENDENCY_DAG.add_edge(cls._ROOT_KEY, registration_key, type="child")

        # include dependencies
        for dependency_name, dependency in config.dependencies.items():
            # A dependency field holds a key, a list of them, or a dict of
            # them -- and each declared variant is a whole value of that same
            # shape. Every key reachable from any of them becomes a child edge.
            declared_variants = config.meta[dependency_name].variants

            # The field's own value has to reference registrations. A nested
            # Configuration instance, or any other stray value, cannot become a
            # DAG edge -- say so here rather than dropping it silently.
            for member in dependency_members(dependency):
                if not isinstance(member, RegistrationKey):
                    raise TypeError(
                        f"Dependency '{dependency_name}' holds "
                        f"{type(member).__name__!r} where a RegistrationKey was "
                        f"expected."
                    )

            # Declared variants stay lenient: Param(variants=[...]) may mix
            # keys with plain sentinel values, and only the keys are nodes.
            for dep in itertools.chain.from_iterable(
                iter_dependency_keys(candidate)
                for candidate in [dependency, *declared_variants]
            ):
                if not cls.in_graph(dep):
                    cls._DEPENDENCY_DAG.add_node(dep)

                cls._DEPENDENCY_DAG.add_edge(registration_key, dep, type="child")

                if dep.namespace != namespace:
                    if not cls.is_namespace_covered(dep):
                        raise NamespaceNotFoundException(
                            registration_key=registration_key,
                            namespaces=cls._EXP_NAMESPACES,
                            missing_namespace=dep.namespace,
                        )
                    cls.load_registrations(
                        directory=cls._MODULE_MAPPING[dep.namespace], external=True
                    )

        return registration_key

    @classmethod
    def resolve_configuration(
        cls, config: cinnamon.configuration.Configuration
    ) -> cinnamon.configuration.Configuration:
        """
        Replace every dependency key with the ``Configuration`` it names.

        Container shapes survive: a ``list[RegistrationKey]`` field becomes a
        list of configurations in the same order, a ``dict[str, RegistrationKey]``
        keeps its labels. Members that are already resolved are left alone, so
        the call is idempotent. A variant key that resolution rejected before
        registering it stays a key, since no configuration exists under it.

        This runs on throwaway copies during validation. The *registered*
        configuration keeps its raw keys, which is what components receive --
        they call ``Registry.from_key`` on them to build their own children.
        """

        def resolve(dependency_key: RegistrationKey[Any]) -> Any:
            return Registry.retrieve_configuration(registration_key=dependency_key)

        def resolve_variant(dependency_key: RegistrationKey[Any]) -> Any:
            # A dependency variant rejected before registration has no
            # configuration; expand_configuration rejects the combinations using
            # it, so it stays a key here rather than stopping resolution. Any
            # other unregistered key still raises NotRegisteredException.
            if Registry._unregistered(dependency_key):
                return dependency_key
            return resolve(dependency_key)

        for dependency_name, dependency in config.dependencies.items():
            resolved = map_dependency_keys(dependency, resolve)
            if resolved is not dependency:
                # A resolved field holds configurations where its annotation says
                # keys, so assignment validation would reject it. The copy is
                # internal and never reaches a component.
                object.__setattr__(config, dependency_name, resolved)

            config.meta[dependency_name].variants = [
                map_dependency_keys(variant_value, resolve_variant)
                for variant_value in config.meta[dependency_name].variants
            ]

        return config

    @classmethod
    def _retrieve(
        cls,
        registration_key: Registration | None = None,
        name: str | None = None,
        namespace: str | None = None,
        tags: Tags = None,
    ) -> ConfigurationInfo:
        """
            Retrieves a ``ConfigurationInfo`` instance from the registry via
            its ``RegistrationKey``.

        Args:
            registration_key: key used to register the configuration
            name: the ``name`` field of ``RegistrationKey``
            namespace: the ``namespace`` field of ``RegistrationKey``
            tags: the ``tags`` field of ``RegistrationKey``

        Returns:
            config: the built configuration instance
        """

        parsed_key: RegistrationKey = RegistrationKey.parse(
            registration_key=registration_key, name=name, tags=tags, namespace=namespace
        )

        if not cls.in_registry(registration_key=parsed_key):
            raise NotRegisteredException(
                registration_key=parsed_key,
                suggestions=suggest_keys(parsed_key, cls._REGISTRY),
                reason=cls._REJECTED.get(parsed_key),
            )

        return cls._REGISTRY[parsed_key]

    @classmethod
    def retrieve_configuration(
        cls,
        registration_key: Registration | None = None,
        name: str | None = None,
        namespace: str | None = None,
        tags: Tags = None,
    ) -> cinnamon.configuration.Configuration:
        """
            Retrieves a ``Configuration`` instance from the registry
            via its ``RegistrationKey``.

        Args:
            registration_key: key used to register the configuration
            name: the ``name`` field of ``RegistrationKey``
            namespace: the ``namespace`` field of ``RegistrationKey``
            tags: the ``tags`` field of ``RegistrationKey``

        Returns:
            config: the built configuration instance
        """
        return cls._retrieve(
            registration_key=registration_key, name=name, namespace=namespace, tags=tags
        ).config

    @classmethod
    def retrieve_configuration_info(
        cls,
        registration_key: Registration | None = None,
        name: str | None = None,
        namespace: str | None = None,
        tags: Tags = None,
    ) -> ConfigurationInfo:
        """
            Retrieves a ``Configuration`` instance from the registry
            via its ``RegistrationKey``.

        Args:
            registration_key: key used to register the configuration
            name: the ``name`` field of ``RegistrationKey``
            namespace: the ``namespace`` field of ``RegistrationKey``
            tags: the ``tags`` field of ``RegistrationKey``

        Returns:
            The ConfigurationInfo stored under the parsed key.
        """
        return cls._retrieve(
            registration_key=registration_key, name=name, namespace=namespace, tags=tags
        )

    @classmethod
    def registered_items(
        cls,
    ) -> "ItemsView[RegistrationKey[Any], ConfigurationInfo]":
        """
        Return a read-only view over ``(key, ConfigurationInfo)`` pairs.

        Public counterpart to ``_REGISTRY`` for consumers that need to walk the
        whole registry (the static analyzer, reporting tools) without depending
        on the internal container.
        """
        return cls._REGISTRY.items()

    @classmethod
    def unresolved_keys(cls) -> Set["RegistrationKey[Any]"]:
        """
        Keys that something depends on but nothing registered.

        Meaningful between ``load`` and ``dag_resolution``: registration adds a
        node for every referenced key, so anything in the graph without a
        registry entry is a broken reference. After a successful ``build`` the
        set is empty, since resolution would have failed.
        """
        nodes = set(cls._DEPENDENCY_DAG.nodes) - {cls._ROOT_KEY}
        return nodes - set(cls._REGISTRY)

    @classmethod
    def retrieve_keys(
        cls,
        names: Union[List[str], str] | None = None,
        namespaces: Union[List[str], str] | None = None,
        tags: Tags = None,
        special_tags: Tags = None,
        keys: List[RegistrationKey[T]] | None = None,
        variants: Mapping[str, Any] | None = None,
        untagged: bool = False,
    ) -> List[RegistrationKey[Any]]:
        """
        Retrieves ``RegistrationKey`` via given name, tags, namespaces filters.
        The search can be limited to a fixed set of keys, optionally given in input.

        Args:
            names: a name or a list of names to filter registration keys.
            namespaces: a namespace or a list of namespaces to filter registration keys.
            tags: a tag set to filter registration keys.
            special_tags: a special tag set to filter registration keys.
            keys: an optional list of ``RegistrationKey`` on which to apply the search.
            variants: values of variant parameters a key must have, default
                values included. A dotted name such as ``loader.category``
                reads the variant parameter of the key held by ``loader``.
                Only available after expansion.
            untagged: keep only keys whose registration was given no tags. Tags
                that variant expansion generated do not count, so the variants
                of an untagged registration match as well.

        Returns:
            Matching RegistrationKey instances.
        """

        candidates = keys if keys is not None else list(cls._REGISTRY.keys())

        return [
            key
            for key in candidates
            if match_name(name=key.name, names=names)
            and match_namespace(namespace=key.namespace, namespaces=namespaces)
            and match_tags(a_tags=key.tags, b_tags=tags)
            and match_tags(a_tags=key.special_tags, b_tags=special_tags)
            and cls._match_variants(key=key, variants=variants)
            and (not untagged or not cls.retrieve_user_tags(key))
        ]

    @classmethod
    def retrieve_user_tags(cls, key: RegistrationKey[Any]) -> frozenset[str]:
        """The tags ``key`` was registered with, without those variants generated."""
        return key.tags - cls._GENERATED_TAGS.get(key, frozenset())

    @classmethod
    def retrieve_variant_values(cls, key: RegistrationKey[Any]) -> Dict[str, Any]:
        """The value of every variant parameter of ``key``, defaults included.

        Empty for a key whose configuration has no variant parameter.
        """
        return dict(cls._VARIANT_VALUES.get(key, {}))

    @classmethod
    def _match_variants(
        cls, key: RegistrationKey[Any], variants: Mapping[str, Any] | None
    ) -> bool:
        if not variants:
            return True
        missing = object()
        for path, expected in variants.items():
            value: Any = key
            for name in path.split(RegistrationKey.HIERARCHY_SEPARATOR):
                if not isinstance(value, RegistrationKey):
                    return False
                value = cls._VARIANT_VALUES.get(value, {}).get(name, missing)
                if value is missing:
                    return False
            if value != expected:
                return False
        return True

    @classmethod
    def retrieve_runnable_keys(cls) -> List[RegistrationKey[Any]]:
        """Return keys marked runnable (run_method set)."""
        return cls.retrieve_keys(special_tags={"__runnable"})


Registry.initialize()
