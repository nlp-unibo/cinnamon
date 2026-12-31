.. _component:

Construction and selection
*********************************************

After :doc:`resolution`, the registry constructs the component of any valid key.

=============================================
Constructing a component
=============================================

``Registry.from_key`` imports the component of a key and calls its constructor with the values
of the configuration. ``Registry.instantiate`` does the same from the parts of the key:

.. code-block:: python

    from cinnamon import RegistrationKey, Registry

    key = RegistrationKey('model', namespace='showcase')
    model = Registry.from_key(key)

    model = Registry.instantiate(
        name='model', namespace='showcase', tags={'dropout=0.3'}
    )

Constructor parameters take their names from configuration fields or from keyword arguments
declared at registration. A component is a plain class and can also be constructed without
cinnamon:

.. literalinclude:: ../../../examples/showcase/components.py
   :language: python
   :pyobject: Model

Both methods accept ``expected_type``, which raises ``TypeError`` when the component is not an
instance of the given class.

---------------------------------------------
Overriding values
---------------------------------------------

Additional keyword arguments replace the values of the configuration for one construction:

.. code-block:: python

    task = Registry.from_key(key, epochs=9)

.. warning::
    These values are passed to the constructor without validation. They are meant for values
    known only at run time, such as a size computed from the data.

---------------------------------------------
Arguments supplied at build time
---------------------------------------------

A parent sometimes knows a value only after building another component. Declare the
parameter on the registration instead of giving it a placeholder field:

.. code-block:: python

    from cinnamon import Configuration, RegistrationKey, Registry, register_class

    @register_class(
        name="selector", namespace="model", component="components.Selector",
        build_args={"input_size"},
    )
    class SelectorConfig(Configuration):
        width: int = 32

    # In the parent, after building the backbone:
    key = RegistrationKey("selector", namespace="model")
    selector = Registry.from_key(key, input_size=backbone.output_size)

``register_method`` and ``Registry.register_configuration`` accept the same set of names.
``cmn-check --deep`` accepts a declared argument in place of a field. A required
parameter supplied by neither is still an error. Unlike an override, every declared
argument must be passed on each build, or construction raises ``TypeError``.

---------------------------------------------
What a component records
---------------------------------------------

A constructed component carries the key and the arguments it was constructed with:

.. code-block:: python

    task.registration_key    # the key passed to Registry.from_key
    task.build_args          # {'epochs': 9}

A run can store both to be constructed again later. A component that does not accept new
attributes, for instance because of ``__slots__``, is constructed without them.

=============================================
Receiving dependencies
=============================================

A component receives each dependency either constructed or as a key. The
``build_dependencies`` option of the registration decides which:

.. list-table::
    :header-rows: 1
    :widths: 30 70

    * - Value
      - What the component receives
    * - ``False``, the default
      - The key of every dependency
    * - ``True``
      - Every dependency constructed
    * - A set of parameter names
      - The named dependencies constructed, and the keys of the others

---------------------------------------------
Constructed dependencies
---------------------------------------------

With ``build_dependencies=True``, the component does not import cinnamon:

.. literalinclude:: ../../../examples/showcase/components.py
   :language: python
   :pyobject: Task

Use this form when a component always needs its dependencies and passes them no further
argument. A keyword argument that names a dependency replaces it, as in
``Registry.from_key(key, model=my_model)``, and the dependency is then not constructed.

---------------------------------------------
Dependencies as keys
---------------------------------------------

By default, the component receives the key and constructs the dependency itself. Use this form
when the component decides whether to construct it, or computes one of its arguments:

.. code-block:: python

    from cinnamon import RegistrationKey, Registry

    class Classifier:
        def __init__(self, encoder: RegistrationKey, head: RegistrationKey):
            self.encoder = Registry.from_key(encoder)
            self.head = Registry.from_key(
                head, input_size=self.encoder.output_size
            )

``Registry.from_keys`` constructs a list or a dictionary of keys and keeps its shape. It also
accepts a single key, and returns ``None`` for ``None``:

.. code-block:: python

    class Objective:
        def __init__(self, losses, metrics):
            self.losses = Registry.from_keys(losses)     # list, same order
            self.metrics = Registry.from_keys(metrics)   # dictionary, same names

---------------------------------------------
Naming the type of a dependency
---------------------------------------------

A parameter can name the class that its key constructs, for readers and type checkers. The
dotted path avoids importing the component in the configuration script:

.. code-block:: python

    from typing import TYPE_CHECKING

    from cinnamon import Configuration, Param, RegistrationKey

    if TYPE_CHECKING:
        import showcase.components

    class TypedTaskConfig(Configuration):
        model: RegistrationKey["showcase.components.Model"] = Param(MODEL)

Cinnamon does not check this type at run time. A name that is undefined at run time, such as
``RegistrationKey[Model]`` with an import under ``TYPE_CHECKING``, raises
``UnresolvedKeyTypeException``. Use the dotted path in that case.

=============================================
Selecting keys
=============================================

``Registry.retrieve_keys`` returns the valid keys that match every given filter:

.. code-block:: python

    Registry.retrieve_keys(names='task')
    Registry.retrieve_keys(names='task', namespaces='study')
    Registry.retrieve_keys(tags={'model.dropout=0.3'})
    Registry.retrieve_keys(names='model', untagged=True)

``untagged=True`` returns the registrations declared without tags, together with their derived
keys.

---------------------------------------------
Selecting by value
---------------------------------------------

A derived key has a tag only for the values that differ from the defaults. ``variants``
searches by value instead, so it also finds the default values:

.. code-block:: python

    Registry.retrieve_keys(names='model', variants={'dropout': 0.1})
    Registry.retrieve_keys(names='task', variants={'model.dropout': 0.1})

A dotted name reads a parameter of a dependency. Only parameters with variants can be searched.

---------------------------------------------
Reading registrations
---------------------------------------------

.. list-table::
    :header-rows: 1
    :widths: 45 55

    * - Method
      - Result
    * - ``Registry.retrieve_configuration``
      - The configuration of a key
    * - ``Registry.retrieve_configuration_info``
      - The configuration, the component path, and the run method
    * - ``Registry.retrieve_runnable_keys``
      - The keys registered with ``run_method``
    * - ``Registry.retrieve_variant_values``
      - The values of the parameters with variants
    * - ``Registry.retrieve_user_tags``
      - The tags of a key without those added by resolution

=============================================
Constructing in other processes
=============================================

A process can construct components without loading the project again.
``Registry.freeze_runtime`` returns the resolved registry as a dictionary that can be pickled,
and ``Registry.install_runtime`` loads it:

.. code-block:: python

    import pickle
    from cinnamon import Registry

    payload = pickle.dumps(Registry.freeze_runtime())

    # in another process
    Registry.install_runtime(pickle.loads(payload))
    task = Registry.from_key(key)

A value that cannot be pickled raises ``UnserializableRuntimeException``, which names the key
and the parameter. Starting the processes is left to the project.

.. warning::
    Load only payloads that your own code produced, since unpickling can execute code.
