.. _tutorial_conditions:

6. Conditions
*********************************************

Some combinations of values are invalid, such as a decoder wider than its encoder. A condition
declares which combinations are valid.

.. code-block:: bash

    python examples/tutorial/06_conditions.py

.. literalinclude:: ../../../examples/tutorial/06_conditions.py
   :language: python
   :pyobject: AutoencoderConfig

Two parameters with two values each yield four combinations. In one of them the decoder is wider
than the encoder, so the condition rejects it.

===============================================
What to notice
===============================================

- A failed condition raises no error. The key is returned among the invalid ones, with the reason
  of its rejection.
- A constraint such as ``ge=1`` instead raises an error as soon as a value violates it.
- ``cmn-build`` writes the valid and the invalid keys to ``registrations/``, with the reasons.

===============================================
The whole file
===============================================

.. literalinclude:: ../../../examples/tutorial/06_conditions.py
   :language: python
   :linenos:

Next: :doc:`project_layout` organizes a project in folders.
