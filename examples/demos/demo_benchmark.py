"""Build the SVC pipeline, which loads the data, processes it, and evaluates a model."""

from pathlib import Path

from cinnamon import Registry, setup


@setup(directory=Path(__file__).parent.parent)
def main() -> None:
    benchmark = Registry.instantiate(
        name="benchmark", tags={"svc"}, namespace="examples"
    )
    benchmark.run()
