"""Rule R-003: no print."""
import ast

RULE_ID = "R-003"


def check(tree, path="<string>"):
    from _violation import Violation
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "print":
            out.append(Violation(RULE_ID, path, n.lineno, "print in src"))
    return out
