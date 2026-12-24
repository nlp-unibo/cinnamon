.. _benchmark:

Benchmark
*************************************

``SVCBenchmark`` trains and evaluates the classifier with the other four components.

=============================================
``SVCBenchmark``
=============================================

.. code-block:: python

    class SVCBenchmark:

        def __init__(
            self,
            data_loader: RegistrationKey,
            model: RegistrationKey,
            text_processor: RegistrationKey,
            label_processor: RegistrationKey,
        ):
            self.data_loader    = data_loader
            self.model          = model
            self.text_processor = text_processor
            self.label_processor = label_processor

        def run(self):
            logging.basicConfig(level=logging.INFO)

            data_loader = Registry.from_key(self.data_loader)
            train_df, val_df, test_df = data_loader.get_splits()

            text_processor  = Registry.from_key(self.text_processor)
            label_processor = Registry.from_key(self.label_processor)

            x_train = text_processor.process(data=train_df, is_training_data=True)
            y_train = label_processor.process(data=train_df, is_training_data=True)
            x_val   = text_processor.process(data=val_df)
            y_val   = label_processor.process(data=val_df)
            x_test  = text_processor.process(data=test_df)
            y_test  = label_processor.process(data=test_df)

            model = Registry.from_key(self.model)
            train_info, val_info = model.fit(
                x_train=x_train, y_train=y_train,
                x_val=x_val,     y_val=y_val
            )
            test_info = model.evaluate(x=x_test, y=y_test)

            logging.info(f'Train info:\n{train_info}')
            logging.info(f'Val info:\n{val_info}')
            logging.info(f'Test info:\n{test_info}')

The benchmark receives the keys of its dependencies, which is the default. It constructs each of
them in ``run()``, so that constructing the benchmark loads no data.

=============================================
``SVCBenchmarkConfig``
=============================================

.. code-block:: python

    class SVCBenchmarkConfig(Configuration):
        data_loader: RegistrationKey = Param(
            RegistrationKey(name='data_loader', tags={'imdb'}, namespace='examples'),
            description='Data loader'
        )
        text_processor: RegistrationKey = Param(
            RegistrationKey(name='processor', tags={'tf-idf'}, namespace='examples'),
            description='Text processor'
        )
        label_processor: RegistrationKey = Param(
            RegistrationKey(name='processor', tags={'label'}, namespace='examples'),
            description='Label processor'
        )
        model: RegistrationKey = Param(
            RegistrationKey(name='model', tags={'svc'}, namespace='examples'),
            description='Classifier model'
        )

        @classmethod
        @register_method(
            name='benchmark',
            tags={'svc'},
            namespace='examples',
            component='examples.components.benchmark.SVCBenchmark',
            run_method='run',
        )
        def default(cls) -> 'SVCBenchmarkConfig':
            return super().default()

A study replaces the classifier by subclassing this configuration and registering the subclass
under its own key:

.. code-block:: python

    @register_class(
        name='benchmark',
        namespace='my_project',
        component='examples.components.benchmark.SVCBenchmark',
        run_method='run',
    )
    class CustomBenchmarkConfig(SVCBenchmarkConfig):
        model: RegistrationKey = Param(
            RegistrationKey(name='model', tags={'custom'}, namespace='my_project')
        )

=============================================
Demo script
=============================================

.. code-block:: python

    from pathlib import Path
    from cinnamon.registry import Registry
    from examples.components.benchmark import SVCBenchmark

    if __name__ == '__main__':
        directory = Path(__file__).parent.parent.resolve()
        Registry.build(directory=directory)

        benchmark = Registry.instantiate(
            name='benchmark', tags={'svc'}, namespace='examples'
        )
        benchmark.run()

.. note::
    The demo script is at ``examples/demos/demo_benchmark.py``.
    Run it from the root of the repository with ``python -m examples.demos.demo_benchmark``.

:doc:`catalog` lists the registered keys.
