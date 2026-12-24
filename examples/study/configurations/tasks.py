from cinnamon import Configuration, Param, RegistrationKey, register_class


@register_class(
    name="task",
    namespace="study",
    component="showcase.components.Task",
    build_dependencies=True,
    run_method="run",
)
class TaskConfig(Configuration):
    loader: RegistrationKey = Param(RegistrationKey("loader", namespace="showcase"))
    model: RegistrationKey = Param(RegistrationKey("model", namespace="showcase"))
    epochs: int = Param(5, ge=1, description="Training epochs")
