class DataLoader:
    def __init__(self, folder: str, batch_size: int):
        self.folder = folder
        self.batch_size = batch_size


class Model:
    def __init__(self, hidden_size: int, num_heads: int, dropout: float):
        self.hidden_size = hidden_size
        self.num_heads = num_heads
        self.dropout = dropout


class Task:
    def __init__(self, loader: DataLoader, model: Model, epochs: int):
        self.loader = loader
        self.model = model
        self.epochs = epochs

    def run(self) -> None:
        print(f"{self.epochs} epochs, dropout={self.model.dropout}")
