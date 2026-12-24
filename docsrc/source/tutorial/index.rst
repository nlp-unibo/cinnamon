.. _tutorial:

Tutorial
*********************************************

The tutorial has seven steps, each in a runnable file under ``examples/tutorial/``. The files
need only cinnamon. Run each one, change a value, and run it again.

.. code-block:: bash

    git clone https://github.com/nlp-unibo/cinnamon && cd cinnamon
    pip install cinnamon-core
    python examples/tutorial/01_configuration.py

A component implements behavior, and a configuration declares the parameters it runs with. A
study usually runs one component with many configurations.

=============================================
The steps
=============================================

====================================  ==================================================
Page                                  Introduces
====================================  ==================================================
:doc:`configuration`                  ``Configuration``, ``Param``, validation
:doc:`registration`                   components as plain classes, ``RegistrationKey``
:doc:`variants`                       one component, many configurations
:doc:`dependencies`                   configurations that reference other registrations
:doc:`collections`                    ``list`` and ``dict`` of keys
:doc:`conditions`                     conditions, and the valid/invalid split
:doc:`project_layout`                 the real directory layout and the CLI
====================================  ==================================================

.. container:: figure

    .. image:: /_static/figures/tutorial-light.svg
        :class: only-light
        :alt: The seven steps: configuration, registration, variants, dependencies, collections, conditions, and a real project. The first six use one file each, and the last one uses a folder.

    .. image:: /_static/figures/tutorial-dark.svg
        :class: only-dark
        :alt: The seven steps: configuration, registration, variants, dependencies, collections, conditions, and a real project. The first six use one file each, and the last one uses a folder.

Steps 1 to 6 keep everything in a single file. They call ``Registry.register_configuration`` and
name components with ``f"{__name__}.ClassName"``. A project instead uses the folders and the
decorators of step 7, and names components by import path, as in
``"mypackage.components.Tokenizer"``.

.. toctree::
   :maxdepth: 1
   :hidden:

   1. Configuration <configuration.rst>
   2. Registration <registration.rst>
   3. Variants <variants.rst>
   4. Dependencies <dependencies.rst>
   5. Collections <collections.rst>
   6. Conditions <conditions.rst>
   7. A real project <project_layout.rst>
