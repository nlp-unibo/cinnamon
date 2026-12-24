.. _quickstart:

Quickstart
****************************

This page builds a small study in four steps. A project named ``showcase`` offers a data
loader and a model, and a project named ``study`` uses both in a training task. The code
needs only ``pip install cinnamon-core``.

The two projects have the following layout:

.. code-block:: text

    showcase/
        __init__.py
        components.py
        configurations/
            __init__.py
            pipeline.py
    study/
        configurations/
            __init__.py
            tasks.py
    run_study.py

=============================================
1. Write the components
=============================================

A **component** is a Python class that implements behavior. It needs no base class, no
decorator, and no import from cinnamon.

``showcase/components.py``

.. literalinclude:: ../../examples/showcase/components.py
   :language: python

=============================================
2. Declare the configurations
=============================================

A **configuration** declares the parameters that the constructor of a component receives.
``Param`` holds the default value of a parameter, its range, its description, and its
alternative values, which are called **variants**. A method decorated with ``@condition``
relates several parameters.

``showcase/configurations/pipeline.py``

.. literalinclude:: ../../examples/showcase/configurations/pipeline.py
   :language: python

``@register_class`` stores each configuration under a **registration key**, together with
the import path of its component. A key combines a name, optional tags, and a namespace,
which identifies the project.

Registrations must be in a folder named ``configurations``, where cinnamon looks for them.

=============================================
3. Use them from another project
=============================================

The study declares a task of its own. Two of its parameters hold the keys of the loader
and of the model, which makes them **dependencies**.

``study/configurations/tasks.py``

.. literalinclude:: ../../examples/study/configurations/tasks.py
   :language: python

With ``build_dependencies=True``, the task receives the loader and the model as constructed
objects. ``run_method`` names the method that the command ``cmn-run`` calls.

=============================================
4. Resolve and run
=============================================

``Registry.build`` loads the registrations, derives every combination of variants, and
checks each of them. It returns the valid keys and the invalid ones.

``run_study.py``

.. literalinclude:: ../../examples/run_study.py
   :language: python

Running ``python run_study.py`` prints:

.. code-block:: text

    rejected: name=model--tags=['dropout=0.3', 'num_heads=6']--namespace=showcase
    rejected: name=model--tags=['num_heads=6']--namespace=showcase
    rejected: name=task--tags=['model.dropout=0.3', 'model.num_heads=6']--namespace=study
    rejected: name=task--tags=['model.num_heads=6']--namespace=study
    running:  name=task--namespace=study
    5 epochs, dropout=0.1
    running:  name=task--tags=['model.dropout=0.3']--namespace=study
    5 epochs, dropout=0.3

The model has two parameters with one variant each, hence four combinations. Those with 6
heads violate ``heads_divide_hidden``, and so do the tasks that use them. The two remaining
tasks run.

=============================================
Check a project from the command line
=============================================

``cmn-check`` loads and resolves a project without running it. It exits with a nonzero
status when it finds an error, so it can serve as a commit hook or a step of continuous
integration. External projects are listed in a JSON file:

.. code-block:: bash

    echo '["showcase"]' > external.json
    cmn-check -dir study -ext external.json

:doc:`reference/commands` describes the four commands.

=============================================
Next steps
=============================================

The :doc:`tutorial <tutorial/index>` introduces one idea per step, in files that can be run
and changed. :doc:`concepts/index` describes each concept in full.
