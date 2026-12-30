.. _dependencies:

Dependencies
*********************************************

A configuration uses another one through a parameter that holds its registration key. This
parameter declares a **dependency**:

.. literalinclude:: ../../../examples/study/configurations/tasks.py
   :language: python
   :start-at: @register_class

The task depends on a data loader and on a model. It neither copies their parameters nor
imports their configurations. Dependencies can be registered in any order, and a cycle of
dependencies raises ``NotADAGException``.

A dependency names a registered key. It cannot name a single derived key, such as the model
with a dropout rate of 0.3. :ref:`Selecting one variant of a dependency <select_variant>`
describes two alternatives.

=============================================
Variants follow dependencies
=============================================

A parameter that holds one key inherits the variants of its dependency. The study therefore
has one task per model, although it declares no variants:

.. code-block:: text

    name=task--namespace=study
    name=task--tags=['model.dropout=0.3']--namespace=study

The tags of the model are prefixed with the name of the parameter that holds it. Deeper
dependencies extend the prefix, as in ``task.model.dropout=0.3``.

---------------------------------------------
Alternative dependencies
---------------------------------------------

A parameter can also list alternative keys as variants:

.. code-block:: python

    from cinnamon import Configuration, Namespace, Param, RegistrationKey

    NAMESPACE = Namespace('study')
    CSV = NAMESPACE.key('loader', 'csv')
    JSON = NAMESPACE.key('loader', 'json')

    class TaskConfig(Configuration):
        loader: RegistrationKey = Param(CSV, variants=[JSON])

.. warning::
    Alternative keys must have distinct tags. Only tags are inherited, so two alternatives
    that differ in name alone would derive the same key. This raises
    ``VariantKeyCollisionException``.

=============================================
Lists and dictionaries of keys
=============================================

A parameter can hold a list of keys, or a dictionary from strings to keys. Each member is a
dependency:

.. code-block:: python

    from cinnamon import Configuration, Namespace, Param, RegistrationKey

    NAMESPACE = Namespace('study')
    CROSS_ENTROPY = NAMESPACE.key('cross_entropy')
    SPARSITY = NAMESPACE.key('sparsity')
    ACCURACY = NAMESPACE.key('accuracy')

    class ObjectiveConfig(Configuration):
        losses: list[RegistrationKey] = Param(
            [CROSS_ENTROPY],
            variants=[[CROSS_ENTROPY, SPARSITY]],
        )
        metrics: dict[str, RegistrationKey] = Param({'accuracy': ACCURACY})

A list or a dictionary varies as a whole, and each variant replaces the entire value. The
variants of the members are not inherited, since three losses with three variants each would
otherwise yield 64 combinations from one parameter.

A variant of a list or a dictionary is tagged by its position, as in ``losses=variant-1``.
``cmn-check`` prints the value behind each of these tags.

Lists and dictionaries cannot be nested, and a nested container raises ``TypeError``.

=============================================
External projects
=============================================

A key can belong to another project, and it is written in the same way. The only other
requirement is to pass the directory of the external project:

.. code-block:: python

    from pathlib import Path
    from cinnamon import Registry

    valid, invalid = Registry.build(
        directory=Path('study'),
        external_directories=[Path('showcase')],
    )

``Registry.build`` executes the registrations of the study. It executes those of an external
project only when a dependency names one of its keys. A key in a namespace that no given
project declares raises ``NamespaceNotFoundException``.

Each namespace belongs to a single project. Two projects that declare the same namespace
raise ``DuplicateNamespaceException``.

---------------------------------------------
Changing an external configuration
---------------------------------------------

A project changes the parameters of an external configuration by subclassing it, and
registers the subclass under a key of its own:

.. code-block:: python

    from cinnamon import Param, register_class
    from showcase.configurations.pipeline import ModelConfig

    @register_class(name='model', namespace='study', component='showcase.components.Model')
    class StudyModelConfig(ModelConfig):
        dropout: float = Param(0.3)

The subclass keeps the ranges, the descriptions, and the conditions of ``ModelConfig``. Python
must be able to import the external project, for instance because it is installed.

.. _select_variant:

---------------------------------------------
Selecting one variant of a dependency
---------------------------------------------

A study may need only one variant of an external model. The first way is the subclass above,
which sets the value as default. The second way is a condition of the task:

.. code-block:: python

    from cinnamon import condition

    class SelectiveTaskConfig(TaskConfig):
        @condition
        def high_dropout(self) -> bool:
            return self.model.dropout == 0.3

This condition also rejects the task with the default model, which ``cmn-check`` reports as
an error. Prefer the subclass when the project is checked automatically.

---------------------------------------------
Modules of external projects
---------------------------------------------

Python keeps one module per name. Two projects that both contain a top-level module named
``components`` cannot both construct their components in one process. Constructing the second
one raises ``ComponentModuleConflictException``. A module inside a package with a unique
name, such as ``showcase.components``, avoids this conflict.

Inside an external project that is a Python package, import other configuration scripts with
a relative or a fully qualified name, such as ``from .pipeline import MODEL``. A top-level name
such as ``configurations.pipeline`` refers to the main project.
