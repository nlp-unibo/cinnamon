from cinnamon import Configuration, Param, RegistrationKey, register_class

TRAINER = RegistrationKey("trainer", namespace="nested")


@register_class(
    key=TRAINER,
    component="nested.components.Trainer",
    build_dependencies=True,
)
class TrainerConfig(Configuration):
    model: RegistrationKey = Param(
        RegistrationKey("model", namespace="vision"),
    )
    learning_rate: float = Param(0.01, variants=[0.001])
