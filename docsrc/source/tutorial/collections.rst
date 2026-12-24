.. _tutorial_collections:

5. Collections
*********************************************

A parameter can hold a list of keys, or a dictionary from strings to keys. Use a list when the
order matters, and a dictionary when the members need names.

.. code-block:: bash

    python examples/tutorial/05_collections.py

.. literalinclude:: ../../../examples/tutorial/05_collections.py
   :language: python
   :pyobject: ModelConfig

The component receives the keys in the same shape, and ``Registry.from_keys`` constructs all of
them while keeping that shape.

.. literalinclude:: ../../../examples/tutorial/05_collections.py
   :language: python
   :pyobject: Model

===============================================
What to notice
===============================================

- Lists and dictionaries of keys cannot be nested.
- ``Optional[list[RegistrationKey]]`` also declares dependencies.
- A list or a dictionary varies as a whole, as in ``Param([a, b], variants=[[a], [a, b, c]])``. The
  variants of its members are not inherited, as :doc:`../concepts/dependencies` describes.

===============================================
The whole file
===============================================

.. literalinclude:: ../../../examples/tutorial/05_collections.py
   :language: python
   :linenos:

Next: :doc:`conditions` rejects invalid combinations.
