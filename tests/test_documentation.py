"""
The documentation has to describe the library that exists.

It drifted badly once: an entire page documented a ``Component`` base class that
had been deleted, told readers to inherit from it, and described
``Registry.instantiate_component`` and ``Component.instantiate`` -- neither of
which existed. Following that page produced code that could not run.

Sphinx does not catch any of this. It renders prose faithfully whether or not
the API is real, and an ``automodule`` for a deleted module is a warning that
scrolls past. These tests check the two things that actually rot: the names the
documentation uses, and whether its code is even syntactically Python.
"""

import ast
import html
import importlib
import inspect
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from cinnamon.registry import Registry

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docsrc" / "source"
TUTORIAL = ROOT / "examples" / "tutorial"
README = ROOT / "README.md"

#: Classes whose attributes the documentation refers to by name.
DOCUMENTED_CLASSES = {
    "Registry": "cinnamon.registry",
    "RegistrationKey": "cinnamon.registry",
    "Configuration": "cinnamon.configuration",
}

CODE_BLOCK = re.compile(
    r"\.\. code-block:: python\n\n((?:(?:[ \t]+[^\n]*)?\n)+)", re.MULTILINE
)
API_REFERENCE = re.compile(
    r"\b(" + "|".join(DOCUMENTED_CLASSES) + r")\.([a-z_][a-z0-9_]*)\b"
)
CINNAMON_IMPORT = re.compile(r"^\s*from (cinnamon[.\w]*) import ([^\n]+)", re.MULTILINE)

RST_FILES = sorted(DOCS.rglob("*.rst"))


def test_documentation_sources_are_present():
    assert RST_FILES, f"no .rst files under {DOCS}"


@pytest.mark.parametrize("path", RST_FILES, ids=lambda p: p.name)
def test_documented_api_names_exist(path):
    """Every ``Registry.foo`` the docs mention is a real attribute.

    This is the check that would have caught ``Registry.instantiate_component``
    and ``Component.instantiate``.
    """
    missing = []
    for owner, attribute in API_REFERENCE.findall(path.read_text()):
        cls = getattr(importlib.import_module(DOCUMENTED_CLASSES[owner]), owner)
        if not _has_member(cls, attribute):
            missing.append(f"{owner}.{attribute}")

    assert not missing, (
        f"{path.name} documents names that do not exist: {sorted(set(missing))}"
    )


@pytest.mark.parametrize("path", RST_FILES, ids=lambda p: p.name)
def test_documented_imports_resolve(path):
    """``from cinnamon.x import Y`` in the docs must actually import.

    This is the check that would have caught ``from cinnamon.component import
    Component`` surviving the removal of that module.
    """
    problems = []
    for module_name, imported in CINNAMON_IMPORT.findall(path.read_text()):
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            problems.append(f"no module {module_name}")
            continue
        for name in (part.strip() for part in imported.split(",")):
            if name and not hasattr(module, name):
                problems.append(f"{module_name} has no {name}")

    assert not problems, f"{path.name}: {problems}"


@pytest.mark.parametrize("path", RST_FILES, ids=lambda p: p.name)
def test_python_code_blocks_parse(path):
    """Every python code block is syntactically valid.

    Fragments are expected -- a block may reference names defined elsewhere on
    the page -- so this parses rather than executes. It still catches the
    mangled indentation and truncated snippets that editing prose tends to
    produce.
    """
    failures = []
    for index, block in enumerate(CODE_BLOCK.findall(path.read_text()), start=1):
        source = _dedent(block)
        if not source.strip():
            continue
        try:
            ast.parse(source)
        except SyntaxError as error:
            failures.append(f"block {index}: {error.msg} (line {error.lineno})")

    assert not failures, f"{path.name}: {failures}"


def _has_member(cls: type, attribute: str) -> bool:
    """True for methods, class attributes, annotated instance attributes and fields.

    A bare annotation -- ``metadata: str | None`` in a class body -- declares a
    real instance attribute without creating a class one, so ``hasattr`` alone
    would call it undocumented.
    """
    if hasattr(cls, attribute):
        return True
    if attribute in getattr(cls, "model_fields", {}):
        return True
    return any(
        attribute in getattr(base, "__annotations__", {}) for base in cls.__mro__
    )


def _dedent(block: str) -> str:
    lines = [line for line in block.splitlines() if line.strip()]
    if not lines:
        return ""
    indent = min(len(line) - len(line.lstrip()) for line in lines)
    return "\n".join(line[indent:] for line in block.splitlines())


#: Registry APIs the documentation calls with keyword arguments. A keyword is the
#: half of an API the name checks above cannot see: ``Registry.register_configuration``
#: exists whatever you pass it, so an argument that has been removed reads as
#: perfectly good prose.
KEYWORD_CHECKED = [
    "register_class",
    "register_method",
    "setup",
    "Registry.register_configuration",
    "Registry.register_configuration_from_key",
    "Registry.build",
    "Registry.instantiate",
    "Registry.from_key",
    "Registry.retrieve_keys",
    "Registry.retrieve_configuration",
    "Registry.retrieve_configuration_info",
    "Registry.dag_resolution",
]


def _signatures() -> dict:
    import cinnamon.registry as registry_module

    signatures = {}
    for name in KEYWORD_CHECKED:
        owner = registry_module
        attribute = name
        if "." in name:
            owner_name, attribute = name.split(".", 1)
            owner = getattr(registry_module, owner_name)
        signatures[name] = inspect.signature(getattr(owner, attribute))
    return signatures


def _called_name(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return f"{func.value.id}.{func.attr}"
    return None


@pytest.mark.parametrize("path", RST_FILES, ids=lambda p: p.name)
def test_documented_keyword_arguments_exist(path):
    """Every keyword the docs pass to a registry API is in its signature.

    This is the check that would have caught ``resolve_automatically=False``,
    which three pages documented for months after the parameter was removed --
    one of them as the explanation of how the shipped example works. Nothing saw
    it: the function is real, the attribute names are real, the block parses, and
    the prose around it is fluent.
    """
    signatures = _signatures()

    unknown = []
    for block in CODE_BLOCK.findall(path.read_text()):
        source = _dedent(block)
        try:
            tree = ast.parse(source)
        except SyntaxError:  # reported by test_python_code_blocks_parse
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            signature = signatures.get(_called_name(node) or "")
            if signature is None:
                continue
            if any(
                parameter.kind is parameter.VAR_KEYWORD
                for parameter in signature.parameters.values()
            ):
                continue
            for keyword in node.keywords:
                if keyword.arg and keyword.arg not in signature.parameters:
                    unknown.append(f"{_called_name(node)}({keyword.arg}=...)")

    assert not unknown, (
        f"{path.name} passes keyword arguments that do not exist: "
        f"{sorted(set(unknown))}"
    )


def test_no_page_documents_the_removed_component_base_class():
    """A targeted guard for the specific drift that happened.

    ``Component`` was a base class users had to inherit from. It was removed;
    components are plain classes. Prose saying otherwise is wrong in a way the
    name checks above cannot see, because it never names an attribute.
    """
    offenders = [
        path.name
        for path in RST_FILES
        if re.search(
            r"\(Component\)|cinnamon\.component|inherit from ``Component``",
            path.read_text(),
        )
    ]

    assert not offenders, (
        f"pages still describe the removed Component base class: {offenders}"
    )


def test_no_page_documents_removed_commands():
    offenders = [path.name for path in RST_FILES if "cmn-ui" in path.read_text()]

    assert not offenders, f"pages still describe removed commands: {offenders}"


def test_every_tutorial_step_has_a_documentation_page():
    """The tutorial section covers every step that exists in the repository.

    The pages pull their code in with ``literalinclude``, so a *renamed* file
    breaks the docs build and is caught. An *added* one is the silent case: the
    new step ships, no page mentions it, and the section quietly stops being the
    tutorial. Sphinx cannot see that, because nothing is broken -- there is just
    less than there should be.
    """
    steps = sorted(path.name for path in TUTORIAL.glob("[0-9][0-9]_*"))
    assert steps, f"no tutorial steps found under {TUTORIAL}"

    included = "\n".join(
        path.read_text() for path in (DOCS / "tutorial").rglob("*.rst")
    )

    undocumented = [step for step in steps if step not in included]

    assert not undocumented, (
        f"tutorial steps with no documentation page: {undocumented}. "
        f"Add a page under docsrc/source/tutorial/ that literalincludes each one."
    )


def test_tutorial_pages_point_at_files_that_exist():
    """Every ``literalinclude`` path in the docs resolves.

    Sphinx already fails the build on a missing include, but only when the docs
    are built. This says the same thing in the test suite, where it is cheap and
    fails with the offending path rather than a build log.
    """
    missing = []
    for page in DOCS.rglob("*.rst"):
        for target in re.findall(r"\.\. literalinclude:: (\S+)", page.read_text()):
            if not (page.parent / target).resolve().exists():
                missing.append(f"{page.relative_to(DOCS)} -> {target}")

    assert not missing, f"literalinclude targets that do not exist: {missing}"


#: Any way of spelling "this documentation site". Both host names serve it --
#: the github.io address 301s to the unibo one.
SELF_LINK = re.compile(
    r"https?://[^\s`<>]*(?:nlp-unibo\.github\.io|nlp\.unibo\.it)/cinnamon/[^\s`<>]+"
)


def test_the_docs_do_not_link_to_themselves_by_absolute_url():
    """Internal references must be ``:doc:`` so Sphinx can check them.

    An absolute link to our own site looks identical in the rendered page and is
    invisible to ``-W``: Sphinx never resolves it, so renaming or removing the
    target produces a 404 that no build, test or review will catch. That is not
    hypothetical -- the README pointed at ``overview.html`` for as long as it
    took someone to click it after the page was folded into the landing page,
    and four concept pages linked to each other the same way.

    ``:doc:`` gets validated at build time and rewritten to the right relative
    path on every page, so this is strictly better as well as safer.
    """
    offenders = []
    for path in RST_FILES:
        for match in SELF_LINK.findall(path.read_text()):
            offenders.append(f"{path.relative_to(DOCS)}: {match}")

    assert not offenders, (
        "documentation links to itself by absolute URL; use :doc:`page` instead "
        f"so Sphinx validates it: {offenders}"
    )


#: Stubs that keep a retired URL working. GitHub Pages serves static files and
#: cannot issue a 301, so each is a zero-delay meta refresh.
REDIRECTS = DOCS / "_redirects"

REFRESH = re.compile(r'http-equiv="refresh"\s+content="0;\s*url=([^"]+)"')


def test_redirect_stubs_are_copied_into_the_build():
    """``html_extra_path`` is what puts the stubs in the output.

    Without it they are inert files in the source tree that no build ever looks
    at -- and the failure is silent, because a redirect nobody exercises looks
    exactly like a redirect that works.
    """
    conf = (DOCS / "conf.py").read_text()

    assert 'html_extra_path = ["_redirects", "_extra"]' in conf, (
        "conf.py no longer copies _redirects/ and _extra/ into the build; every "
        "retired URL and the blog page are now a 404"
    )


@pytest.mark.parametrize("stub", sorted(REDIRECTS.glob("*.html")), ids=lambda p: p.name)
def test_redirect_stub_points_at_a_page_that_exists(stub):
    """A redirect to a page that is also gone is worse than a 404.

    The target is checked against the *sources*, so this fails at test time
    rather than after a deploy.
    """
    match = REFRESH.search(stub.read_text())
    assert match, f"{stub.name} has no zero-delay meta refresh"

    target = match.group(1)
    assert not target.startswith(("http://", "https://")), (
        f"{stub.name} redirects to an absolute URL; use a relative one so the "
        f"stub works on either host name"
    )

    # "./" is the landing page; "foo.html" is the page built from "foo.rst".
    page = "index.rst" if target in ("./", ".", "") else target.replace(".html", ".rst")
    assert (DOCS / page).exists(), (
        f"{stub.name} redirects to {target}, which is built from {page} -- and "
        f"that source does not exist"
    )


def test_the_retired_overview_url_still_resolves():
    """The specific URL that moved, named so the reason is not lost.

    ``overview.rst`` became the landing page. The README, and anything else
    already pointing at ``/cinnamon/overview.html``, would otherwise 404.
    """
    assert (REDIRECTS / "overview.html").exists(), (
        "the overview redirect is gone; /cinnamon/overview.html now 404s"
    )


MD_BLOCK = re.compile(r"```(python|text)\n(.*?)```", re.DOTALL)


def test_the_readme_quickstart_runs(tmp_path):
    """The README's quickstart, executed rather than read.

    Each python block starts with a comment naming its file. The blocks are written
    to those files, the last one is run in a subprocess, and its output must match
    the text block that the README shows. A subprocess is needed because ``Registry``
    is class-level state.
    """
    readme = README.read_text()
    start = readme.index("## Quickstart")
    quickstart = readme[start : readme.index("## Key concepts", start)]

    blocks = MD_BLOCK.findall(quickstart)
    sources = [body for language, body in blocks if language == "python"]
    (expected,) = [body for language, body in blocks if language == "text"]
    assert len(sources) == 4

    for source in sources:
        path = tmp_path / source.splitlines()[0].removeprefix("# ")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)

    result = subprocess.run(
        [sys.executable, "run_cats.py"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert result.returncode == 0, (
        f"the README quickstart does not run:\n{result.stderr}"
    )
    assert result.stdout == expected


def test_the_readme_quickstart_matches_the_shipped_example():
    """The README copies the files of the example that the blog page shows."""
    readme = README.read_text()

    for name in (
        "vision/components.py",
        "vision/configurations/model.py",
        "cats/configurations/training.py",
        "run_cats.py",
    ):
        source = (ROOT / "examples" / name).read_text()
        assert f"```python\n# {name}\n{source}```" in readme, name


def test_the_quickstart_page_shows_the_output_of_the_example():
    result = subprocess.run(
        [sys.executable, str(ROOT / "examples" / "run_study.py")],
        capture_output=True,
        text=True,
        timeout=120,
    )

    assert result.returncode == 0, result.stderr
    page = _dedent((DOCS / "quickstart.rst").read_text().replace("\n    ", "\n"))
    assert result.stdout in page


def test_the_readme_images_exist():
    """The README is also shown on PyPI, so it links its images by absolute URL."""
    images = re.findall(
        r"raw\.githubusercontent\.com/nlp-unibo/cinnamon/main/([^\"\s)]+)",
        README.read_text(),
    )
    assert images
    assert [image for image in images if not (ROOT / image).is_file()] == []


BLOG = DOCS / "_extra" / "blog" / "index.html"


def test_the_blog_page_shows_the_shipped_example_and_its_output():
    """The page is plain HTML, so it copies the files instead of including them."""
    blocks = re.findall(
        r'<pre tabindex="0" data-(file|output)="([^"]+)"><code>(.*?)</code>',
        BLOG.read_text(),
        flags=re.DOTALL,
    )
    assert len(blocks) == 7

    for kind, name, block in blocks:
        path = ROOT / "examples" / name
        if kind == "file":
            expected = path.read_text()
        else:
            expected = subprocess.run(
                [sys.executable, str(path)],
                capture_output=True,
                text=True,
                timeout=120,
                check=True,
            ).stdout
        assert html.unescape(block) == expected, name


def test_the_blog_page_rejects_what_cinnamon_rejects(tmp_path, reset_registry):
    """Readers can switch on more values than the example declares.

    The page looks up each combination in a table instead of checking it. Here the
    example is built with every value of the table as a variant, and must reject the
    same combinations, for the reason that the page shows.
    """
    page = BLOG.read_text()
    table = re.search(r'id="checked">(.*?)</script>', page, re.DOTALL)
    assert table
    checked = json.loads(table.group(1))
    rejected = {tuple(pair) for pair in checked.pop("rejected")}

    source = (ROOT / "examples/vision/configurations/model.py").read_text()
    for name, (default, *variants) in checked.items():
        source, count = re.subn(
            rf"{name}: int = Param\({default}, variants=\[[^]]*\]\)",
            f"{name}: int = Param({default}, variants={variants})",
            source,
        )
        assert count == 1, name
    source = re.sub(r"    component=.*\n", "", source)
    script = tmp_path / "vision" / "configurations" / "model.py"
    script.parent.mkdir(parents=True)
    script.write_text(source)

    _, invalid = Registry.build(directory=tmp_path / "vision")

    defaults = {name: values[0] for name, values in checked.items()}
    found = set()
    for key in invalid:
        values = defaults | {
            name: int(value) for name, value in (tag.split("=") for tag in key.tags)
        }
        found.add(tuple(values.values()))
        assert "Condition patches_cover_image failed!" in str(key.metadata)
    assert found == {
        (*pair, channels) for pair in rejected for channels in checked["channels"]
    }
    assert "Condition patches_cover_image failed!" in page


def test_the_nested_example_rejects_and_builds_every_level(reset_registry):
    """The page draws the runs of three nested configurations.

    Each level multiplies the runs of the level inside it, and a run is rejected at
    every level exactly when its model is.
    """
    valid, invalid = Registry.build(
        directory=ROOT / "examples" / "nested",
        external_directories=[ROOT / "examples" / "vision"],
    )

    def count(keys):
        return [
            sum(key.name == name for key in keys)
            for name in ("model", "trainer", "experiment")
        ]

    assert count(valid) == [10, 20, 40]
    assert count(invalid) == [2, 4, 8]
    for key in valid | invalid:
        tags = " ".join(key.tags)
        impossible = "image_size=64" in tags and "patch_size=24" in tags
        assert (key in invalid) == impossible, key

    (key,) = Registry.retrieve_keys(
        names="experiment",
        variants={
            "seed": 2,
            "trainer.learning_rate": 0.01,
            "trainer.model.image_size": 96,
            "trainer.model.patch_size": 32,
            "trainer.model.channels": 3,
        },
    )
    experiment = Registry.from_key(key)
    assert (experiment.seed, experiment.trainer.model.patch_size) == (2, 32)


def test_the_blog_page_describes_the_crash_of_a_plain_loop(monkeypatch):
    """The first night of the page: the ninth of twelve runs crashes."""
    monkeypatch.syspath_prepend(str(ROOT / "examples"))
    classifier = importlib.import_module("vision.components").Classifier
    runs = list(itertools.product([96, 64], [16, 24, 32], [3, 1]))
    assert len(runs) == 12

    for run in runs[:8]:
        classifier(*run)
    with pytest.raises(ValueError, match="24 does not divide 64"):
        classifier(*runs[8])


def test_the_blog_page_links_to_files_that_exist():
    """Sphinx copies the page verbatim, so it does not check these links."""
    links = re.findall(r'(?:href|src|srcset)="([^"#:]+)"', BLOG.read_text())
    assert links

    missing = []
    for link in links:
        built = (Path("blog") / link).as_posix().replace("blog/../", "")
        source = DOCS / (built.removesuffix(".html") + ".rst")
        extra = DOCS / "_extra" / built
        if not any(path.is_file() for path in (source, extra, DOCS / built)):
            missing.append(link)
    assert missing == []

    assert (BLOG.parent / "preview.png").is_file()


#: Links from the README into the documentation site. The README is rendered by
#: GitHub, outside the site, so these have to be absolute -- the ``:doc:`` rule
#: that applies inside ``docsrc`` cannot help here.
README_DOC_LINK = re.compile(
    r"https://nlp-unibo\.github\.io/cinnamon/([A-Za-z0-9_/]*\.html)?"
)


def test_readme_links_into_the_docs_point_at_pages_that_exist():
    """Every documentation link in the README resolves to a real page.

    Nothing checked these, and one of them rotted exactly as you would expect:
    the "Documentation" link pointed at ``overview.html`` for as long as it took
    someone to click it after that page became the landing page. Inside
    ``docsrc`` the fix is ``:doc:``, which Sphinx validates. The README is
    rendered by GitHub and cannot use it, so the check lives here instead.
    """
    missing = []
    for target in README_DOC_LINK.findall(README.read_text()):
        if not target:  # the site root, which is index.rst
            continue
        source = DOCS / target.replace(".html", ".rst")
        copied = (REDIRECTS / target, DOCS / "_extra" / target)
        if not source.exists() and not any(path.exists() for path in copied):
            missing.append(target)

    assert not missing, (
        f"README links to documentation pages that do not exist: {sorted(set(missing))}"
    )


#: An install instruction naming a distribution, in markdown or rst.
INSTALL_COMMAND = re.compile(r"pip install \"?([A-Za-z0-9_./\[\],-]+)\"?")

#: Everything that is not a distribution name: the editable and local-path forms
#: used when working on cinnamon itself, and the tooling the docs tell you to
#: install alongside it.
NOT_A_DISTRIBUTION = {"-e", ".", "./cinnamon", "nox", "--upgrade"}


def test_documented_installs_name_the_right_distribution():
    """``pip install cinnamon`` fetches somebody else's project.

    The distribution is ``cinnamon-core``. ``cinnamon`` on PyPI is an unrelated
    data-drift monitoring tool, so every ``pip install cinnamon`` in the README,
    the landing page, the tutorial and the command reference sent readers to the
    wrong library -- and then to an ``ImportError``, since that project has no
    ``cinnamon.registry``.

    Nothing could have caught this from inside the repository: the name was
    consistent everywhere, self-consistent, and wrong. It took looking at PyPI.
    The check exists so the answer stays looked-up rather than re-derived.
    """
    wrong = []
    for path in [README, *RST_FILES, ROOT / "CONTRIBUTING.md"]:
        for match in INSTALL_COMMAND.findall(path.read_text()):
            name = match.split("[")[0]
            if name in NOT_A_DISTRIBUTION or not name:
                continue
            if name != "cinnamon-core":
                wrong.append(f"{path.name}: pip install {match}")

    assert not wrong, (
        "the distribution is cinnamon-core; 'cinnamon' on PyPI is an unrelated "
        f"project: {sorted(set(wrong))}"
    )


def test_the_typed_marker_is_shipped():
    """``Typing :: Typed`` is a claim; ``py.typed`` is what backs it.

    Without the marker file a type checker ignores the annotations in an
    installed package, so the classifier would promise something the wheel does
    not deliver.
    """
    pyproject = (ROOT / "pyproject.toml").read_text()

    if "Typing :: Typed" in pyproject:
        assert (ROOT / "cinnamon" / "py.typed").exists(), (
            "pyproject claims Typing :: Typed but cinnamon/py.typed is missing"
        )
        assert 'cinnamon = ["py.typed"]' in pyproject, (
            "cinnamon/py.typed exists but is not declared as package-data, so it "
            "is not in the wheel"
        )


def test_the_docs_do_not_restate_the_version():
    """``conf.py`` reads the version rather than repeating it.

    It said ``release = "0.1"`` while the package said 1.1.0, so every built page
    carried a version number that had been wrong for four releases. Nothing
    noticed, because a wrong-but-syntactically-fine string breaks no build.

    ``pyproject.toml`` already reads ``cinnamon.__version__``. This makes the
    docs read it too, so there is one place to change at release time instead of
    three that must be remembered together.
    """
    conf = (DOCS / "conf.py").read_text()

    assert "release = cinnamon.__version__" in conf, (
        "conf.py should read the version from the package, not restate it"
    )
    assert not re.search(r'release\s*=\s*["\']', conf), (
        "conf.py hardcodes a version string again"
    )


#: Anything naming a distribution on PyPI, or a shields badge reading one.
PYPI_REFERENCE = re.compile(
    r"(?:pypi\.org/project/|img\.shields\.io/pypi/[a-z]+/)([A-Za-z0-9._-]+)"
)


def test_pypi_references_name_the_right_distribution():
    """The badge and the project links point at *our* package.

    The version badge read ``img.shields.io/pypi/v/cinnamon`` and linked to
    ``pypi.org/project/cinnamon`` -- an unrelated project, so the README showed a
    stranger's version number at the top of the page and sent anyone clicking it
    to their project.

    Companion to :func:`test_documented_installs_name_the_right_distribution`,
    which covers the install commands. Same mistake, different syntax, and the
    install check cannot see a URL.
    """
    wrong = [
        f"{path.name}: {name}"
        for path in (README, ROOT / "CONTRIBUTING.md")
        for name in PYPI_REFERENCE.findall(path.read_text())
        if name != "cinnamon-core"
    ]

    assert not wrong, (
        f"these point at a distribution that is not cinnamon-core: {sorted(set(wrong))}"
    )


def test_the_package_reexports_what_the_api_page_says():
    """``from cinnamon import X`` names the same object as the module's ``X``."""
    import cinnamon
    from cinnamon import configuration, registry

    for module in (configuration, registry):
        for name in module.__all__:
            assert getattr(cinnamon, name) is getattr(module, name), name
    assert "cli" not in cinnamon.__all__
