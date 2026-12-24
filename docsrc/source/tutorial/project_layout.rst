.. _tutorial_project_layout:

7. A real project
*********************************************

A project keeps its registrations in a folder named ``configurations``, where ``Registry.build``
finds them, and can be run from the command line.

.. code-block:: text

    examples/tutorial/07_project_layout/
    ├── components/
    │   ├── __init__.py
    │   └── summariser.py       # plain classes
    └── configurations/
        ├── __init__.py
        └── summariser.py       # the registrations

``Registry.build`` executes every Python file in a ``configurations`` folder below the project
directory. The files may be in subfolders and may import each other. The folder ``components`` is
a convention, since each registration names the import path of its component.

A project with many registrations declares its keys in one module, as :ref:`registration_by_key`
describes. A project can also use the configurations of another one, as
:doc:`../concepts/dependencies` describes.

===============================================
The registrations
===============================================

.. literalinclude:: ../../../examples/tutorial/07_project_layout/configurations/summariser.py
   :language: python
   :linenos:

The file uses two forms of registration. ``@register_method`` decorates a class method of the
configuration, and ``@register`` decorates a function that registers any configuration.
:doc:`../concepts/registration` compares them with ``@register_class``.

``run_method="run"`` makes a key available to ``cmn-run``.

===============================================
The components
===============================================

.. literalinclude:: ../../../examples/tutorial/07_project_layout/components/summariser.py
   :language: python
   :linenos:

===============================================
Driving it from the command line
===============================================

.. code-block:: bash

    cd examples/tutorial/07_project_layout

    cmn-check -dir .          # report errors
    cmn-build -dir .          # resolve, and write the keys to registrations/
    cmn-run   -dir .          # select keys and run them

``cmn-run`` is interactive and needs ``pip install "cinnamon-core[cli]"``.
:doc:`../reference/commands` describes the four commands.

The two registrations yield four keys, since the strategy declares a variant and the summariser
depends on it:

.. code-block:: text

    strategy--tags=['truncate']
    strategy--tags=['sentences=2', 'truncate']
    summariser
    summariser--tags=['strategy.sentences=2', 'strategy.truncate']

The tags of the last key record which strategy the summariser uses.

===============================================
After the tutorial
===============================================

:doc:`../examples/index` applies the same steps to a text classification pipeline with
scikit-learn. :doc:`../concepts/index` describes each concept in full.
