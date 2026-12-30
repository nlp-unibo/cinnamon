"""Build the IMDB data loader, load the dataset, and print it."""

from pathlib import Path

from cinnamon import Registry, setup


@setup(directory=Path(__file__).parent.parent)
def main() -> None:
    loader = Registry.instantiate(
        name="data_loader", tags={"imdb"}, namespace="examples"
    )
    print(loader.load_data())
