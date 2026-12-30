from cinnamon import Configuration, Param, RegistrationKey, register_class


@register_class(
    name="training",
    namespace="leaves",
    component="vision.components.Training",
    build_dependencies=True,
    run_method="run",
)
class TrainingConfig(Configuration):
    images: str = Param("leaves")
    model: RegistrationKey = Param(RegistrationKey("model", namespace="vision"))
