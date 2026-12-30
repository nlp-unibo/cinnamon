"""
2. Binding a configuration to a component, and building it.

    python examples/tutorial/02_registration.py

A component is an ordinary class -- no base class, no decorator. cinnamon needs
only its *import path*, as a string, which it resolves when you ask for an
instance and not before. That is what keeps a build independent of how heavy
your components are: nothing imports torch to look at a registry.
"""

from cinnamon.configuration import Configuration, Param
from cinnamon.registry import RegistrationKey, Registry


class Tokenizer:
    """A component: it does the work, and it is a plain class."""

    def __init__(self, lowercase: bool, separator: str):
        self.lowercase = lowercase
        self.separator = separator

    def tokenize(self, text: str) -> list[str]:
        return (text.lower() if self.lowercase else text).split(self.separator)


class TokenizerConfig(Configuration):
    lowercase: bool = Param(True, description="Fold text to lower case first")
    separator: str = Param(" ", description="Token separator")


def main() -> None:
    Registry.initialize()

    Registry.register_configuration(
        config=TokenizerConfig(),
        name="tokenizer",
        namespace="tutorial",
        component=f"{__name__}.Tokenizer",
    )

    valid_keys, invalid_keys = Registry.dag_resolution()
    print(f"valid: {len(valid_keys)}   invalid: {len(invalid_keys)}")

    key = RegistrationKey(name="tokenizer", namespace="tutorial")
    print("key:  ", key)

    tokenizer = Registry.from_key(key)
    print("built:", type(tokenizer).__name__)
    print("work: ", tokenizer.tokenize("The Quick Brown Fox"))

    config = Registry.retrieve_configuration(registration_key=key)
    print("config:", config.values)


if __name__ == "__main__":
    main()
