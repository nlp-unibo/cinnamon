.. _processor:

Processors
*************************************

Two components convert the text and the labels into numbers.

=============================================
``TfIdfProcessor``
=============================================

``TfIdfProcessor`` wraps scikit-learn's ``TfidfVectorizer`` to convert raw text
into a sparse tf-idf matrix:

.. code-block:: python

    class TfIdfProcessor:

        def __init__(self, **kwargs):
            self.vectorizer = TfidfVectorizer(**kwargs)

        def process(
            self,
            data: Optional[pd.DataFrame],
            is_training_data: bool = False,
        ) -> Optional[Any]:
            if data is None:
                return data
            if is_training_data:
                self.vectorizer.fit(data.x.values)
            return self.vectorizer.transform(data.x.values)

The constructor accepts every parameter of ``TfidfVectorizer``. ``TfIdfProcessorConfig`` declares
one of them, ``ngram_range``:

.. code-block:: python

    class TfIdfProcessorConfig(Configuration):
        ngram_range: Tuple[int, int] = Param(
            (1, 1),
            description='Vectorizer ngram_range hyper-parameter'
        )

        @classmethod
        @register_method(
            name='processor',
            tags={'tf-idf'},
            namespace='examples',
            component='examples.components.processor.TfIdfProcessor'
        )
        def default(cls) -> 'TfIdfProcessorConfig':
            return super().default()

=============================================
``LabelProcessor``
=============================================

``LabelProcessor`` wraps scikit-learn's ``LabelEncoder`` to convert string labels
(``'pos'``, ``'neg'``) into integers:

.. code-block:: python

    class LabelProcessor:

        def __init__(self):
            self.label_encoder = LabelEncoder()

        def process(
            self,
            data: Optional[pd.DataFrame],
            is_training_data: bool = False,
        ) -> Optional[Any]:
            if data is None:
                return data
            labels = data.y.values
            if is_training_data:
                self.label_encoder.fit(labels)
            return self.label_encoder.transform(labels)

``LabelProcessor`` has no parameters, so its registration uses the base ``Configuration``:

.. code-block:: python

    @register
    def register_processors():
        Registry.register_configuration(
            config=Configuration.default(),
            component='examples.components.processor.LabelProcessor',
            name='processor',
            tags={'label'},
            namespace='examples'
        )
