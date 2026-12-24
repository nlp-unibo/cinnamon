.. _concepts:

Concepts
*********************************************

Cinnamon separates what an experiment can be configured with from how it behaves. A
**component** is a Python class that implements behavior, such as a model. A
**configuration** declares the parameters that the constructor of a component receives.

.. container:: figure

    .. image:: /_static/figures/concepts-light.svg
        :class: only-light
        :alt: A configuration declares the values, the registry stores it under a key, resolution checks the combinations, and a component is constructed from a valid key.

    .. image:: /_static/figures/concepts-dark.svg
        :class: only-dark
        :alt: A configuration declares the values, the registry stores it under a key, resolution checks the combinations, and a component is constructed from a valid key.

The pages follow the order in which a project uses these concepts, and each page assumes
the previous ones.

.. list-table::
    :header-rows: 1
    :widths: 25 75

    * - Page
      - Content
    * - :doc:`configuration`
      - Parameters, constraints, variants, and conditions
    * - :doc:`registration`
      - Registration keys, and how to register a configuration
    * - :doc:`dependencies`
      - Configurations that use other configurations, also from external projects
    * - :doc:`resolution`
      - How keys are derived, checked, and rejected
    * - :doc:`component`
      - How to select a key and construct its component
    * - :doc:`limitations`
      - What cinnamon does not do, and what to watch for

The examples come from the two projects of the :doc:`../quickstart`: ``showcase`` offers a
data loader and a model, and ``study`` uses both in a task.

.. toctree::
    :maxdepth: 2
    :hidden:

    configuration
    registration
    dependencies
    resolution
    component
    limitations
