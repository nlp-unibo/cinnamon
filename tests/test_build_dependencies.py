"""Components that receive their dependencies built rather than as keys."""

import pickle
from typing import Optional

import pytest

from cinnamon.configuration import Configuration, Param
from cinnamon.registry import RegistrationKey, Registry

NAMESPACE = "built"
PATH = "tests.test_build_dependencies"
PART = RegistrationKey(name="part", namespace=NAMESPACE)
WHOLE = RegistrationKey(name="whole", namespace=NAMESPACE)


class Part:
    built = 0

    def __init__(self, size):
        type(self).built += 1
        self.size = size


class Whole:
    def __init__(self, part, parts, named, sizes, other=None):
        self.part = part
        self.parts = parts
        self.named = named
        self.sizes = sizes
        self.other = other


class PartConfig(Configuration):
    size: int = Param(1, variants=[2])


class WholeConfig(Configuration):
    part: RegistrationKey = Param(PART)
    parts: list[RegistrationKey] = Param([PART, PART])
    named: dict[str, RegistrationKey] = Param({"a": PART})
    sizes: list[int] = Param([1, 2])
    other: Optional[RegistrationKey] = Param(None)


@pytest.fixture
def resolve(reset_registry):
    """Resolve a whole and its part, and return the valid and invalid keys."""

    def build(build_dependencies, part_component=f"{PATH}.Part"):
        Part.built = 0
        Registry.register_configuration(
            PartConfig(), key=PART, component=part_component
        )
        Registry.register_configuration(
            WholeConfig(),
            key=WHOLE,
            component=f"{PATH}.Whole",
            build_dependencies=build_dependencies,
        )
        return Registry.dag_resolution()

    return build


def test_a_component_receives_keys_by_default(resolve):
    resolve(False)
    whole = Registry.from_key(WHOLE)

    assert whole.part == PART
    assert whole.parts == [PART, PART]
    assert Part.built == 0


def test_every_dependency_arrives_built(resolve):
    """In the shape it was declared in, with other values untouched."""
    resolve(True)
    whole = Registry.from_key(WHOLE)

    assert isinstance(whole.part, Part)
    assert [part.size for part in whole.parts] == [1, 1]
    assert whole.parts[0] is not whole.parts[1]
    assert isinstance(whole.named["a"], Part)
    assert whole.sizes == [1, 2]
    assert whole.other is None
    assert Part.built == 4


def test_only_the_named_dependencies_arrive_built(resolve):
    resolve({"part"})
    whole = Registry.from_key(WHOLE)

    assert isinstance(whole.part, Part)
    assert whole.parts == [PART, PART]


@pytest.mark.parametrize("build_dependencies", [True, {"part"}])
def test_a_variant_builds_its_own_dependency(build_dependencies, resolve):
    valid, _ = resolve(build_dependencies)
    sizes = {
        Registry.from_key(key).part.size for key in valid if key.name == WHOLE.name
    }

    assert sizes == {1, 2}


def test_a_build_argument_replaces_the_dependency(resolve):
    resolve({"part"})
    mine = object()

    assert Registry.from_key(WHOLE, part=mine).part is mine
    assert Part.built == 0


def test_another_process_builds_them_too(resolve):
    resolve({"part"})
    runtime = pickle.loads(pickle.dumps(Registry.freeze_runtime()))
    Registry.install_runtime(runtime)

    whole = Registry.from_key(WHOLE)
    assert isinstance(whole.part, Part)
    assert whole.parts == [PART, PART]


@pytest.mark.parametrize("build_dependencies", [True, {"part"}])
def test_an_unbound_dependency_to_build_rejects_the_key(build_dependencies, resolve):
    """It could never be built, so it is found before anything runs."""
    valid, invalid = resolve(build_dependencies, part_component=None)

    assert {key.name for key in valid} == {"part"}
    assert {key.name for key in invalid} == {"whole"}
    assert len(invalid) == 2
    assert all("is not bound to a component" in key.metadata for key in invalid)


def test_an_unbound_dependency_kept_as_a_key_is_valid(resolve):
    _, invalid = resolve(False, part_component=None)
    assert not invalid


def test_a_name_that_is_not_a_dependency_is_refused(resolve):
    with pytest.raises(ValueError, match=r"names \['prt', 'sizes'\]"):
        resolve({"prt", "sizes"})


def test_a_string_is_refused(resolve):
    with pytest.raises(TypeError, match="{'part'}"):
        resolve("part")


def test_the_decorators_take_it(tmp_path, reset_registry):
    """Both decorators, through an ordinary build."""
    (tmp_path / "configurations").mkdir()
    (tmp_path / "configurations" / "regs.py").write_text(
        f"""\
from cinnamon.configuration import Configuration
from cinnamon.registry import RegistrationKey, register_class, register_method


@register_class(name="part", namespace="{NAMESPACE}", component="{PATH}.Part")
class PartConfig(Configuration):
    size: int = 1


@register_class(
    name="one",
    namespace="{NAMESPACE}",
    component="{PATH}.Part",
    build_dependencies=True,
)
class OneConfig(Configuration):
    size: RegistrationKey = RegistrationKey(name="part", namespace="{NAMESPACE}")

    @classmethod
    @register_method(
        name="two",
        namespace="{NAMESPACE}",
        component="{PATH}.Part",
        build_dependencies={{"size"}},
    )
    def two(cls):
        return cls()
"""
    )
    _, invalid = Registry.build(directory=tmp_path)

    assert not invalid
    for name in ("one", "two"):
        built = Registry.from_key(RegistrationKey(name=name, namespace=NAMESPACE))
        assert built.size.size == 1
