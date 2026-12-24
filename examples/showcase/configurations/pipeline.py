from cinnamon import Configuration, Namespace, Param, condition, register_class

NAMESPACE = Namespace("showcase")
LOADER = NAMESPACE.key("loader")
MODEL = NAMESPACE.key("model")


@register_class(key=LOADER, component="showcase.components.DataLoader")
class LoaderConfig(Configuration):
    folder: str = Param("data/", description="Dataset folder")
    batch_size: int = Param(16, ge=1, description="Samples per batch")


@register_class(key=MODEL, component="showcase.components.Model")
class ModelConfig(Configuration):
    hidden_size: int = Param(64, ge=1, description="Hidden layer width")
    num_heads: int = Param(8, ge=1, variants=[6], description="Attention heads")
    dropout: float = Param(0.1, ge=0, lt=1, variants=[0.3], description="Dropout")

    @condition
    def heads_divide_hidden(self) -> bool:
        return self.hidden_size % self.num_heads == 0
