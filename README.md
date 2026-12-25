<div align="center">

<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/nlp-unibo/cinnamon/main/docsrc/source/_static/logo-dark.svg">
    <img src="https://raw.githubusercontent.com/nlp-unibo/cinnamon/main/docsrc/source/_static/logo.svg" alt="cinnamon" width="420">
  </picture>
</h1>

**Declare, check, and reuse the configurations of machine learning experiments.**

[![PyPI version](https://img.shields.io/pypi/v/cinnamon-core)](https://pypi.org/project/cinnamon-core/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Tests](https://github.com/nlp-unibo/cinnamon/actions/workflows/ci.yml/badge.svg)](https://github.com/nlp-unibo/cinnamon/actions)

[Documentation](https://nlp-unibo.github.io/cinnamon/) · [Quickstart](https://nlp-unibo.github.io/cinnamon/quickstart.html) · [Tutorial](https://nlp-unibo.github.io/cinnamon/tutorial/index.html) · [Comparison](https://nlp-unibo.github.io/cinnamon/comparison.html) · [Animated introduction](https://nlp-unibo.github.io/cinnamon/blog/index.html) · [Paper](https://arxiv.org/abs/2612.41309)

</div>

---

## Why cinnamon?

A machine learning study compares many configurations of an experiment, and may build on the
models and data loaders of other projects. Cinnamon is a Python library that addresses two needs
of such a study.

**Declare and check every combination.** A configuration declares the default value, the range, and
the alternative values of each parameter, together with the conditions between parameters. Cinnamon
derives every combination and rejects each invalid one with a reason, before running any of them.

**Reuse configurations across projects.** A registration key identifies each configuration. Another
project uses the configuration by naming its key, and the alternative values and conditions follow.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/nlp-unibo/cinnamon/main/docsrc/source/_static/figures/reuse-dark.svg">
  <img src="https://raw.githubusercontent.com/nlp-unibo/cinnamon/main/docsrc/source/_static/figures/reuse-light.svg" alt="Four models of the showcase project, one per combination of dropout and num_heads, each lead to one task of the study project. The two models with 6 heads and their tasks are rejected.">
</picture>

The project `study` names the key of one model of the project `showcase`. It obtains one task per
combination of the values that `showcase` declares, and the invalid combinations are rejected.

## Installation

Cinnamon requires Python 3.10 or later.

```bash
pip install cinnamon-core
```

The package to import is `cinnamon`. The distribution named `cinnamon` on PyPI is an unrelated
project.

| Extra | Content | Command |
|---|---|---|
| `cli` | Prompts of `cmn-run` and `cmn-generate` | `pip install "cinnamon-core[cli]"` |
| `examples` | Dependencies of the scikit-learn example | `pip install "cinnamon-core[examples]"` |

## Quickstart

In this example, a project named `showcase` offers a data loader and a model, and a project named
`study` uses both in a task of its own. The files are in [`examples/`](https://github.com/nlp-unibo/cinnamon/tree/main/examples).

**1. Write the components.** They are plain Python classes, without any import from cinnamon.

```python
# showcase/components.py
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
```

**2. Declare their configurations.** `variants` lists alternative values, and `@condition` relates
several parameters.

```python
# showcase/configurations/pipeline.py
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
```

**3. Use them from another project.** The study names the keys of the loader and of the model. It
declares no alternative values.

```python
# study/configurations/tasks.py
from cinnamon import Configuration, Param, RegistrationKey, register_class


@register_class(
    name="task",
    namespace="study",
    component="showcase.components.Task",
    build_dependencies=True,
    run_method="run",
)
class TaskConfig(Configuration):
    loader: RegistrationKey = Param(RegistrationKey("loader", namespace="showcase"))
    model: RegistrationKey = Param(RegistrationKey("model", namespace="showcase"))
    epochs: int = Param(5, ge=1, description="Training epochs")
```

**4. Resolve and run.** `Registry.build` derives and checks every combination before constructing
any component.

```python
# run_study.py
from pathlib import Path

from cinnamon import Registry

root = Path(__file__).parent
valid, invalid = Registry.build(
    directory=root / "study", external_directories=[root / "showcase"]
)

for key in sorted(invalid, key=str):
    print("rejected:", key)

for key in sorted(Registry.retrieve_keys(names="task"), key=str):
    print("running: ", key)
    Registry.from_key(key).run()
```

The model has four combinations. Cinnamon rejects the two with 6 heads, since 6 does not divide 64,
and the two tasks that use them. The remaining two tasks run:

```text
rejected: name=model--tags=['dropout=0.3', 'num_heads=6']--namespace=showcase
rejected: name=model--tags=['num_heads=6']--namespace=showcase
rejected: name=task--tags=['model.dropout=0.3', 'model.num_heads=6']--namespace=study
rejected: name=task--tags=['model.num_heads=6']--namespace=study
running:  name=task--namespace=study
5 epochs, dropout=0.1
running:  name=task--tags=['model.dropout=0.3']--namespace=study
5 epochs, dropout=0.3
```

## Key concepts

| Concept | Description |
|---|---|
| [Configuration](https://nlp-unibo.github.io/cinnamon/concepts/configuration.html) | A Python class that declares parameters with types, ranges, variants, and conditions |
| [Registry and registration keys](https://nlp-unibo.github.io/cinnamon/concepts/registration.html) | A key combines a name, tags, and a namespace, and identifies a configuration and its component |
| [Dependencies](https://nlp-unibo.github.io/cinnamon/concepts/dependencies.html) | A parameter that holds a key uses another configuration, also from an external project |
| [Resolution](https://nlp-unibo.github.io/cinnamon/concepts/resolution.html) | Cinnamon derives one key per combination of values and checks each of them |
| [Construction and selection](https://nlp-unibo.github.io/cinnamon/concepts/component.html) | Valid keys can be searched by value, and construct the component they name |

## Command line

| Command | Purpose |
|---|---|
| `cmn-check` | Report unresolved keys, rejected keys, and wrong component paths |
| `cmn-build` | Write the valid and the invalid keys to JSON files, with the reason of each rejection |
| `cmn-run` | Select keys interactively and run them |
| `cmn-generate` | Write a script that runs the selected keys |

`cmn-check` exits with a nonzero status when it finds an error, so it can serve as a commit hook or a
step of continuous integration. The [command reference](https://nlp-unibo.github.io/cinnamon/reference/commands.html)
describes every option.

## Coming from another library?

| | cinnamon | Hydra | Gin | Fiddle | jsonargparse | Confection |
|---|---|---|---|---|---|---|
| Configurations are written in | Python | YAML | `.gin` files | Python | YAML | `.cfg` files |
| Alternative values | with the parameter | separate sweep | user code | separate sweep | user code | user code |
| Out-of-range value and violated condition found before the run | declared | user hook | user hook | user hook | user hook | user hook |
| Alternative values of an external project | follow the key | separate sweep file | user code | rewritten sweep | user code | user code |
| Command-line overrides | no | yes | user code | yes | yes | user code |
| Parallel launching | no | yes | no | no | no | no |

Prefer Hydra to launch runs in parallel or to change values from the command line, and Fiddle for
large sweeps with few constraints. Prefer cinnamon when many combinations are constrained by
conditions, or when several projects share configurations.

The [comparison page](https://nlp-unibo.github.io/cinnamon/comparison.html) maps the concepts of each
library to those of cinnamon and reports the benchmarks. Their code and results are in
[cinnamon-comparisons](https://github.com/nlp-unibo/cinnamon-comparisons).

## Limitations

Cinnamon derives every combination in advance, including those that a study never runs. It executes
the configuration scripts of the projects it loads, which must be trusted. Command-line overrides,
parallel launching, and experiment tracking are left to other tools. The
[limitations page](https://nlp-unibo.github.io/cinnamon/concepts/limitations.html) gives the full list.

## Learning cinnamon

The [tutorial](https://nlp-unibo.github.io/cinnamon/tutorial/index.html) has seven steps, each in a
file of [`examples/tutorial/`](https://github.com/nlp-unibo/cinnamon/tree/main/examples/tutorial/)
that can be run and changed.

The [scikit-learn example](https://nlp-unibo.github.io/cinnamon/examples/index.html) is a complete text
classification pipeline. It downloads the IMDB dataset on the first run:

```bash
git clone https://github.com/nlp-unibo/cinnamon && cd cinnamon
pip install -e ".[examples]"
python -m examples.demos.demo_benchmark
```

## Contributing

Contributions are welcome, and [`CONTRIBUTING.md`](https://github.com/nlp-unibo/cinnamon/blob/main/CONTRIBUTING.md)
describes how to set up the project and run its checks. For questions and bug reports, open an
[issue](https://github.com/nlp-unibo/cinnamon/issues) or contact
[Federico Ruggeri](mailto:federico.ruggeri6@unibo.it).

## Citation

If you use cinnamon in your research, please cite the [paper](https://arxiv.org/abs/2612.41309):

```bibtex
@misc{ruggeri2026cinnamon,
  title         = {cinnamon: A Python Library for Declaring, Checking, and
                   Reusing Configuration Spaces in Machine Learning},
  author        = {Ruggeri, Federico},
  year          = {2026},
  eprint        = {2612.41309},
  archivePrefix = {arXiv},
  primaryClass  = {cs.LG},
  url           = {https://arxiv.org/abs/2612.41309}
}
```

## License

[MIT](https://github.com/nlp-unibo/cinnamon/blob/main/LICENSE)
