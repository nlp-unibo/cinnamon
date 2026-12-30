class Classifier:
    def __init__(self, image_size: int, patch_size: int, channels: int):
        if image_size % patch_size != 0:
            raise ValueError(f"{patch_size} does not divide {image_size}")
        self.image_size = image_size
        self.patch_size = patch_size
        self.channels = channels


class Training:
    def __init__(self, images: str, model: Classifier):
        self.images = images
        self.model = model

    def run(self) -> None:
        model = self.model
        values = f"patch {model.patch_size}, channels {model.channels}"
        print(f"{self.images}: image {model.image_size}, {values}")
