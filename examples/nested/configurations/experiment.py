from cinnamon import Configuration, Param, RegistrationKey, register_class

from .trainer import TRAINER


@register_class(
    name="experiment",
    namespace="nested",
    component="nested.components.Experiment",
    build_dependencies=True,
)
class ExperimentConfig(Configuration):
    trainer: RegistrationKey = Param(TRAINER)
    seed: int = Param(1, variants=[2])
