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
