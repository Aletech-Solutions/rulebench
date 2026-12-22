"""Scan a corpus of Python files with a set of rules and count findings."""

from __future__ import annotations

import ast
import asyncio
import inspect
import time
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".tox",
             "build", "dist", ".mypy_cache", ".pytest_cache"}


@dataclass
class Finding:
    rule_id: str
    path: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"[{self.rule_id}] {self.path}:{self.line}: {self.message}"


@dataclass
class RuleResult:
    rule_id: str
    name: str
    findings: list[Finding] = field(default_factory=list)
    files_scanned: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.findings)

    @property
    def files_affected(self) -> int:
        return len({f.path for f in self.findings})


@dataclass
class ScanReport:
    root: str
    files_scanned: int = 0
    lines_scanned: int = 0
    elapsed_seconds: float = 0.0
    parse_errors: list[str] = field(default_factory=list)
    results: dict[str, RuleResult] = field(default_factory=dict)

    @property
    def total_findings(self) -> int:
        return sum(r.count for r in self.results.values())


def iter_python_files(root: Path):
    for p in sorted(root.rglob("*.py")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        yield p


def scan(root: str | Path, rules: dict, *, limit_files: int | None = None) -> ScanReport:
    """Run every rule over every Python file under `root`.

    Each file is parsed ONCE and shared across all rules — that is the whole
    performance story, and it is why this scales to large repos.
    """
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(f"not a directory: {root}")

    report = ScanReport(root=str(root))
    started = time.perf_counter()

    results = {rid: RuleResult(rule_id=rid, name=getattr(m, "__name__", rid))
               for rid, m in rules.items()}

    count = 0
    for path in iter_python_files(root):
        if limit_files is not None and count >= limit_files:
            break
        count += 1
        report.files_scanned += 1
        rel = str(path.relative_to(root)) if path.is_relative_to(root) else str(path)

        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        report.lines_scanned += source.count("\n") + 1

        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError as e:
            report.parse_errors.append(f"{rel}:{e.lineno}: {e.msg}")
            continue

        for rid, module in rules.items():
            result = results[rid]
            result.files_scanned += 1
            try:
                check_func = module.check
                # Support async check functions by running them in an event loop
                if inspect.iscoroutinefunction(check_func):
                    violations = asyncio.run(check_func(tree, rel))
                else:
                    violations = check_func(tree, rel)
                
                for v in violations:
                    result.findings.append(Finding(
                        rule_id=rid,
                        path=rel,
                        line=getattr(v, "line", 0),
                        message=str(getattr(v, "message", v)),
                    ))
            except Exception as e:
                result.errors.append(f"{rel}: {type(e).__name__}: {e}")

    for rid, result in results.items():
        module = rules[rid]
        doc = (getattr(module, "__doc__", "") or "").strip()
        if doc:
            result.name = doc.splitlines()[0][:48]
        report.results[rid] = result

    report.elapsed_seconds = time.perf_counter() - started
    return report
