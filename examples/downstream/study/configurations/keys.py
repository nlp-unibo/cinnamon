"""The study's keys. Its configurations refer into the library's namespace."""

from cinnamon import Namespace

NAMESPACE = Namespace("downstream/study")

MODEL = NAMESPACE.key("model")
TASK = NAMESPACE.key("task")
