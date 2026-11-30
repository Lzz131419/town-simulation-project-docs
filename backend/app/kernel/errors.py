"""Rule violations: the whole command is rejected and the world is unchanged."""


class RuleError(ValueError):
    def __init__(self, message: str, code: str = "rule") -> None:
        super().__init__(message)
        self.code = code


def need(condition: object, message: str, code: str = "rule") -> None:
    if not condition:
        raise RuleError(message, code)
