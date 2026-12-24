.. _examples:

Text classification pipeline
*********************************************

This section describes a complete machine learning pipeline, which performs binary sentiment analysis on the `IMDB dataset
<https://ai.stanford.edu/~amaas/data/sentiment/>`_ using a Support Vector Machine.
Data loading, preprocessing, classification, and evaluation are separate components, each with
its own configuration.

.. container:: figure

    .. image:: /_static/figures/pipeline-light.svg
        :class: only-light
        :alt: SVCBenchmark depends on IMDBLoader, TfIdfProcessor, LabelProcessor, and SVCModel.

    .. image:: /_static/figures/pipeline-dark.svg
        :class: only-dark
        :alt: SVCBenchmark depends on IMDBLoader, TfIdfProcessor, LabelProcessor, and SVCModel.

The benchmark depends on the four other components and constructs them in its ``run`` method.
Run it from the root of the repository:

.. code-block:: bash

    pip install -e ".[examples]"
    python -m examples.demos.demo_benchmark

.. note::
    The dataset is downloaded on first run.

This section assumes the concepts that the :doc:`../tutorial/index` introduces.

.. toctree::
   :maxdepth: 1
   :hidden:

   Overview <overview.rst>
   Data Loader <data_loader.rst>
   Processor <processor.rst>
   Model <model.rst>
   Benchmark <benchmark.rst>
   Catalog <catalog.rst>
