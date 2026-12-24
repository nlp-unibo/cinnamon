.. _tutorial_configuration:

1. Configuration
*********************************************

A configuration declares parameters with types, default values, and descriptions. This step
creates one without registering it.

.. code-block:: bash

    python examples/tutorial/01_configuration.py

Each parameter is a class attribute with a type annotation and a ``Param``. ``Param`` extends the
``Field`` function of Pydantic with the ``variants`` that step 3 uses.

.. literalinclude:: ../../../examples/tutorial/01_configuration.py
   :language: python
   :pyobject: TokenizerConfig

Constraints are checked when a value is set, so an invalid value never reaches a component.

===============================================
What to notice
===============================================

- ``config.values`` is a dictionary from parameter names to values. Its entries are the arguments
  of the constructor of the component.
- Descriptions are stored with the parameters, in ``model_fields``.
- The end of the file has a commented parameter that holds a ``sqlite3.Connection``. When it is
  uncommented, cinnamon raises an error, since a configuration must not hold a live object.

===============================================
The whole file
===============================================

.. literalinclude:: ../../../examples/tutorial/01_configuration.py
   :language: python
   :linenos:

Next: :doc:`registration` binds a configuration to a component.
