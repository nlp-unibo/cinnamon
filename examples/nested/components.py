from vision.components import Classifier


class Trainer:
    def __init__(self, model: Classifier, learning_rate: float):
        self.model = model
        self.learning_rate = learning_rate


class Experiment:
    def __init__(self, trainer: Trainer, seed: int):
        self.trainer = trainer
        self.seed = seed
