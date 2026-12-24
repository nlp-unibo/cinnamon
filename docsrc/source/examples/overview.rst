.. _examples_overview:

Overview
=============================================

The pipeline has five components:

- ``IMDBLoader`` downloads and parses the IMDB dataset.
- ``TfIdfProcessor`` computes tf-idf features, and ``LabelProcessor`` encodes the labels.
- ``SVCModel`` wraps the SVC classifier of scikit-learn.
- ``SVCBenchmark`` uses the other four to train and evaluate the classifier.

=============================================
Project layout
=============================================

.. code-block::

    examples/
        components/
            data_loader.py      ← IMDBLoader
            processor.py        ← TfIdfProcessor, LabelProcessor
            model.py            ← SVCModel
            benchmark.py        ← SVCBenchmark
        configurations/
            data_loader.py      ← IMDBLoaderConfig
            processor.py        ← TfIdfProcessorConfig, LabelProcessor registration
            model.py            ← SVCModelConfig
            benchmark.py        ← SVCBenchmarkConfig
        demos/
            demo_data_loader.py ← run IMDBLoader standalone
            demo_benchmark.py   ← run the full pipeline


=============================================
Installation
=============================================

The pipeline is part of the repository, so clone it and install the ``examples`` extra:

.. code-block:: bash

    git clone https://github.com/nlp-unibo/cinnamon && cd cinnamon
    pip install -e ".[examples]"

=============================================
Running the demos
=============================================

Run the full benchmark pipeline, from the repository root:

.. code-block:: bash

    python -m examples.demos.demo_benchmark

Run only the data loader:

.. code-block:: bash

    python -m examples.demos.demo_data_loader

Run both from the root of the repository, since the components are named by import paths that
start with ``examples``.

=============================================
Using these components in your own project
=============================================

Another project can use these configurations by passing the folder as an external directory:

.. code-block:: python

    from pathlib import Path
    from cinnamon.registry import Registry

    Registry.build(
        directory=Path('.'),                           # your project
        external_directories=[Path('path/to/examples')]
    )

Its configurations can then name the keys of the pipeline:

.. code-block:: python

    from cinnamon.configuration import Configuration, Param
    from cinnamon.registry import RegistrationKey, register_method

    class CustomBenchmarkConfig(Configuration):
        data_loader: RegistrationKey = Param(
            RegistrationKey(name='data_loader', tags={'imdb'}, namespace='examples')
        )
        model: RegistrationKey = Param(
            RegistrationKey(name='model', tags={'svc'}, namespace='examples')
        )

        @classmethod
        @register_method(name='benchmark', tags={'custom'}, namespace='my_project',
                         component='components.CustomBenchmark', run_method='run')
        def default(cls) -> 'CustomBenchmarkConfig':
            return super().default()

The folder that contains ``examples`` must be importable when the components are constructed.
