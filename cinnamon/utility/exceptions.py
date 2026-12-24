# Copyright (c) 2023-2026 Federico Ruggeri
# SPDX-License-Identifier: MIT
from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, List, Optional, Union

if TYPE_CHECKING:
    from cinnamon.registry import RegistrationKey
    from cinnamon.utility.suggestions import KeySuggestion


def _suggestion_block(suggestions: "List[KeySuggestion] | None") -> str:
    """Render "did you mean" lines, or nothing when there is no near match."""
    if not suggestions:
        return ""
    lines = [f"{os.linesep}Did you mean:"]
    lines += [
        f"  - {suggestion.key}{os.linesep}      ({suggestion.reason})"
        for suggestion in suggestions
    ]
    return os.linesep.join(lines)


__all__ = [
    "AlreadyRegisteredException",
    "NamespaceNotFoundException",
    "NotRegisteredException",
    "NotBoundException",
    "DisconnectedGraphException",
    "NotADAGException",
    "AlreadyExpandedException",
    "NotExpandedException",
    "InvalidDirectoryException",
    "DuplicateNamespaceException",
    "ValidationResult",
    "ValidationFailureException",
    "UnsupportedFieldTypeException",
    "UnresolvedDependencyException",
    "UnresolvedKeyTypeException",
    "UnserializableRuntimeException",
    "VariantKeyCollisionException",
    "ComponentModuleConflictException",
]


class AlreadyRegisteredException(Exception):
    def __init__(
        self,
        registration_key: "RegistrationKey",
        locations: Sequence[str] = (),
    ):
        super(AlreadyRegisteredException, self).__init__(
            f"A configuration has already been registered with the same key! "
            f"Got: {registration_key}"
            + "".join(f"{os.linesep}  registered at {place}" for place in locations)
        )


class NamespaceNotFoundException(Exception):
    def __init__(
        self,
        registration_key: "RegistrationKey",
        namespaces: List[str],
        missing_namespace: Optional[str] = None,
    ):
        hint = ""
        if missing_namespace is not None:
            from cinnamon.utility.suggestions import closest_string

            match = closest_string(missing_namespace, namespaces)
            hint = (
                f"{os.linesep}Did you mean namespace '{match}'?"
                if match is not None
                else ""
            )

        super(NamespaceNotFoundException, self).__init__(
            f"The registration key namespace cannot be found. {os.linesep}"
            f"Key: {registration_key}{os.linesep}"
            f"Missing namespace: {missing_namespace}{os.linesep}"
            f"Known namespaces: {namespaces}{hint}{os.linesep}"
            f"Please, make sure you add the main directory containing that namespace "
            f"when calling Registry.build()"
        )


class NotRegisteredException(Exception):
    def __init__(
        self,
        registration_key: "RegistrationKey",
        suggestions: "Optional[List[KeySuggestion]]" = None,
        reason: Optional[str] = None,
    ):
        super(NotRegisteredException, self).__init__(
            f"Key {registration_key} was rejected during resolution: {reason}"
            if reason is not None
            else f"Could not find key {registration_key}. Did you register it?"
            f"{_suggestion_block(suggestions)}"
        )


class UnresolvedDependencyException(AttributeError):
    """A condition read a parameter of a dependency that is still a key."""

    def __init__(
        self,
        condition_name: str,
        source: str,
        attribute: Optional[str],
        registration_key: "RegistrationKey",
    ):
        super().__init__(
            f"Condition {condition_name} of {source} reads '{attribute}' from the key "
            f"{registration_key}, which is not resolved. During resolution, a "
            f"condition can read the parameters of the direct dependencies of its "
            f"configuration, but not those of their dependencies. Declare the "
            f"condition on the configuration that holds this key."
        )


class NotBoundException(Exception):
    def __init__(self, registration_key: "RegistrationKey"):
        super(NotBoundException, self).__init__(
            f"Registered configuration {registration_key} is not bound to a component."
            f" Did you bind it?"
        )


class DisconnectedGraphException(Exception):
    def __init__(self, nodes):
        super().__init__(f"Disconnected graph! Nodes {nodes} are not connected!")


class NotADAGException(Exception):
    def __init__(self, edges):
        super().__init__(
            f"The built graph is not a DAG! {os.linesep}"
            f"Please find below the edge list: {os.linesep}"
            f"{self.build_edge_view(edges)}"
        )

    def build_edge_view(self, edges):
        view = []
        for edge in edges:
            node_view = f"{edge[0]} -> {edge[1]}"
            view.append(node_view)
        return os.linesep.join(view)


class VariantKeyCollisionException(Exception):
    """Two variants of one configuration derive the same registration key.

    A variant's key is its parent's key plus the tags the varied fields
    contribute. Fields whose alternatives are ``RegistrationKey`` instances
    contribute the *child's tags* and nothing else, so two children that differ
    only by name -- ``loader-csv`` and ``loader-json``, both untagged -- derive
    one key between them. The registry used to keep whichever arrived last,
    silently, and when the derived key equalled the parent's own it also added
    a self-loop to the dependency graph.

    Tag the alternatives so they are distinguishable, or vary a field whose
    values carry tags of their own.
    """

    def __init__(self, key, variant_key, values, previous=None):
        if variant_key == key:
            what = (
                f"derives its own parent's key, {variant_key}, so the variant "
                f"and the configuration it varies cannot be told apart"
            )
        else:
            what = (
                f"derives {variant_key}, which {self.describe(previous)} "
                f"already derives"
            )
        super().__init__(
            f"Variant {self.describe(values)} of {key} {what}.{os.linesep}"
            f"Every alternative of a varied field has to contribute a "
            f"distinguishing tag: alternatives given as registration keys "
            f"contribute their own tags, and two untagged alternatives "
            f"therefore contribute nothing to tell them apart."
        )

    @staticmethod
    def describe(values) -> str:
        if values is None:  # pragma: no cover - only the equal-to-parent case
            return "<none>"
        described = ", ".join(f"{name}={value}" for name, value in values.items())
        return "{" + described + "}"


class AlreadyExpandedException(Exception):
    def __init__(self):
        super().__init__(
            "The registration graph has already been expanded!"
            " No further registrations are allowed."
        )


class NotExpandedException(Exception):
    def __init__(self):
        super().__init__(
            "The registration graph has yet to be expanded!"
            " Configuration retrieval is not allowed."
        )


class ComponentModuleConflictException(Exception):
    """Two projects hold a component module of the same name.

    Python keeps one module per name, so the component of one project would be
    built from the class of the other.
    """

    def __init__(self, component: str, module: str, expected: str, loaded: str):
        super().__init__(
            f"Component '{component}' belongs to {expected}, but module "
            f"'{module}' is already imported from {loaded}, which is part of "
            f"another project.{os.linesep}"
            f"Build the projects in separate processes, or give the module a "
            f"unique name."
        )


class UnserializableRuntimeException(Exception):
    """A registered value that cannot travel to another process.

    Raised by ``Registry.freeze_runtime`` rather than by the worker that would
    have failed to unpickle it, so the offending key and field are named while
    there is still a stack that says which registration they came from.
    """

    def __init__(self, registration_key: Any, field: str, reason: Exception):
        super().__init__(
            f"Cannot freeze the runtime: '{registration_key}' holds a value in"
            f" field '{field}' that cannot be serialized. {os.linesep}"
            f"Reason: {reason}"
        )
        self.registration_key = registration_key
        self.field = field


class InvalidDirectoryException(Exception):
    def __init__(self, directory: Union[str, Path]):
        super().__init__(
            f"The directory path does not exist or is not a directory. {os.linesep}"
            f"Path: {directory}"
        )


class DuplicateNamespaceException(RuntimeWarning):
    """Two directories claim one namespace, so the build stops.

    A ``RuntimeWarning`` subclass only so that ``except RuntimeWarning``,
    which caught this collision before it had a type of its own, still
    catches it. It is always raised, never emitted as a warning.
    """

    def __init__(
        self, namespace: str, claimed: Union[str, Path], directory: Union[str, Path]
    ):
        super().__init__(
            f"Found duplicate namespace: {namespace}. It is already mapped to "
            f"{claimed}, so {directory} cannot also claim it. Rename one of the "
            f"two namespaces."
        )
        self.namespace = namespace
        self.claimed = claimed
        self.directory = directory


@dataclass
class ValidationResult:
    """
    Stores conditions evaluation result (see ``Configuration.validate()``).

    Args:
        passed: True if all conditions are True
        error_message: describes which condition failed during the evaluation process.
    """

    passed: bool
    source: str
    error_message: Optional[str] = None

    @property
    def stack_trace(self):
        return f"""
            Source: {self.source}.
            Message: {self.error_message}
        """


class ValidationFailureException(Exception):
    def __init__(self, validation_result: ValidationResult):
        super().__init__(
            f"Source: {validation_result.source}{os.linesep}"
            f"The validation process has failed!{os.linesep}"
            f"Passed: {validation_result.passed}{os.linesep}"
            f"Error message: {validation_result.error_message}"
        )


class UnsupportedFieldTypeException(Exception):
    """A ``Configuration`` field is typed as something too heavy to configure.

    Raised in place of pydantic's schema-generation error, whose advice --
    "set ``arbitrary_types_allowed=True``" -- is correct for pydantic and
    exactly wrong here: taking it merges the component and configuration
    concepts that cinnamon exists to keep apart.
    """

    def __init__(
        self,
        configuration_name: str,
        field_type: Optional[str] = None,
        field_name: Optional[str] = None,
    ):
        where = f"Field '{field_name}' on" if field_name else "A field on"
        what = f" is annotated '{field_type}', which" if field_type else ", which"

        super().__init__(
            f"{where} configuration '{configuration_name}'{what} cannot be used "
            f"as a configuration value.{os.linesep}{os.linesep}"
            f"Configurations stay lightweight: they describe what a component "
            f"needs, they do not hold it. Either pass the parameters the object "
            f"is built from, or register it as its own component and depend on "
            f"it with a RegistrationKey:{os.linesep}"
            f"    child: RegistrationKey = RegistrationKey("
            f"name=..., namespace=...){os.linesep}{os.linesep}"
            f"Pydantic's own advice for this error -- arbitrary_types_allowed=True "
            f"-- does lift the restriction, at the cost of deep-copying that "
            f"object once per configuration and twice per variant during "
            f"expansion."
        )


class UnresolvedKeyTypeException(Exception):
    """The type parameter of a key field names a type not defined at run time.

    Raised in place of pydantic's "not fully defined" error when the name it
    cannot resolve sits inside ``RegistrationKey[...]``. Pydantic advises to
    define the name and rebuild the model, which means importing the component
    module that a string binding exists to avoid.
    """

    def __init__(self, configuration_name: str, field_name: str, type_name: str):
        super().__init__(
            f"Field '{field_name}' on configuration '{configuration_name}' names "
            f"'{type_name}' as the type parameter of a RegistrationKey, and "
            f"'{type_name}' is not defined at run time.{os.linesep}{os.linesep}"
            f"Write the parameter as the dotted import path of the type, and "
            f"import its module under TYPE_CHECKING for type checkers:"
            f"{os.linesep}"
            f"    if TYPE_CHECKING:{os.linesep}"
            f"        import mypackage.components{os.linesep}"
            f"    {field_name}: RegistrationKey['mypackage.components."
            f"{type_name}'] = Param(...)"
        )
