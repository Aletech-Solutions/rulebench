class Violation:
    __slots__ = ("rule_id", "path", "line", "message")

    def __init__(self, rule_id, path, line, message):
        self.rule_id = rule_id
        self.path = path
        self.line = line
        self.message = message

    def __str__(self):
        return f"[{self.rule_id}] {self.path}:{self.line}: {self.message}"
