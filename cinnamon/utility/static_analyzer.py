# Copyright (c) 2023-2026 Federico Ruggeri
# SPDX-License-Identifier: MIT
"""
Static analyzer for cinnamon bound components.

Verifies that configurations are registered correctly with the components
they are bound to. This framework does *not* require a ``Component`` class:
components are plain Python classes referenced by a fully-qualified string path
(see ``Registry.instantiate``). The analyzer therefore checks:

* that the component path imports to a class;
* that the configuration's fields are compatible with the component's ``__init__``;
* that a configuration bound to no component is reported as a warning,
    not an error."""

from __future__ import annotations

import ast
import inspect
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Set, Tuple, Union

from cinnamon.configuration import Configuration
from cinnamon.registry import Registry
from cinnamon.utility.exceptions import ComponentModuleConflictException
from cinnamon.utility.registration import import_class_from_string, locate_module
from cinnamon.utility.suggestions import closest_string

Key = Tuple[str, str, frozenset]
Analysis = Dict[Key, Tuple[bool, List[str], List[str]]]


@dataclass(frozen=True)
class _ComponentSignature:
    """Hashable summary of a component's ``__init__`` signature."""

    params: frozenset
    required: frozenset
    positional_only: frozenset
    accepts_var_args: bool
    accepts_var_kwargs: bool


@lru_cache(maxsize=256)
def _get_component_signature(component_path: str) -> _ComponentSignature:
    """
    Import *component_path* and inspect its ``__init__``.

    The result is cached, so repeated lookups for the same component are O(1).
    """
    try:
        component_cls = import_class_from_string(component_path)
    except (ModuleNotFoundError, AttributeError) as exc:
        raise RuntimeError(
            f"Component '{component_path}' cannot be imported: {exc}"
        ) from exc

    return _signature_of(component_cls, component_path)


def _signature_of(component_cls: type, component_path: str) -> _ComponentSignature:
    """Inspect the ``__init__`` of an imported component."""
    try:
        # component_cls is a class object; mypy reads the attribute access as
        # an instance lookup and warns about subclass variance.
        init_sig = inspect.signature(component_cls.__init__)  # type: ignore[misc]
    except (TypeError, ValueError) as exc:
        raise RuntimeError(
            f"Cannot inspect __init__ of '{component_path}': {exc}"
        ) from exc

    params: set[str] = set()
    required: set[str] = set()
    positional_only: set[str] = set()
    accepts_var_args = accepts_var_kwargs = False

    for name, param in init_sig.parameters.items():
        if name == "self":
            continue
        if param.kind == inspect.Parameter.VAR_KEYWORD:
            accepts_var_kwargs = True
            continue
        if param.kind == inspect.Parameter.VAR_POSITIONAL:
            accepts_var_args = True
            continue
        if param.kind == inspect.Parameter.POSITIONAL_ONLY:
            # ``Registry.from_key`` builds a component with
            # ``component_class(**component_args)``. A positional-only
            # parameter cannot be filled that way whatever the configuration
            # says, so it is a binding defect and not a field to match.
            positional_only.add(name)
            continue
        params.add(name)
        if param.default is inspect.Parameter.empty:
            required.add(name)

    return _ComponentSignature(
        params=frozenset(params),
        required=frozenset(required),
        positional_only=frozenset(positional_only),
        accepts_var_args=accepts_var_args,
        accepts_var_kwargs=accepts_var_kwargs,
    )


def _check_component_path(component_path: str) -> Tuple[List[str], List[str]]:
    """
    Verify a component path as far as is possible without importing it.

    Returns ``(errors, warnings)``. Walks the path segment by segment through
    :func:`locate_module`, which touches the filesystem only.

    The walk stops at the first segment that is not a module -- normally the
    class name. What that means depends on how much is left over:

    * nothing resolved at all -> the top-level package is missing, which is
    unambiguous and an error;
    * everything but the last segment resolved -> as verified as it gets;
    * something in between -> either a wrong module path or a nested class, and
    no amount of filesystem inspection can tell those apart, so it is a
    warning rather than an error.

    When the whole module path resolves, the module's source is parsed (never
    executed) for a top-level binding of the class name. A class, a function, an
    assignment and an import all count, so a re-export such as
    ``sklearn/svm/__init__.py``, which defines no classes of its own, still
    passes. A name absent from that source is a warning, since another module
    may still inject it at run time; only ``--deep`` can tell. A module that can bind
    names at run time (``from x import *``, a module-level ``__getattr__``,
    ``globals()``, ``setattr``, ``sys.modules``) and a module without Python
    source are not judged at all.
    """
    segments = component_path.split(".")
    if len(segments) < 2:
        return (
            [
                f"Component '{component_path}' is not a dotted path; "
                f"expected something like 'package.module.ClassName'."
            ],
            [],
        )

    resolved = 0
    module_origin: Optional[str] = None
    for split in range(1, len(segments)):
        # Presence is reported by `missing`, not by `origin`: a namespace
        # package (a directory with no __init__.py) resolves perfectly well and
        # still has no file of its own to point at.
        origin, missing = locate_module(".".join(segments[:split]))
        if missing is not None:
            break
        resolved = split
        module_origin = origin

    if resolved == 0:
        return (
            [
                f"Component '{component_path}' cannot be found: no module or "
                f"package named '{segments[0]}' is importable."
            ],
            [],
        )

    if resolved < len(segments) - 1:
        unresolved = segments[resolved]
        return (
            [],
            [
                f"Component '{component_path}': '{'.'.join(segments[:resolved])}' "
                f"resolves, but '{unresolved}' is not a module. That is expected "
                f"for a nested class, and a typo otherwise -- run with deep "
                f"analysis to be sure."
            ],
        )

    names = _top_level_names(module_origin) if module_origin else None
    class_name = segments[-1]
    if names is not None and class_name not in names:
        module_path = ".".join(segments[:-1])
        # A warning, not an error: another module can still inject the name at
        # run time (lightning's _graveyard does exactly that), and only an import
        # can tell. `cmn-check --strict` turns it into a failure.
        return (
            [],
            [
                f"Component '{component_path}': module '{module_path}' does not "
                f"bind '{class_name}' in its source.{_class_hint(component_path)} "
                f"A name injected by another module at run time looks the same "
                f"-- run with deep analysis to be sure."
            ],
        )

    return [], []


_DYNAMIC_CALLS = frozenset({"globals", "setattr", "vars", "exec"})


def _statements(body: List[ast.stmt]) -> Iterator[ast.stmt]:
    """Every statement executed at module level, without entering defs."""
    for node in body:
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for block in ("body", "orelse", "finalbody"):
            yield from _statements(getattr(node, block, []))
        for handler in getattr(node, "handlers", []):
            yield from _statements(handler.body)
        for case in getattr(node, "cases", []):
            yield from _statements(case.body)


@lru_cache(maxsize=64)
def _parse(origin: str, modified: int) -> Optional[ast.Module]:
    """Parse a source file, once per version of it. ``None`` if it cannot be."""
    try:
        return ast.parse(Path(origin).read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError, ValueError):
        return None


def _source_tree(origin: str) -> Optional[ast.Module]:
    """The syntax tree of a module, or ``None`` without readable Python source."""
    if not (origin.endswith(".py") and Path(origin).is_file()):
        return None
    return _parse(origin, Path(origin).stat().st_mtime_ns)


def _top_level_names(origin: str) -> Optional[Set[str]]:
    """
    Names a module binds at its top level, read from source without running it.

    ``None`` means the answer cannot be known statically. Over-collecting is
    safe -- it only hides an error -- so compound statements contribute every
    name they store anywhere inside them.
    """
    tree = _source_tree(origin)
    if tree is None:
        return None

    names: Set[str] = set()
    for node in _statements(tree.body):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == "__getattr__":
                return None
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    return None
                names.add(alias.asname or alias.name.split(".")[0])
        else:
            for child in ast.walk(node):
                if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                    names.add(child.id)
                elif isinstance(child, ast.ExceptHandler) and child.name:
                    names.add(child.name)
                elif (
                    isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Name)
                    and child.func.id in _DYNAMIC_CALLS
                ):
                    return None
                elif isinstance(child, ast.Attribute) and (
                    # Enum._convert_ (e.g. ssl.Options) binds into the module.
                    child.attr == "_convert_"
                    or (
                        child.attr == "modules"
                        and isinstance(child.value, ast.Name)
                        and child.value.id == "sys"
                    )
                ):
                    return None
    return names


def _unaccepted_fields(
    sig: _ComponentSignature, component_path: str, config: Configuration
) -> Optional[str]:
    """Describe the fields of *config* that the component does not take, if any."""
    # ``**kwargs`` and not ``*args``. A component is built with
    # ``component_class(**component_args)``, so a variadic *positional*
    # parameter can never receive a configuration field: accepting extra
    # fields on the strength of ``*args`` passed the check here and raised
    # ``TypeError: __init__() got an unexpected keyword argument`` at run time,
    # which is the one thing this analyzer exists to find first.
    if sig.accepts_var_kwargs:
        return None
    # Positional-only names are subtracted rather than reported here: the
    # component does declare them, so "does not accept in __init__" names
    # the wrong defect. ``_check_signature`` has a message for them.
    extra = set(config.fields) - sig.params - sig.positional_only
    if not extra:
        return None
    hints = [
        f" Did you mean '{suggestion}' instead of '{name}'?"
        for name in sorted(extra)
        if (suggestion := closest_string(name, sig.params - set(config.fields)))
    ]
    return (
        f"Configuration '{config.__class__.__name__}' defines fields "
        f"{sorted(extra)} that component '{component_path}' does not "
        f"accept in __init__.{''.join(hints)}"
    )


def _source_accepts(component_path: str, fields: Set[str]) -> bool:
    """
    Whether the source of a component seems to take *fields*, without importing it.

    Follows the first base class while it is defined in the same module. A class
    whose ``__init__`` is not found this way is not judged, so it counts as
    accepting.
    """
    module_path, _, class_name = component_path.rpartition(".")
    origin, _ = locate_module(module_path)
    tree = _source_tree(origin) if origin else None
    if tree is None:
        return True

    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    # Popped, so that a class deriving from an imported one of the same name
    # does not lead back to itself.
    node = classes.pop(class_name, None)
    while node is not None:
        for statement in node.body:
            if isinstance(statement, ast.FunctionDef) and statement.name == "__init__":
                arguments = statement.args
                return arguments.kwarg is not None or fields <= {
                    argument.arg for argument in arguments.args + arguments.kwonlyargs
                }
        base = node.bases[0] if node.bases else None
        node = classes.pop(base.id, None) if isinstance(base, ast.Name) else None
    return True


def binding_problem(
    component_path: str, config: Configuration, load: Callable[[], type]
) -> Optional[str]:
    """
    Why a component can never be built from *config*, or ``None``.

    The source is read first. The component is imported, by *load*, only when its
    source suggests a problem, and the import has the last word: a name injected
    at run time or a decorated ``__init__`` is not a problem. A correct project
    therefore imports no component here.

    Two cases are left to ``cmn-check``. A required parameter without a field may
    be supplied by a parent when it builds the component. A missing top-level
    package may be one that is not installed here, and resolving a project does
    not need the packages of its components.
    """
    path_errors, path_warnings = _check_component_path(component_path)
    if path_errors:
        return path_errors[0] if "." not in component_path else None
    path_suspect = bool(path_warnings)
    if not path_suspect and _source_accepts(component_path, set(config.fields)):
        return None

    try:
        component_cls = load()
    except ComponentModuleConflictException as error:
        return str(error)
    except Exception as error:
        # A module that fails for a reason of its own, such as a missing
        # dependency, says nothing about the binding.
        if not path_suspect or not (
            isinstance(error, AttributeError)
            or (
                isinstance(error, ModuleNotFoundError)
                and component_path.startswith(f"{error.name}.")
            )
        ):
            return None
        return (
            f"Component '{component_path}' cannot be imported: {error}."
            f"{_class_hint(component_path)}"
        )

    # A metaclass that builds instances its own way may take other arguments.
    if (
        not isinstance(component_cls, type)
        or type(component_cls).__call__ is not type.__call__
    ):
        return None
    try:
        signature = _signature_of(component_cls, component_path)
    except RuntimeError:
        return None
    return _unaccepted_fields(signature, component_path, config)


def _class_hint(component_path: str) -> str:
    """Suggest a class with a similar name in the module of a component path."""
    module_path, _, class_name = component_path.rpartition(".")
    origin, _ = locate_module(module_path)
    names = _top_level_names(origin) if origin else None
    suggestion = closest_string(class_name, names) if names else None
    return f" Did you mean '{module_path}.{suggestion}'?" if suggestion else ""


def _check_signature(component_path: str, config: Configuration) -> List[str]:
    """Return a list of problems, empty if the signature is compatible."""
    try:
        sig = _get_component_signature(component_path)
    except RuntimeError as exc:
        return [str(exc)]

    config_fields = set(config.fields)
    problems: List[str] = []

    missing_required = sig.required - config_fields
    if missing_required:
        problems.append(
            f"Component '{component_path}' requires parameters "
            f"{sorted(missing_required)} which are missing from configuration "
            f"'{config.__class__.__name__}'."
        )

    unaccepted = _unaccepted_fields(sig, component_path, config)
    if unaccepted is not None:
        problems.append(unaccepted)

    unreachable = config_fields & sig.positional_only
    if unreachable:
        problems.append(
            f"Component '{component_path}' takes {sorted(unreachable)} as "
            f"positional-only parameters, which a keyword call cannot fill, so "
            f"configuration '{config.__class__.__name__}' cannot bind to it."
        )

    return problems


def reset_signature_cache() -> None:
    """
    Drop the memoized component signatures.

    ``_get_component_signature`` caches by import path for the lifetime of the
    process. Call this after reloading or redefining component classes so the
    analyzer re-inspects them.
    """
    _get_component_signature.cache_clear()


def analyze_registry(
    registry: type[Registry] = Registry,
    *,
    raise_on_error: bool = False,
    deep: bool = True,
) -> Analysis:
    """
    Analyze every registered configuration's component binding.

    Returns a mapping ``(name, namespace, tags) -> (ok, errors, warnings)``.
    * ``ok`` is ``True`` when there are no errors.
    * An unbound config (``component is None``) is a warning, not an error,
    since unbound configs are valid when used purely as dependencies.

    Args:
        deep: when ``True`` (the default) each component is imported so its
            ``__init__`` can be checked against the configuration's fields.
            When ``False`` the component path is only resolved on the
            filesystem -- no imports, so no cost proportional to how heavy the
            components are, at the price of catching only path mistakes.
            Importing every component of a torch-based project to look for
            typos costs seconds; the shallow pass costs a tenth of a
            millisecond per component.
    """
    if not registry.expanded:
        raise RuntimeError(
            "Registry must be expanded before running the static analyzer."
        )

    results: Analysis = {}

    for key, info in registry.registered_items():
        if info.config is None:
            continue
        errors: List[str] = []
        warnings: List[str] = []

        if info.component is None:
            warnings.append("Configuration is not bound to any component.")
        elif deep:
            errors.extend(_check_signature(info.component, info.config))
        else:
            path_errors, path_warnings = _check_component_path(info.component)
            errors.extend(path_errors)
            warnings.extend(path_warnings)

        results[(key.name, key.namespace, key.tags)] = (
            not bool(errors),
            errors,
            warnings,
        )

        if errors and raise_on_error:
            raise RuntimeError(f"Binding error for {key!r}: {errors}")

    return results


def print_analysis_summary(results: Analysis) -> None:
    """Print a human-readable summary of *results*."""
    total = len(results)
    ok = sum(1 for ok_flag, _, _ in results.values() if ok_flag)
    warned = sum(1 for _, _, warns in results.values() if warns)
    problems = total - ok

    print("=== Static Analyzer Summary ===")
    print(f"Total registered configurations: {total}")
    print(f"Valid bindings: {ok}")
    print(f"Binding problems: {problems}")
    if problems == 0 and warned == 0:
        print("All bindings are valid!")
        return

    for (name, ns, tags), (ok_flag, errs, warns) in sorted(results.items()):
        if ok_flag and not warns:
            continue
        tag_str = f"tags={tags}" if tags else "no tags"
        print(f"\n  • {name} (ns={ns}, {tag_str})")
        # Labelled, because the shallow pass reports both and only errors count
        # towards the exit status.
        for msg in errs:
            print(f"      [error]   {msg}")
        for msg in warns:
            print(f"      [warning] {msg}")


def quick_validate(
    directory: Union[str, Path],
    *,
    external_dirs: Union[List[str], List[Path], None] = None,
) -> Analysis:
    """
    Build the registry for *directory* and immediately run the analyzer.

    NOTE: ``Registry.build`` already expands the DAG, so we must NOT call
    ``Registry.dag_resolution()`` again here (it would raise
    ``AlreadyExpandedException``).
    """
    Registry.build(directory=directory, external_directories=external_dirs)
    return analyze_registry(Registry, raise_on_error=False)
