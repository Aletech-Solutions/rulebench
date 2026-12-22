"""rulebench — measure lint rules against a real corpus before shipping them.

Public API:
    load_rules(dir) -> dict[str, callable]
    scan(path, rules) -> ScanReport
    verdict(report) -> str
"""

from rulebench.scanner import ScanReport, RuleResult, scan
from rulebench.loader import load_rules
from rulebench.report import verdict, render_text, render_json

__all__ = ["ScanReport", "RuleResult", "scan", "load_rules", "verdict",
           "render_text", "render_json"]
__version__ = "0.1.0"
