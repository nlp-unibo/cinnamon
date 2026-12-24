.. _configuration:

Configuration
*********************************************

A configuration is a Python class that declares the parameters of a component. It extends
the ``BaseModel`` class of `Pydantic <https://docs.pydantic.dev/latest/>`_, which validates
the values:

.. code-block:: python

    from cinnamon import Configuration, Param, condition

    class ModelConfig(Configuration):
        hidden_size: int = Param(64, ge=1, description='Hidden layer width')
        num_heads: int = Param(8, ge=1, variants=[6], description='Attention heads')
        dropout: float = Param(0.1, ge=0, lt=1, variants=[0.3], description='Dropout')

        @condition
        def heads_divide_hidden(self) -> bool:
            return self.hidden_size % self.num_heads == 0

A configuration holds parameters and :doc:`registration keys <registration>`. It never holds
a model, a connection, or another live object. Cinnamon rejects a parameter whose type
Pydantic cannot validate with ``UnsupportedFieldTypeException``.

=============================================
Parameters
=============================================

``Param`` accepts every argument of the ``Field`` function of Pydantic, and three arguments
that cinnamon uses:

.. list-table::
    :header-rows: 1
    :widths: 25 75

    * - Argument
      - Meaning
    * - ``description``
      - Text that describes the parameter
    * - ``variants``
      - List of alternative values
    * - ``tags``
      - Set of strings that group parameters

The first argument of ``Param`` is the default value. ``Param(...)`` marks a parameter as
required, and a plain default such as ``x: int = 5`` is equivalent to ``Param(5)``.

.. code-block:: python

    class LoaderConfig(Configuration):
        folder: str = Param(...)      # required
        batch_size: int = Param(16)   # defaults to 16
        shuffle: bool = True          # same as Param(True)

---------------------------------------------
Constraints
---------------------------------------------

Numeric ranges use ``ge``, ``gt``, ``le``, and ``lt``, and a set of allowed values uses
``Literal``:

.. code-block:: python

    from typing import Literal

    class TrainerConfig(Configuration):
        epochs: int = Param(2, ge=1, le=100)
        mode: Literal['train', 'eval'] = Param('train')

    TrainerConfig(epochs=0)      # ValidationError: below the range
    TrainerConfig(mode='test')   # ValidationError: not an allowed value
    TrainerConfig(epcohs=5)      # ValidationError: unknown parameter

The same checks apply to default values, to values assigned later, and to values updated
with ``model_copy``:

.. code-block:: python

    config = TrainerConfig()
    config.epochs = 0                          # ValidationError
    config.model_copy(update={'epochs': 0})    # ValidationError

---------------------------------------------
Inheritance
---------------------------------------------

A subclass inherits the parameters and the conditions of its parent. When it overrides only
the default value of a parameter, it keeps the constraints and the description. Tags and
variants are not inherited:

.. code-block:: python

    class LongTrainerConfig(TrainerConfig):
        epochs: int = Param(50)             # still 1 <= epochs <= 100

    class OpenTrainerConfig(TrainerConfig):
        epochs: int = Param(500, ge=1)      # epochs >= 1, without an upper limit

    class FreeTrainerConfig(TrainerConfig):
        epochs: int = Param(-1, ge=None)    # any integer

A new constraint or a new type replaces all inherited constraints. A constraint set to
``None`` removes them.

=============================================
Variants
=============================================

Variants are the values that a study compares with the default one. The default value must
not appear among them, otherwise a ``ValidationError`` is raised.

A configuration whose parameters have :math:`k_1, \dots, k_n` variants describes
:math:`(k_1 + 1) \times \dots \times (k_n + 1)` combinations. ``ModelConfig`` has two
parameters with one variant each, hence four combinations:

.. list-table::
    :header-rows: 1
    :widths: 20 20 60

    * - ``num_heads``
      - ``dropout``
      - Combination
    * - 8
      - 0.1
      - The default configuration
    * - 8
      - 0.3
      - Valid
    * - 6
      - 0.1
      - Rejected by ``heads_divide_hidden``
    * - 6
      - 0.3
      - Rejected by ``heads_divide_hidden``

:doc:`resolution` describes how cinnamon derives a key for each combination. Outside the
registry, the ``variants`` property lists the combinations that differ from the default:

.. code-block:: python

    config = ModelConfig()
    for combination in config.variants:
        print(combination['values'])
        variant = config.model_copy(update=combination['values'])

=============================================
Conditions
=============================================

A condition states which combinations of values are valid. It is a method decorated with
``@condition`` that returns ``True`` for a valid configuration. The name of the method is the
name of the condition, and its docstring is the description.

Constraints and conditions are checked at different times:

.. list-table::
    :header-rows: 1
    :widths: 30 30 40

    * - Declaration
      - Checked
      - On failure
    * - ``Param(ge=..., lt=...)``, types, and Pydantic validators
      - When the configuration is created or changed
      - ``ValidationError``
    * - ``@condition``
      - During :doc:`resolution`
      - The key is invalid, and the reason names the condition

Use a condition for a combination that a study should skip. Use a constraint, or the
``@model_validator`` decorator of Pydantic, for a configuration that must never exist.

A condition can read the parameters of a direct :doc:`dependency <dependencies>`, as in
``self.model.hidden_size``. It cannot read a dependency of a dependency, which raises
``UnresolvedDependencyException``. Declare such a condition on the configuration that holds
the key.

A subclass replaces a condition by defining a method with the same name.

---------------------------------------------
Conditions on one instance
---------------------------------------------

``add_condition`` adds a condition to a single instance. The name must be unique, and
``tags`` are optional:

.. code-block:: python

    config = ModelConfig()
    config.add_condition(
        name='small_model',
        condition=lambda c: c.hidden_size <= 128,
        description='The model fits on one device',
    )

---------------------------------------------
Checking conditions by hand
---------------------------------------------

``validate_conditions`` checks the conditions of an instance and of its nested
configurations. It raises ``ValidationFailureException`` on failure, or returns a result with
``strict=False``:

.. code-block:: python

    config = ModelConfig(num_heads=6)
    result = config.validate_conditions(strict=False)
    result.passed           # False
    result.error_message    # names the failed condition

=============================================
Reading a configuration
=============================================

Parameters are ordinary attributes. The following properties describe a whole
configuration:

.. list-table::
    :header-rows: 1
    :widths: 30 70

    * - Property
      - Content
    * - ``config.values``
      - Dictionary from parameter names to values
    * - ``config.fields``
      - Dictionary from parameter names to Pydantic field definitions
    * - ``config.dependencies``
      - Parameters that hold registration keys
    * - ``config.meta``
      - Tags and variants of each parameter, as in ``config.meta.dropout.variants``

``meta`` is also available on the class. Each instance has its own copy, so changing the
metadata of one instance affects no other.

Parameters can be searched by tag:

.. code-block:: python

    class TaggedConfig(Configuration):
        lr: float = Param(1e-3, tags={'optimizer'})
        dropout: float = Param(0.1, tags={'model'})

    config = TaggedConfig()
    [name for name in config.fields if 'optimizer' in config.meta[name].tags]   # ['lr']

=============================================
The default configuration
=============================================

``ModelConfig.default()`` returns the configuration that a registration stores, and is
equivalent to ``ModelConfig()``. Override it only when creating the configuration needs more
than default values.
