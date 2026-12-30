"""
Registrations for the worked project.

`Registry.build` finds every `configurations/` package under the directory it is
given, and executes the modules inside. Nothing else about the layout matters:
`components/` is a convention, not a requirement.
"""

from cinnamon import Configuration, Namespace, Param, RegistrationKey, register_class

NAMESPACE = Namespace("tutorial/summarisation")
STRATEGY = NAMESPACE.key("strategy", "truncate")
SUMMARISER = NAMESPACE.key("summariser")


@register_class(key=STRATEGY, component="components.summariser.Truncator")
class TruncatorConfig(Configuration):
    sentences: int = Param(1, ge=1, variants=[2], description="How many to keep")


@register_class(
    key=SUMMARISER, component="components.summariser.Summariser", run_method="run"
)
class SummariserConfig(Configuration):
    strategy: RegistrationKey = Param(
        STRATEGY, description="How to shorten the document"
    )
    document: str = Param(
        "cinnamon separates logic from configuration. Components carry the weight. "
        "Configurations describe it. That split is what makes sweeps cheap.",
        description="Text to summarise",
    )
