# cinnamon tutorial

The tutorial has seven steps, each in a runnable file that needs only cinnamon. Run them in order,
change a value, and run them again.

```bash
pip install -e .
python examples/tutorial/01_configuration.py
```

The [documentation](https://nlp-unibo.github.io/cinnamon/tutorial/index.html) comments each step.

| Step | File | Content |
|---|---|---|
| 1 | [`01_configuration.py`](01_configuration.py) | `Configuration`, `Param`, and validation |
| 2 | [`02_registration.py`](02_registration.py) | Components, `RegistrationKey`, and `Registry.from_key` |
| 3 | [`03_variants.py`](03_variants.py) | One component with many configurations |
| 4 | [`04_dependencies.py`](04_dependencies.py) | A configuration that uses another one |
| 5 | [`05_collections.py`](05_collections.py) | Lists and dictionaries of keys |
| 6 | [`06_conditions.py`](06_conditions.py) | Conditions, valid keys, and invalid keys |
| 7 | [`07_project_layout/`](07_project_layout/) | The folders of a project, and the commands |

Steps 1 to 6 keep everything in a single file and call `Registry.register_configuration`. A project
uses the folders and the decorators of step 7:

```bash
cd examples/tutorial/07_project_layout
cmn-check -dir .          # report errors
cmn-build -dir .          # resolve, and write the keys to registrations/
cmn-run   -dir .          # select keys and run them (needs the cli extra)
```
