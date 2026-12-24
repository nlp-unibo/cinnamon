.. _tutorial_dependencies:

4. Dependencies
*********************************************

A parameter that holds a ``RegistrationKey`` declares a dependency on another configuration.

.. code-block:: bash

    python examples/tutorial/04_dependencies.py

.. literalinclude:: ../../../examples/tutorial/04_dependencies.py
   :language: python
   :pyobject: PipelineConfig

By default, the component receives the key and constructs the dependency itself:

.. literalinclude:: ../../../examples/tutorial/04_dependencies.py
   :language: python
   :pyobject: Pipeline

With ``build_dependencies=True`` in its registration, the component receives the constructed
object instead, as :doc:`../concepts/component` describes.

===============================================
What to notice
===============================================

- ``TokenizerConfig`` declares a variant of ``lowercase``, whereas the pipeline declares none.
  Resolution still derives one pipeline per tokenizer, tagged for instance
  ``tokenizer.lowercase=False``.
- A component that receives a key can construct the dependency only when it needs it.

===============================================
The whole file
===============================================

.. literalinclude:: ../../../examples/tutorial/04_dependencies.py
   :language: python
   :linenos:

Next: :doc:`collections` declares several dependencies in one parameter.
