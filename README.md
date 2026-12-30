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

[Documentation](https://nlp-unibo.github.io/cinnamon/) · [Quickstart](https://nlp-unibo.github.io/cinnamon/quickstart.html) · [Tutorial](https://nlp-unibo.github.io/cinnamon/tutorial/index.html) · [Comparison](https://nlp-unibo.github.io/cinnamon/comparison.html) · [Interactive introduction](https://nlp-unibo.github.io/cinnamon/blog/index.html) · [Paper](https://arxiv.org/abs/2612.41309)

</div>

---

## Why cinnamon?

You start a grid of experiments in the evening. In the morning you find that one combination of
values was impossible: its run crashed, and the runs after it never started. Cinnamon is a Python
library that finds such combinations before the first run starts.

<a href="https://nlp-unibo.github.io/cinnamon/blog/index.html">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="https://raw.githubusercontent.com/nlp-unibo/cinnamon/main/docsrc/source/_extra/blog/preview.png">
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/nlp-unibo/cinnamon/main/docsrc/source/_static/figures/introduction-dark.webp">
  <img src="https://raw.githubusercontent.com/nlp-unibo/cinnamon/main/docsrc/source/_static/figures/introduction-light.webp" alt="A model cuts an image of a cat into patches. Two image sizes, three patch sizes, and two numbers of channels give twelve runs. With the condition, two runs are rejected, because patches of 24 pixels do not cover an image of 64 pixels.">
</picture>
</a>

Try this example yourself in the [interactive introduction](https://nlp-unibo.github.io/cinnamon/blog/index.html).

**Declare and check every combination.** A configuration declares the default value, the range, and
the alternative values of each parameter, called variants, together with the conditions between
parameters. Cinnamon derives every combination and rejects each invalid one with a reason, before
running any of them.

**Nest configurations.** A parameter can hold the key of another configuration, which can hold further
keys. In [`examples/nested`](https://github.com/nlp-unibo/cinnamon/tree/main/examples/nested), an
experiment contains a trainer, and the trainer contains a model. Variants and rejections pass through
every level, and each configuration declares only what it adds.

**Reuse configurations across projects.** A registration key identifies each configuration. Another
project uses the configuration by naming its key, and the variants and conditions follow.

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

In this example, a project named `vision` offers a model that cuts each image into square patches,
and a project named `cats` trains it. The files are in [`examples/`](https://github.com/nlp-unibo/cinnamon/tree/main/examples).

**1. Write the components.** They are plain Python classes, without any import from cinnamon.

```python
# vision/components.py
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
```

**2. Declare the configuration of the model.** `variants` lists the other values to try, and
`@condition` relates several parameters. Here, the patches must cover the whole image.

```python
# vision/configurations/model.py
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
```

**3. Use the model from another project.** The project `cats` names the key of the model. It declares
no variants and no condition.

```python
# cats/configurations/training.py
from cinnamon import Configuration, Param, RegistrationKey, register_class


@register_class(
    name="training",
    namespace="cats",
    component="vision.components.Training",
    build_dependencies=True,
    run_method="run",
)
class TrainingConfig(Configuration):
    images: str = Param("cats")
    model: RegistrationKey = Param(RegistrationKey("model", namespace="vision"))
```

**4. Resolve and run.** `Registry.build` derives and checks every combination before constructing
any component.

```python
# run_cats.py
from pathlib import Path

from cinnamon import Registry

root = Path(__file__).parent
valid, invalid = Registry.build(
    directory=root / "cats", external_directories=[root / "vision"]
)

for key in sorted(invalid, key=str):
    print("rejected:", key)

for key in sorted(Registry.retrieve_keys(names="training"), key=str):
    Registry.from_key(key).run()
```

The model has twelve combinations. Cinnamon rejects the two with patches of 24 pixels on images of 64
pixels, and the two trainings that use them. The remaining ten trainings run:

```text
rejected: name=model--tags=['channels=1', 'image_size=64', 'patch_size=24']--namespace=vision
rejected: name=model--tags=['image_size=64', 'patch_size=24']--namespace=vision
rejected: name=training--tags=['model.channels=1', 'model.image_size=64', 'model.patch_size=24']--namespace=cats
rejected: name=training--tags=['model.image_size=64', 'model.patch_size=24']--namespace=cats
cats: image 96, patch 16, channels 3
cats: image 64, patch 32, channels 1
cats: image 64, patch 16, channels 1
cats: image 96, patch 24, channels 1
cats: image 96, patch 32, channels 1
cats: image 96, patch 16, channels 1
cats: image 64, patch 32, channels 3
cats: image 64, patch 16, channels 3
cats: image 96, patch 24, channels 3
cats: image 96, patch 32, channels 3
```

The [quickstart](https://nlp-unibo.github.io/cinnamon/quickstart.html) of the documentation builds a
second example step by step, with a data loader, a model, and a task.

## Key concepts

| Concept | Description |
|---|---|
| [Configuration](https://nlp-unibo.github.io/cinnamon/concepts/configuration.html) | A Python class that declares parameters with types, ranges, variants, and conditions |
| [Registry and registration keys](https://nlp-unibo.github.io/cinnamon/concepts/registration.html) | A key combines a name, tags, and a namespace, and identifies a configuration and its component |
| [Dependencies](https://nlp-unibo.github.io/cinnamon/concepts/dependencies.html) | A parameter that holds a key nests another configuration, at any depth and also from an external project |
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
