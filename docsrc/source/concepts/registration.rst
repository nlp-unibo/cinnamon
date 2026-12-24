.. _registration:

Registry and registration keys
*********************************************

A **registration** stores a configuration in the **registry** under a **registration key**,
together with the import path of its component. From then on, the key identifies the
configuration and its component in other configurations, in scripts, and in the
command-line tools.

=============================================
Registration keys
=============================================

A key combines three parts:

.. list-table::
    :header-rows: 1
    :widths: 20 80

    * - Part
      - Meaning
    * - ``name``
      - What is registered, such as ``model``
    * - ``tags``
      - Optional set of strings that distinguish registrations with the same name
    * - ``namespace``
      - The project that declares the registration, or ``default`` when omitted

.. code-block:: python

    from cinnamon import RegistrationKey

    key = RegistrationKey(name='model', tags={'large'}, namespace='showcase')

Two keys are equal when their three parts are equal. Since each project has its own
namespaces, two projects can use the same name without conflict. Registering one key twice
raises ``AlreadyRegisteredException``, which names the file and the line of both declarations.

.. _registration_by_key:

---------------------------------------------
Declaring keys once
---------------------------------------------

A ``Namespace`` creates the keys of a project, so that each key is written in one place:

.. code-block:: python

    from cinnamon import Namespace

    NAMESPACE = Namespace('showcase')
    LOADER = NAMESPACE.key('loader')
    MODEL = NAMESPACE.key('model')
    LARGE_MODEL = NAMESPACE.key('model', 'large')

A registration and the configurations that refer to it then share one constant. In a project
with several configuration scripts, declare the keys in one module and import them.

.. note::
    ``Registry.build`` reads namespaces from the source, before executing it. Write each
    namespace as a string literal or as a module-level constant, and create each key at
    module level with ``NAMESPACE.key(...)``.

=============================================
Registering a configuration
=============================================

There are three ways to register a configuration. Use the first one that fits:

.. list-table::
    :header-rows: 1
    :widths: 30 70

    * - Form
      - Use
    * - ``@register_class``
      - One key for a configuration class
    * - ``@register_method``
      - Several keys for a configuration class
    * - ``@register``
      - A configuration class that is not yours, or registrations written in a loop

Each form takes either ``key``, or ``name``, ``tags``, and ``namespace``. Passing both raises
``TypeError``.

---------------------------------------------
One key per class
---------------------------------------------

.. code-block:: python

    from cinnamon import Configuration, Param, register_class

    @register_class(key=MODEL, component='showcase.components.Model')
    class ModelConfig(Configuration):
        hidden_size: int = Param(64, ge=1)
        num_heads: int = Param(8, ge=1)
        dropout: float = Param(0.1, ge=0, lt=1)

    @register_class(key=LARGE_MODEL, component='showcase.components.Model')
    class LargeModelConfig(ModelConfig):
        hidden_size: int = Param(1024)

---------------------------------------------
Several keys per class
---------------------------------------------

``@register_method`` decorates a class method that returns a configuration:

.. code-block:: python

    from cinnamon import Configuration, Param, register_method

    class ModelConfig(Configuration):
        hidden_size: int = Param(64, ge=1)

        @classmethod
        @register_method(key=MODEL, component='showcase.components.Model')
        def default(cls):
            return super().default()

        @classmethod
        @register_method(key=LARGE_MODEL, component='showcase.components.Model')
        def large(cls):
            return cls(hidden_size=1024)

---------------------------------------------
Registration in a function
---------------------------------------------

``@register`` decorates a function that calls ``Registry.register_configuration``:

.. code-block:: python

    from cinnamon import Registry, register

    @register
    def register_models():
        Registry.register_configuration(
            config=ModelConfig(),
            key=MODEL,
            component='showcase.components.Model',
        )

=============================================
Options of a registration
=============================================

.. list-table::
    :header-rows: 1
    :widths: 25 75

    * - Option
      - Meaning
    * - ``component``
      - Import path of the component, as a string
    * - ``build_dependencies``
      - Whether the component receives its dependencies constructed, as described in
        :doc:`component`
    * - ``run_method``
      - Name of a method without arguments, which ``cmn-run`` calls

The component is named by a string, so that loading a project does not import it. A project
whose components need PyTorch or scikit-learn can thus be checked without importing them.

=============================================
Where registrations are found
=============================================

``Registry.build`` executes the Python files in every folder named ``configurations`` below
the project directory:

.. code-block:: text

    showcase/
        components.py
        configurations/
            pipeline.py

.. code-block:: python

    from pathlib import Path
    from cinnamon import Registry

    valid, invalid = Registry.build(directory=Path('showcase'))

Components can be anywhere, since each registration names their import path. The search skips
hidden folders and folders that hold installed or generated files, such as ``build``,
``dist``, and ``site-packages``.

---------------------------------------------
Entry points
---------------------------------------------

``@setup`` builds the registry and then calls the decorated function, when the module runs as
a script:

.. code-block:: python

    from pathlib import Path
    from cinnamon import Registry, setup

    @setup(directory=Path(__file__).parent)
    def main():
        Registry.instantiate(name='task', namespace='study').run()

The function is called where it is defined, so place it at the end of the script. When the
module is imported, the function does not run. ``directory`` defaults to the working
directory. ``logging_level`` defaults to ``logging.INFO``, and ``None`` leaves logging
unchanged.

=============================================
Keys as text
=============================================

A key has a string form, used in logs, and a dictionary form, suited to JSON:

.. code-block:: python

    str(key)          # "name=model--tags=['large']--namespace=showcase"
    key.to_dict()     # {'name': 'model', 'namespace': 'showcase', 'tags': ['large']}

    RegistrationKey.from_string(str(key)) == key       # True
    RegistrationKey.from_dict(key.to_dict()) == key    # True

Tags are sorted in both forms, so the text of a key is the same in every run. Names, tags,
and namespaces must not contain ``--``.

``json_default`` serializes keys that are nested in other data:

.. code-block:: python

    import json
    from cinnamon import json_default

    json.dumps({'best': key}, default=json_default)
