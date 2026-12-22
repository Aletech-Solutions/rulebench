"""Load rule modules from a directory.

A rule module must expose `check(tree, path) -> list` where each item has
.rule_id, .path, .line and .message attributes (or stringifies to something
useful). This is the same interface rulegen emits and agent-foundry uses, so
the three tools interoperate without sharing code.
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path


class RuleLoadError(Exception):
    pass


def load_rules(rules_dir: str | Path) -> dict[str, object]:
    """Import every rule module in `rules_dir`. Returns {rule_id: module}."""
    rules_dir = Path(rules_dir).resolve()
    if not rules_dir.is_dir():
        raise RuleLoadError(f"not a directory: {rules_dir}")

    # Rules routinely import siblings — `from environment.rules import Violation`,
    # or a shared `_violation` module next to them. Add the rules dir, its parent,
    # and every ancestor up to the filesystem root so those imports resolve
    # regardless of how the rule directory was laid out.
    extra = []
    node = rules_dir
    while True:
        extra.append(str(node))
        parent = node.parent
        if parent == node:
            break
        node = parent
    for candidate in reversed(extra):
        if candidate not in sys.path:
            sys.path.insert(0, candidate)

    loaded: dict[str, object] = {}
    for path in sorted(rules_dir.glob("*.py")):
        if path.stem.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"rulebench_rule_{path.stem}", path)
        if spec is None or spec.loader is None:
            raise RuleLoadError(f"cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except Exception as e:
            raise RuleLoadError(f"{path.name}: {type(e).__name__}: {e}") from e

        check = getattr(module, "check", None)
        if not callable(check):
            raise RuleLoadError(f"{path.name}: no callable `check(tree, path)`")

        rule_id = getattr(module, "RULE_ID", None) or f"{path.stem}"
        if rule_id in loaded:
            raise RuleLoadError(f"duplicate rule id {rule_id} ({path.name})")
        loaded[rule_id] = module

    if not loaded:
        raise RuleLoadError(f"no rule modules found in {rules_dir}")
    return loaded


def rule_name(module: object) -> str:
    """Human label for a rule: its docstring's first line, else the module name."""
    doc = (getattr(module, "__doc__", "") or "").strip()
    if doc:
        return doc.splitlines()[0][:48]
    return getattr(module, "__name__", "?")
