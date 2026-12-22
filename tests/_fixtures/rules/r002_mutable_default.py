"""Rule R-002: no mutable defaults."""
import ast

RULE_ID = "R-002"


def check(tree, path="<string>"):
    from _violation import Violation
    out = []
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in [*n.args.defaults, *[x for x in n.args.kw_defaults if x]]:
                if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                    out.append(Violation(RULE_ID, path, getattr(d, "lineno", n.lineno),
                                         "mutable default"))
    return out
