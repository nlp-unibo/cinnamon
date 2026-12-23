"""A key whose component can never be built from it is rejected by resolution.

The source of the component is read first, and the component is imported only to
confirm a problem the source suggests. So a correct project resolves without
importing any component, and no key that works is rejected by a guess.
"""

import sys

import pytest

from cinnamon.registry import RegistrationKey, Registry
from cinnamon.utility.exceptions import NotRegisteredException

COMPONENTS = """\
import functools


class Loader:
    def __init__(self, batch_size, *, shuffle=False):
        self.batch_size = batch_size


class ChildLoader(Loader):
    pass


class AnyLoader:
    def __init__(self, **values):
        self.values = values


class PositionalLoader:
    def __init__(self, batch_size, /):
        self.batch_size = batch_size


def renamed(init):
    @functools.wraps(init)
    def wrapper(self, bach_size=0):
        init(self, bach_size)

    del wrapper.__wrapped__
    return wrapper


class DecoratedLoader:
    @renamed
    def __init__(self, batch_size):
        self.batch_size = batch_size


class Meta(type):
    def __call__(cls, bach_size):
        return super().__call__(bach_size)


class MetaLoader(metaclass=Meta):
    def __init__(self, batch_size):
        self.batch_size = batch_size


class Outer:
    class Inner:
        def __init__(self, batch_size):
            self.batch_size = batch_size


class Unreadable:
    class Inner:
        def __init__(self, batch_size):
            self.batch_size = batch_size

        __init__.__signature__ = "not a signature"


def make_loader(batch_size):
    return batch_size
"""

REGISTRATIONS = """\
from cinnamon.configuration import Configuration, Param
from cinnamon.registry import RegistrationKey, register_class


@register_class(name="loader", namespace="binding", component="{component}")
class LoaderConfig(Configuration):
    {field}: int = Param(1, variants=[2])


@register_class(name="task", namespace="binding")
class TaskConfig(Configuration):
    loader: RegistrationKey = RegistrationKey(name="loader", namespace="binding")
"""


@pytest.fixture
def resolve(tmp_path, reset_registry):
    """Resolve a project binding one component, and return its rejection reasons."""

    def forget():
        for name in [name for name in sys.modules if name.startswith("bound_parts")]:
            del sys.modules[name]

    def build(component, field="batch_size", source=COMPONENTS):
        (tmp_path / "configurations").mkdir()
        (tmp_path / "configurations" / "regs.py").write_text(
            REGISTRATIONS.format(component=component, field=field)
        )
        (tmp_path / "bound_parts").mkdir()
        (tmp_path / "bound_parts" / "__init__.py").write_text("")
        (tmp_path / "bound_parts" / "parts.py").write_text(source)
        valid, invalid = Registry.build(directory=tmp_path)
        assert len(valid) + len(invalid) == 4
        assert not (valid and invalid), "one binding decides for all its keys"
        return {str(key): key.metadata for key in invalid}

    forget()
    yield build
    forget()


@pytest.mark.parametrize("name", ["Loader", "ChildLoader", "AnyLoader", "make_loader"])
def test_a_correct_binding_resolves_without_an_import(name, resolve):
    assert resolve(f"bound_parts.parts.{name}") == {}
    assert "bound_parts" not in sys.modules


@pytest.mark.parametrize("name", ["Loader", "ChildLoader"])
def test_a_field_the_component_does_not_take_rejects_every_key(name, resolve):
    """The key, its variant, and what depends on them, with one reason."""
    reasons = resolve(f"bound_parts.parts.{name}", field="bach_size")

    assert len(reasons) == 4
    for reason in reasons.values():
        assert "['bach_size']" in reason
        assert "Did you mean 'batch_size' instead of 'bach_size'?" in reason


@pytest.mark.parametrize(
    ("component", "expected"),
    [
        ("bound_parts.parts.Loadr", "Did you mean 'bound_parts.parts.Loader'?"),
        ("bound_parts.pats.Loader", "cannot be imported"),
        ("Loader", "is not a dotted path"),
    ],
)
def test_a_wrong_component_path_rejects_every_key(component, expected, resolve):
    reasons = resolve(component)

    assert len(reasons) == 4
    assert all(expected in reason for reason in reasons.values())


@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("DecoratedLoader", "bach_size"),
        ("MetaLoader", "bach_size"),
        ("Outer.Inner", "batch_size"),
        ("Unreadable.Inner", "batch_size"),
        ("AnyLoader", "bach_size"),
    ],
)
def test_a_binding_that_only_looks_wrong_is_kept(name, field, resolve):
    """The source is a hint. The imported component decides."""
    assert resolve(f"bound_parts.parts.{name}", field=field) == {}

    key = RegistrationKey(name="loader", namespace="binding")
    assert Registry.from_key(key) is not None


def test_a_package_that_is_not_installed_rejects_nothing(resolve):
    """Resolving needs no component package, so a missing one is no evidence."""
    assert resolve("no_such_package.parts.Loader") == {}


def test_a_component_module_that_fails_to_import_rejects_nothing(resolve):
    """Its own missing dependency says nothing about the binding."""
    source = "import no_such_package\n" + COMPONENTS
    assert resolve("bound_parts.parts.Loader", field="bach_size", source=source) == {}


@pytest.mark.parametrize("source", ["def broken(:\n", COMPONENTS + "globals()\n"])
def test_a_source_that_cannot_be_judged_rejects_nothing(source, resolve):
    assert resolve("bound_parts.parts.Unknown", source=source) == {}


def test_a_positional_only_parameter_is_left_to_the_deep_check(resolve):
    assert resolve("bound_parts.parts.PositionalLoader") == {}


def test_a_rejected_key_explains_itself_when_used(resolve):
    """Asking for it used to answer "Did you register it?"."""
    resolve("bound_parts.parts.Loader", field="bach_size")
    key = RegistrationKey(name="loader", namespace="binding")

    for use in (Registry.from_key, Registry.retrieve_configuration):
        with pytest.raises(NotRegisteredException, match="rejected.*bach_size"):
            use(key)
