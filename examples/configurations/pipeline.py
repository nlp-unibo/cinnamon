from pathlib import Path
from typing import Tuple

from cinnamon import (
    Configuration,
    Namespace,
    Param,
    RegistrationKey,
    Registry,
    register,
    register_class,
)

NAMESPACE = Namespace("examples")
DATA_LOADER = NAMESPACE.key("data_loader", "imdb")
TEXT_PROCESSOR = NAMESPACE.key("processor", "tf-idf")
LABEL_PROCESSOR = NAMESPACE.key("processor", "label")
MODEL = NAMESPACE.key("model", "svc")
BENCHMARK = NAMESPACE.key("benchmark", "svc")


@register_class(
    key=DATA_LOADER,
    component="examples.components.data_loader.IMDBLoader",
    run_method="load_data",
)
class IMDBLoaderConfig(Configuration):
    download_directory: Path = Param(
        Path(__file__).resolve().parent.parent.joinpath("datasets"),
        description="Folder the archive file is downloaded into",
    )
    download_filename: str = Param(
        "imdb.tar.gz", description="Name of the archive file"
    )
    dataset_name: str = Param("dataset.csv", description="Name of the cached CSV file")
    download_url: str = Param(
        "http://ai.stanford.edu/~amaas/data/sentiment/aclImdb_v1.tar.gz",
        description="URL of the dataset archive",
    )
    samples_amount: int = Param(
        500, ge=-1, description="Maximum number of samples per split, or -1 for all"
    )


@register_class(
    key=TEXT_PROCESSOR, component="examples.components.processor.TfIdfProcessor"
)
class TfIdfProcessorConfig(Configuration):
    ngram_range: Tuple[int, int] = Param(
        (1, 1), description="Shortest and longest n-grams to extract"
    )


@register
def register_label_processor():
    Registry.register_configuration(
        config=Configuration.default(),
        key=LABEL_PROCESSOR,
        component="examples.components.processor.LabelProcessor",
    )


@register_class(key=MODEL, component="examples.components.model.SVCModel")
class SVCModelConfig(Configuration):
    C: float = Param(1.0, gt=0, description="Regularization parameter of the SVC")
    kernel: str = Param("linear", description="Kernel of the SVC")
    class_weight: str = Param(
        "balanced", description="Weighting strategy for class imbalance"
    )


@register_class(
    key=BENCHMARK,
    component="examples.components.benchmark.SVCBenchmark",
    run_method="run",
)
class SVCBenchmarkConfig(Configuration):
    data_loader: RegistrationKey = Param(DATA_LOADER, description="Data loader")
    text_processor: RegistrationKey = Param(
        TEXT_PROCESSOR, description="Text processor"
    )
    label_processor: RegistrationKey = Param(
        LABEL_PROCESSOR, description="Label processor"
    )
    model: RegistrationKey = Param(MODEL, description="Classifier")
