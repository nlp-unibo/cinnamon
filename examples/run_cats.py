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
