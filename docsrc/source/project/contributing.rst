.. _contributing:

Contributing
*********************************************

This page has the same content as ``CONTRIBUTING.md`` in the repository.

=============================================
Design principle
=============================================

Cinnamon separates components, which implement behavior, from configurations,
which declare the parameters of components. A configuration holds parameters and
``RegistrationKey`` references, and never a live model, connection, or other
object. A change that weakens this separation needs a strong reason.

=============================================
Setting up
=============================================

.. code-block:: bash

    git clone git@github.com:nlp-unibo/cinnamon.git
    cd cinnamon
    python -m venv .venv && source .venv/bin/activate
    pip install -e ".[cli,dev]"

Optional extras: ``examples`` (pandas, scikit-learn) to run ``examples/``, and
``docs`` (Sphinx and the theme) to build this site.

The figures of this site are drawn by ``docsrc/figures/render.py``. To change one, edit the
script, run it, and commit the images that it writes. The interactive introduction is the
plain HTML page ``docsrc/source/_extra/blog/index.html``. Its code comes from ``examples/vision``,
``examples/nested``, ``examples/cats``, ``examples/leaves``, and ``examples/run_cats.py``, and the
tests compare the two.
After a change to the page, build the documentation and run ``docsrc/figures/film.py``. It
records the animation of the README and the image of link previews, which are committed. It
can also record a video, which is not.

=============================================
Running the checks
=============================================

One command, the same checks CI runs:

.. code-block:: bash

    nox

.. list-table::
    :header-rows: 1
    :widths: 35 65

    * - Command
      - What it does
    * - ``nox``
      - lint plus the full test suite on the current interpreter
    * - ``nox -s lint``
      - ``ruff check``, ``ruff format --check``, ``mypy``
    * - ``nox -s tests``
      - the full suite behind the 100% coverage gate
    * - ``nox -s core``
      - the suite with the CLI extra *not* installed
    * - ``nox -s docs``
      - this documentation, warnings treated as errors
    * - ``nox -s tests -p 3.10``
      - one specific interpreter

Plain ``pytest`` is enough while editing. CI runs the suite on Python 3.10 to 3.14, which
does not need to be reproduced locally.

=============================================
The flow
=============================================

1. **Branch off** ``main``. One logical change per branch: ``feat/…``,
   ``fix/…``, ``perf/…``, ``docs/…``, ``chore/…``.
2. **Work, with tests.** See the invariants below.
3. Run ``nox`` until green.
4. **Open a pull request.** CI runs the full matrix, and the ``All checks
   passed`` job is the one that gates the merge.
5. **Merge with a fast-forward**, rebasing if ``main`` has moved. History stays
   linear.
6. **Delete the branch.**

Do not push directly to ``main``, except in an emergency.

=============================================
Invariants CI enforces
=============================================

**100% statement and branch coverage.** A line that no test executes needs a
``# pragma: no cover`` comment with a reason.

**ruff and mypy clean**, with the formatter applied. Markdown is excluded from
the formatter.

**Python 3.10 to 3.14.** CI runs the suite on every version.

=============================================
Writing tests
=============================================

- **Assert an outcome.** A test that calls a function and checks nothing raises
  the coverage and verifies nothing.
- **Make fakes follow the real protocol**, including the values they return.
- **Add a regression test with every bug fix**, and check that it fails without
  the fix.
- **Run the commands on a real project.** The test suite does not replace running
  ``cmn-check`` against one.
- **Keep the downstream example passing.** ``examples/downstream`` contains a
  library and a study that subclasses its configurations, and
  ``tests/test_downstream.py`` builds both repeatedly in one process. When a
  downstream project reveals a failure, add the case there.

=============================================
Commit messages
=============================================

Write a subject line that says what changed, and a body that says why. State the
previous behavior, its cost, and the alternatives that were rejected.

=============================================
Documentation
=============================================

Public API changes belong in ``docsrc/``. Document every option, field
type, and exception that users see in the same pull request.

``nox -s docs`` builds the site into ``docsrc/build/html`` with warnings treated
as errors, and the ``docs.yml`` workflow publishes that build to GitHub Pages. A
page that moves keeps its old URL alive with a stub under
``docsrc/source/_redirects``: GitHub Pages serves static files and cannot issue
a redirect, so a zero-delay meta refresh is the mechanism available.
