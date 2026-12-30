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

.. literalinclude:: ../../../examples/configurations/pipeline.py
   :language: python
   :pyobject: TfIdfProcessorConfig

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

.. literalinclude:: ../../../examples/configurations/pipeline.py
   :language: python
   :pyobject: register_label_processor
