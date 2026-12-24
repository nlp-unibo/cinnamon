.. _resolution:

Resolution
*********************************************

**Resolution** derives every combination of variants and checks each of them, before
constructing any component. ``Registry.build`` loads a project and resolves it:

.. code-block:: python

    from pathlib import Path
    from cinnamon import Registry

    valid, invalid = Registry.build(
        directory=Path('study'),
        external_directories=[Path('showcase')],
    )

.. container:: figure

    .. image:: /_static/figures/resolution-light.svg
        :class: only-light
        :alt: Resolution loads 3 registrations, derives 9 combinations, and checks each of them. The result is 5 valid keys and 4 invalid keys, each with its reason.

    .. image:: /_static/figures/resolution-dark.svg
        :class: only-dark
        :alt: Resolution loads 3 registrations, derives 9 combinations, and checks each of them. The result is 5 valid keys and 4 invalid keys, each with its reason.

Each dependency is resolved before the configurations that use it. The result does not depend
on the order of registration. The counts in the figure are those of the :doc:`../quickstart`.

=============================================
Derived keys
=============================================

Each combination that differs from the default values receives a **derived key**. It keeps
the name, the tags, and the namespace of the registered key, and adds one tag per changed
parameter:

.. list-table::
    :header-rows: 1
    :widths: 45 25 30

    * - Value
      - Form of the tag
      - Example
    * - String, number, Boolean, ``None``, or enumeration member
      - ``parameter=value``
      - ``dropout=0.3``
    * - Any other value, such as a list
      - ``parameter=variant-i``
      - ``losses=variant-1``
    * - Key of a dependency
      - ``parameter.tag``
      - ``model.dropout=0.3``

The study of the :doc:`../quickstart` yields nine keys. Five are valid, and four are invalid
because the model has 6 heads:

.. list-table::
    :header-rows: 1
    :widths: 20 55 25

    * - Registration
      - Tags of the key
      - Outcome
    * - ``loader``
      - none
      - valid
    * - ``model``
      - none
      - valid
    * - ``model``
      - ``dropout=0.3``
      - valid
    * - ``model``
      - ``num_heads=6``
      - invalid
    * - ``model``
      - ``dropout=0.3``, ``num_heads=6``
      - invalid
    * - ``task``
      - none
      - valid
    * - ``task``
      - ``model.dropout=0.3``
      - valid
    * - ``task``
      - ``model.num_heads=6``
      - invalid
    * - ``task``
      - ``model.dropout=0.3``, ``model.num_heads=6``
      - invalid

Derived keys depend only on the declared values, so they are the same in every run and on
every machine. Two combinations that derive the same key raise
``VariantKeyCollisionException``.

=============================================
Invalid keys
=============================================

An invalid key does not stop resolution, so the other combinations remain available. A key is
invalid in the following cases:

1. A derived value violates a constraint, such as ``Param(0.1, lt=1, variants=[1.5])``.
2. A condition fails.
3. The component does not exist, or its constructor does not accept a parameter of the
   configuration.
4. A dependency listed in ``build_dependencies`` has no component.
5. One of its dependencies is invalid.

``metadata`` holds the reason of an invalid key, and ``cmn-build`` writes the reasons to
``registrations/invalid_keys.json``:

.. code-block:: python

    for key in invalid:
        print(key, key.metadata)

``Registry.build`` removes invalid keys from the registry, so they cannot be selected or run.

To check a component, cinnamon reads its source. It imports the component only to confirm an
error found there. A project without such errors is resolved without importing its components.

=============================================
Checks by stage
=============================================

The stage of a check determines whether a failure stops the program or only rejects a key.

.. list-table::
    :header-rows: 1
    :widths: 22 45 33

    * - Stage
      - Check
      - On failure
    * - Class definition
      - Pydantic can validate the type of each parameter
      - ``UnsupportedFieldTypeException``
    * - Configuration creation
      - Types, ranges, allowed values, and unknown parameters
      - ``ValidationError``
    * -
      - The default value is not among the variants
      - ``ValidationError``
    * - Loading
      - Each namespace belongs to one project
      - ``DuplicateNamespaceException``
    * -
      - The namespace of each key is declared by a given project
      - ``NamespaceNotFoundException``
    * - Resolution
      - Dependencies form no cycle
      - ``NotADAGException``
    * -
      - Each dependency is registered
      - ``NotRegisteredException``, with similar keys
    * -
      - Derived keys are distinct
      - ``VariantKeyCollisionException``
    * -
      - Conditions read direct dependencies only
      - ``UnresolvedDependencyException``
    * -
      - Constraints of derived values, conditions, and components
      - Invalid key, with the reason
    * - Construction
      - The key is registered and has a component
      - ``NotRegisteredException`` or ``NotBoundException``
    * -
      - The component has the class given as ``expected_type``
      - ``TypeError``

An exception raised while a configuration script executes reaches the caller of
``Registry.build`` as a ``RuntimeError`` with the same message.

``Registry.build`` stops at the first dependency that is not registered. ``cmn-check`` instead
reports all of them at once. With ``--deep``, it also imports every component and compares its
constructor with the configuration. :doc:`../reference/commands` describes both.
