.. _tutorial_variants:

3. Variants
*********************************************

A study usually compares several values of a parameter. ``variants`` lists the values to compare
with the default one.

.. code-block:: bash

    python examples/tutorial/03_variants.py

Resolution derives one key for each combination of values.

.. literalinclude:: ../../../examples/tutorial/03_variants.py
   :language: python
   :pyobject: ClassifierConfig

Three learning rates and two hidden sizes yield six configurations. ``dropout`` has no variants,
so it is the same in all of them and appears in no tag.

===============================================
What to notice
===============================================

- The default value belongs to the comparison, so two variants yield three configurations.
- Tags are derived from the values. A key such as the one tagged ``hidden_size=256`` and
  ``learning_rate=0.01`` is therefore the same in every run and on every machine.

===============================================
The whole file
===============================================

.. literalinclude:: ../../../examples/tutorial/03_variants.py
   :language: python
   :linenos:

Next: :doc:`dependencies` uses a configuration within another one.
