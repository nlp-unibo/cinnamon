"""Run the study against the library, as a downstream project's entry point does.

python examples/downstream/run.py
"""

import sys
from pathlib import Path

from cinnamon import Registry, setup

root = Path(__file__).resolve().parent
# Both projects import as ``downstream.*``, as if installed.
sys.path.insert(0, str(root.parent))


@setup(directory=root / "study", external_directories=[root / "library"])
def main() -> None:
    print(Registry.instantiate(name="task", namespace="downstream/study").run())
