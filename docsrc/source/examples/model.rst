.. _model:

SVM Classifier
*************************************

The model wraps the ``SVC`` classifier of scikit-learn.

=============================================
``SVCModel``
=============================================

.. code-block:: python

    class SVCModel:

        def __init__(self, C: float, kernel: str, class_weight: Optional[str] = 'balanced'):
            self.C = C
            self.kernel = kernel
            self.class_weight = class_weight
            self.model = SVC(C=self.C, kernel=self.kernel, class_weight=self.class_weight)

        def fit(
            self,
            x_train, y_train,
            x_val=None, y_val=None,
        ) -> Tuple[Dict[str, float], Optional[Dict[str, float]]]:
            self.model.fit(X=x_train, y=y_train)
            train_info = self.evaluate(x=x_train, y=y_train)
            if x_val is not None:
                return train_info, self.evaluate(x=x_val, y=y_val)
            return train_info, None

        def evaluate(self, x, y) -> Dict[str, float]:
            predictions = self.predict(x=x)
            return {
                'f1':  f1_score(y_pred=predictions, y_true=y),
                'acc': accuracy_score(y_pred=predictions, y_true=y),
            }

        def predict(self, x) -> Any:
            return self.model.predict(X=x)

``fit()`` trains the classifier and evaluates it on the training set, and on the validation set
when given. ``evaluate()`` returns the F1 score and the accuracy.

=============================================
``SVCModelConfig``
=============================================

.. literalinclude:: ../../../examples/configurations/pipeline.py
   :language: python
   :pyobject: SVCModelConfig

The registry constructs the model as ``SVCModel(C=1.0, kernel='linear',
class_weight='balanced')``.
