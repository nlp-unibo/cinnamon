.. _tutorial_registration:

2. Registration
*********************************************

A component is a plain class, without a base class or a decorator. A registration names it by
import path, and cinnamon imports it only when it is constructed.

.. code-block:: bash

    python examples/tutorial/02_registration.py

.. literalinclude:: ../../../examples/tutorial/02_registration.py
   :language: python
   :pyobject: Tokenizer

A registration stores a configuration and the path of its component under a ``RegistrationKey``.
The key combines a name, a namespace, and optional tags, and is used to construct the
component.

===============================================
What to notice
===============================================

- The component is named ``f"{__name__}.Tokenizer"``, since it is defined in the script itself. A
  project writes its import path, such as ``mypackage.components.Tokenizer``.
- ``Registry.dag_resolution()`` returns the valid and the invalid keys. Step 6 shows invalid ones.
- ``Registry.from_key`` imports and constructs the component.
- ``Registry.retrieve_configuration`` returns the configuration without constructing anything.

===============================================
The whole file
===============================================

.. literalinclude:: ../../../examples/tutorial/02_registration.py
   :language: python
   :linenos:

Next: :doc:`variants` declares alternative values.
