from cinnamon import Configuration, Param, condition, register_class


@register_class(
    name="model",
    namespace="vision",
    component="vision.components.Classifier",
)
class ModelConfig(Configuration):
    image_size: int = Param(96, variants=[64])
    patch_size: int = Param(16, variants=[24, 32])
    channels: int = Param(3, variants=[1])

    @condition
    def patches_cover_image(self) -> bool:
        return self.image_size % self.patch_size == 0
