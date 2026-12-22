"""Rule R-001: no bare except."""
import ast

RULE_ID = "R-001"


def check(tree, path="<string>"):
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.ExceptHandler) and n.type is None:
            out.append(__import__("_violation", fromlist=["Violation"]).Violation(
                RULE_ID, path, n.lineno, "bare except"))
    return out
