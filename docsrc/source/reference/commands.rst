.. _commands:

Commands
*********************************************

Cinnamon provides four commands that check, resolve, and run a project without Python code.

.. container:: figure

    .. image:: /_static/figures/commands-light.svg
        :class: only-light
        :alt: A project goes through cmn-check, then cmn-build, and then either cmn-run or cmn-generate.

    .. image:: /_static/figures/commands-dark.svg
        :class: only-dark
        :alt: A project goes through cmn-check, then cmn-build, and then either cmn-run or cmn-generate.

Run ``cmn-check`` first. It reports whether a project resolves, and it imports a component
only to confirm an error found in its source.

=============================================
Installation
=============================================

``cmn-check`` and ``cmn-build`` need only the base installation. The interactive commands
``cmn-run`` and ``cmn-generate`` need the ``cli`` extra:

.. code-block:: bash

    pip install "cinnamon-core[cli]"

The quotes are required in ``zsh`` and ``fish``, which treat brackets as patterns.

=============================================
Common arguments
=============================================

All four commands accept the same two optional arguments:

``-dir`` / ``--directory``
    Path to the main project directory containing the ``configurations`` folder.
    Defaults to the current working directory if not provided.

``-ext`` / ``--external-path``
    Path to a JSON file listing external project directories to include during
    registration. The file must contain a JSON array of path strings:

    .. code-block:: json

        [
            "/path/to/external/project_a",
            "/path/to/external/project_b"
        ]

    The file is validated before anything is loaded: it must hold a list, every
    entry must be a non-empty string, and the error names the file and the
    offending entry. Whether each path exists is checked on its own, when the
    directories are resolved.

    See :doc:`dependencies <../concepts/dependencies>` for details on external directories.

=============================================
cmn-check
=============================================

``cmn-check`` reports the errors of a project without running it. It exits with a nonzero
status when it finds one, so it can serve as a commit hook or a step of continuous
integration.

.. code-block:: bash

    cmn-check -dir .
    cmn-check -dir . --strict     # similar tags fail too
    cmn-check -dir . --deep       # also import components to check signatures

Its report has the following parts.

**Unresolved keys.** Every dependency that is not registered is reported at once, with the
registrations that reference it and the most similar registered keys:

.. code-block:: text

    [error] unresolved-key
      No configuration is registered under name=loader--tags=['imbd']--namespace=nlp.
      referenced by:
        - name=pipeline--namespace=nlp
      did you mean:
        - name=loader--tags=['imdb']--namespace=nlp
            (tag 'imbd' -> 'imdb')

``Registry.build`` instead stops at the first unresolved key. ``cmn-check`` also warns about
tags that differ only slightly, such as ``tf-idf`` and ``tfidf``. With ``--strict``, this
warning is an error.

**Rejected keys.** A registered key that resolution rejects, because of a constraint, a
condition, or a component that cannot be built from it, is an error, and is reported with
its reason. Combinations of variants that are rejected are only counted, since excluding
them is what constraints and conditions are for:

.. code-block:: text

    === Rejected Keys ===
    [error] name=loader--tags=['imdb']--namespace=nlp
      Configuration 'LoaderConfig' defines fields ['bach_size'] that component
      'nlp.components.Loader' does not accept in __init__. Did you mean 'batch_size'
      instead of 'bach_size'?

    2 derived combination(s) rejected.

**Indexed variants.** A variant of a list or a dictionary is tagged by position, as in
``losses=variant-1``. ``cmn-check`` prints the value behind each of these tags, once per
configuration:

.. code-block:: text

    === Indexed Variants ===

      model (ns=nlp)
          losses=variant-1   = [ce, sparsity]
          losses=variant-2   = []
          metrics=variant-1  = {acc: acc, f1: f1}

**Bindings.** Component paths are checked from source, without importing the components.
``--deep`` imports each component and compares its constructor with the configuration. It also
reports required parameters that the configuration does not declare.

.. note::
    Without ``--deep``, a missing top-level package is an error. A module that cannot be
    located, or a class name that its module does not define, is a warning, also with
    ``--strict``. Names that a
    module imports count as defined. A module that defines names at run time, for instance
    with ``import *`` or a module-level ``__getattr__``, is not checked, and neither is a
    module without Python source.

=============================================
cmn-build
=============================================

``cmn-build`` resolves a project as ``Registry.build`` does, and writes its valid and invalid
keys to files.

.. code-block:: bash

    cmn-build

    # with explicit directory
    cmn-build --directory path/to/project

    # with external directories
    cmn-build --directory path/to/project --external-path path/to/externals.json

After a successful run, ``cmn-build`` writes two JSON files inside a ``registrations/``
folder in your project directory:

- ``valid_keys.json`` holds every valid key.
- ``invalid_keys.json`` holds every invalid key, with the reason of its rejection.

Each entry is an object that :meth:`~cinnamon.registry.RegistrationKey.from_dict` reads:

.. code-block:: json

    [
      {
        "name": "model",
        "namespace": "nlp",
        "tags": ["learning_rate=0.01"]
      }
    ]

Entries in ``invalid_keys.json`` have an additional ``reason`` field. When a key is invalid
because of a dependency, the reason names that dependency and includes its own reason. Both
lists are also logged at ``INFO`` level.

:doc:`../concepts/resolution` lists the cases in which a key is invalid.


=============================================
cmn-run
=============================================

``cmn-run`` resolves a project, prompts for the keys to run, and runs them one after another.

.. code-block:: bash

    cmn-run

    # with explicit directory
    cmn-run --directory path/to/project

.. note::
    ``cmn-run`` offers only the keys registered with a ``run_method``.

---------------------------------------------
Registering a runnable component
---------------------------------------------

The ``run_method`` option of a registration names the method to call, which must take no
arguments:

.. code-block:: python

    from cinnamon import Configuration, Param, register_class

    @register_class(
        name='trainer',
        namespace='my_project',
        component='my_project.components.Trainer',
        run_method='train',
    )
    class TrainerConfig(Configuration):
        epochs: int = Param(10, ge=1)

---------------------------------------------
Interactive selection
---------------------------------------------

Four prompts select the keys to run:

1. **Namespace.** Select a namespace. If only one exists, it is selected automatically.
2. **Name.** Select a name, or *Cancel* to restart.
3. **Tags.** Add tags to narrow the selection. Choose *Proceed* to accept it, *Go back* to remove the last tag, or *Cancel*
   to restart. Before any tag is picked, *No user tags (variant tags ignored)*
   keeps the keys registered without tags, together with their variants.
4. **Final selection.** Select at least one of the matching keys.

For each selected key, ``cmn-run`` logs the values of its configuration, constructs its
component, and calls its run method.


=============================================
cmn-generate
=============================================

``cmn-generate`` offers the same selection as ``cmn-run``, and writes a Python script that runs
the selected keys. The script resolves the project again, and raises an error if one of its keys
can no longer be run.

.. code-block:: bash

    cmn-generate --filename my_experiment

    # with explicit directories
    cmn-generate \
        --directory path/to/project \
        --run-directory path/to/output \
        --filename my_experiment

``cmn-generate`` accepts two additional arguments:

``-run-dir`` / ``--run-directory``
    Directory where the generated script is written.
    Defaults to the current working directory.

``-name`` / ``--filename`` *(required)*
    Name of the generated Python file (without the ``.py`` extension).

``cmn-generate`` asks before overwriting an existing file.

.. note::
    The generated script needs only the base installation, without the ``cli`` extra.
