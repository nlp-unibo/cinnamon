# Contributing to cinnamon

## Design principle

Cinnamon separates components, which implement behavior, from configurations,
which declare the parameters of components. A configuration holds parameters and
`RegistrationKey` references, and never a live model, connection, or other
object. A change that weakens this separation needs a strong reason.

## Setting up

```bash
git clone git@github.com:nlp-unibo/cinnamon.git
cd cinnamon
python -m venv .venv && source .venv/bin/activate
pip install -e ".[cli,dev]"
```

Optional extras: `examples` (pandas, scikit-learn) to run `examples/`.

## Running the checks

One command, the same checks CI runs:

```bash
nox
```

| Command | What it does |
|---|---|
| `nox` | lint + full test suite on the current interpreter |
| `nox -s lint` | `ruff check`, `ruff format --check`, `mypy` |
| `nox -s tests` | full suite behind the 100% coverage gate |
| `nox -s core` | the suite with the CLI extra *not* installed |
| `nox -s tests -p 3.10` | one specific interpreter |

Plain `pytest` is enough while editing. CI runs the suite on Python 3.10 to 3.14, which
does not need to be reproduced locally.

## The flow

1. **Branch off `main`.** One logical change per branch.
   `feat/…`, `fix/…`, `perf/…`, `docs/…`, `chore/…`.
2. **Work, with tests.** See the invariants below.
3. **`nox`** until green.
4. **Open a pull request.** CI runs the full matrix; the `All checks passed`
   job is the one that gates the merge.
5. **Merge with a fast-forward** (rebase if `main` has moved). History stays
   linear.
6. **Delete the branch.**

Do not push directly to `main`, except in an emergency.

## Invariants CI enforces

**100% statement and branch coverage.** A line that no test executes needs a
`# pragma: no cover` comment with a reason.

**`ruff` and `mypy` clean**, with the formatter applied. Markdown is excluded
from the formatter.

**Python 3.10 to 3.14.** CI runs the suite on every version.

## Writing tests

- **Assert an outcome.** A test that calls a function and checks nothing raises
  the coverage and verifies nothing.
- **Make fakes follow the real protocol**, including the values they return.
- **Add a regression test with every bug fix**, and check that it fails without
  the fix.
- **Run the commands on a real project.** The test suite does not replace running
  `cmn-check` against one.
- **Keep the downstream example passing.** `examples/downstream` contains a
  library and a study that subclasses its configurations, and
  `tests/test_downstream.py` builds both repeatedly in one process. When a
  downstream project reveals a failure, add the case there.

## Commit messages

Write a subject line that says what changed, and a body that says why. State the
previous behavior, its cost, and the alternatives that were rejected.

## Documentation

Public API changes belong in `docsrc/`. `nox -s docs` builds them into
`docsrc/build/html` with warnings treated as errors, and the `docs.yml` workflow
publishes that build to GitHub Pages. Document every option, field type, and exception
that users see in the same pull request.
