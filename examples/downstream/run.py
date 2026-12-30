"""Run the study against the library, as a downstream project's entry point does.

python examples/downstream/run.py
"""

import sys
from pathlib import Path

from cinnamon import Registry


def main() -> None:
    root = Path(__file__).resolve().parent
    # Both projects import as ``downstream.*``, as if installed.
    sys.path.insert(0, str(root.parent))

    from downstream.study.configurations.keys import TASK

    _, invalid = Registry.build(
        directory=root / "study", external_directories=[root / "library"]
    )
    if invalid:
        raise SystemExit(f"invalid registrations: {sorted(map(str, invalid))}")
    print(Registry.from_key(TASK).run())


if __name__ == "__main__":
    main()
