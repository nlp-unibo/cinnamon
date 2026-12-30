.. _overview:

Cinnamon
*********************************************

Cinnamon is a Python library for declaring, checking, and reusing the configurations of
machine learning experiments.

A study typically compares many configurations of an experiment, such as a model with
different dropout rates and numbers of attention heads. It may also build on the models
and data loaders of other projects. Cinnamon addresses two needs of such a study.

**Declare and check every combination.** A configuration declares the default value, the
range, and the alternative values of each parameter, together with the conditions between
parameters. Cinnamon derives every combination of these values. It rejects each invalid
one with a reason, before running any of them.

**Reuse configurations across projects.** Each configuration is identified by a
registration key. Another project uses the configuration by naming its key. The
alternative values and the conditions follow the key, so they are not declared again.

===============================================
An example
===============================================

A project named ``showcase`` offers a model. Its configuration declares three parameters,
two of which have an alternative value, and one condition:

.. literalinclude:: ../../examples/showcase/configurations/pipeline.py
   :language: python
   :start-at: @register_class(key=MODEL
   :end-at: return self.hidden_size

The model itself is a plain Python class, which does not import cinnamon:

.. literalinclude:: ../../examples/showcase/components.py
   :language: python
   :pyobject: Model

A second project, named ``study``, uses the model in a task of its own by naming its key:

.. literalinclude:: ../../examples/study/configurations/tasks.py
   :language: python
   :start-at: @register_class

The study declares no alternative values. Still, cinnamon derives one task for each of the
four models, and rejects the two tasks whose model has 6 heads, since 6 does not divide 64:

.. container:: figure

    .. image:: /_static/figures/reuse-light.svg
        :class: only-light
        :alt: Four models of the showcase project, one per combination of dropout and num_heads, each lead to one task of the study project. The two models with 6 heads and their tasks are rejected.

    .. image:: /_static/figures/reuse-dark.svg
        :class: only-dark
        :alt: Four models of the showcase project, one per combination of dropout and num_heads, each lead to one task of the study project. The two models with 6 heads and their tasks are rejected.

The complete example is in the `examples folder
<https://github.com/nlp-unibo/cinnamon/tree/main/examples>`_ of the repository, and
:doc:`quickstart` builds it step by step.

===============================================
Install
===============================================

Cinnamon requires Python 3.10 or later:

.. code-block:: bash

    pip install cinnamon-core

.. note::
    The distribution is named ``cinnamon-core``, and the package to import is named
    ``cinnamon``. The distribution named ``cinnamon`` on PyPI is an unrelated project.

The base installation includes the library and the commands ``cmn-check`` and
``cmn-build``. The interactive commands ``cmn-run`` and ``cmn-generate`` need the ``cli``
extra:

.. code-block:: bash

    pip install "cinnamon-core[cli]"

===============================================
Where to go next
===============================================

.. list-table::
    :header-rows: 1
    :widths: 25 75

    * - Section
      - Content
    * - :doc:`quickstart`
      - The example above, from an empty folder to a running study
    * - :doc:`tutorial/index`
      - Seven runnable steps, each introducing one idea
    * - :doc:`concepts/index`
      - Configurations, registration keys, dependencies, resolution, and construction
    * - :doc:`examples/index`
      - A text classification pipeline with scikit-learn
    * - :doc:`comparison`
      - Cinnamon for users of Hydra, Gin, Fiddle, jsonargparse, and Confection
    * - :doc:`reference/index`
      - Commands, performance, and API
    * - `Interactive introduction <blog/index.html>`__
      - Configurations, variants, conditions, nesting, and keys, on an image classifier to play with

===============================================
Citation
===============================================

The `paper <https://arxiv.org/abs/2612.41309>`__ describes the design of cinnamon and compares it
with other libraries. If you use cinnamon in your research, please cite it:

.. code-block:: bibtex

    @misc{ruggeri2026cinnamon,
      title         = {cinnamon: A Python Library for Declaring, Checking, and
                       Reusing Configuration Spaces in Machine Learning},
      author        = {Ruggeri, Federico},
      year          = {2026},
      eprint        = {2612.41309},
      archivePrefix = {arXiv},
      primaryClass  = {cs.LG},
      url           = {https://arxiv.org/abs/2612.41309}
    }

===============================================
Contact
===============================================

For questions and bug reports, open an `issue
<https://github.com/nlp-unibo/cinnamon/issues>`_ or contact `Federico Ruggeri
<https://federicoruggeri.github.io>`_.

.. toctree::
   :maxdepth: 2
   :hidden:
   :titlesonly:

   Quickstart <quickstart>
   Tutorial <tutorial/index>
   Concepts <concepts/index>
   Examples <examples/index>
   Comparison <comparison>
   Reference <reference/index>
   Contributing <project/contributing>
