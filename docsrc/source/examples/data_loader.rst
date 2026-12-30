.. _data_loader:

Data Loader
*************************************

The first component loads the IMDB dataset, and downloads it when it is not on disk.

=============================================
``IMDBLoader``
=============================================

``IMDBLoader`` downloads, extracts, and parses the IMDB archive into a ``pandas.DataFrame``:

.. code-block:: python

    class IMDBLoader:

        def __init__(
            self,
            download_directory: Path,
            download_filename: str,
            dataset_name: str,
            download_url: str,
            samples_amount: int = -1,
        ):
            self.download_directory = download_directory
            self.download_filename = download_filename
            ...
            self.dataframe_path = self.extraction_path.joinpath(dataset_name)

        def download(self): ...

        def load_data(self) -> pd.DataFrame:
            """Download if needed, then return the dataset as a DataFrame."""
            ...

        def get_splits(self) -> Tuple[DataFrame, None, DataFrame]:
            """Return (train, val=None, test) splits."""
            df = self.load_data()
            limit = None if self.samples_amount == -1 else self.samples_amount
            train = df[df.split == 'train'].sample(frac=1)[:limit]
            test  = df[df.split == 'test' ].sample(frac=1)[:limit]
            return train, None, test

Its methods are:

- ``download()`` downloads and extracts the archive when needed, and then deletes it.
- ``load_data()`` returns the full dataset, from a cached CSV file when available.
- ``get_splits()`` returns shuffled training and test splits, with at most ``samples_amount`` rows
  each. The validation split is ``None``.

=============================================
``IMDBLoaderConfig``
=============================================

.. code-block:: python

    class IMDBLoaderConfig(Configuration):
        download_directory: Path = Param(
            Path(__file__).resolve().parent.parent.joinpath('datasets'),
            description='Folder the archive file is downloaded into'
        )
        download_filename: str = Param(
            'imdb.tar.gz',
            description='Name of the archive file'
        )
        dataset_name: str = Param(
            'dataset.csv',
            description='Name of the cached CSV file'
        )
        download_url: str = Param(
            'http://ai.stanford.edu/~amaas/data/sentiment/aclImdb_v1.tar.gz',
            description='URL to the dataset archive'
        )
        samples_amount: int = Param(
            500,
            ge=-1,
            description='Maximum number of samples per split, or -1 for all'
        )

        @classmethod
        @register_method(
            name='data_loader',
            tags={'imdb'},
            namespace='examples',
            component='examples.components.data_loader.IMDBLoader',
            run_method='load_data'
        )
        def default(cls) -> 'IMDBLoaderConfig':
            return super().default()

Each parameter has the name of a parameter of ``IMDBLoader.__init__``. Since ``run_method`` is
``'load_data'``, ``cmn-run`` calls that method when this key is selected.

=============================================
Demo script
=============================================

.. code-block:: python

    from pathlib import Path
    from cinnamon.registry import Registry
    from examples.components.data_loader import IMDBLoader

    if __name__ == '__main__':
        directory = Path(__file__).parent.parent.resolve()
        Registry.build(directory=directory)

        loader = Registry.instantiate(
            name='data_loader', tags={'imdb'}, namespace='examples'
        )
        df = loader.load_data()
        logging.info(df)

``Registry.build()`` loads and resolves the registrations, and ``Registry.instantiate()``
constructs the loader with the values of its configuration.

.. note::
    The demo script is at ``examples/demos/demo_data_loader.py``.
    Run it from the root of the repository with ``python -m examples.demos.demo_data_loader``.
