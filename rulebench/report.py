"""Render scan results, and turn counts into a verdict a human can act on."""

from __future__ import annotations

import json

from rulebench.scanner import ScanReport

# Noise bands. A rule firing on more than 15% of files is a migration, not a gate.
BANDS = [
    (0.01, "high-signal — ship it"),
    (0.05, "normal — ship with a good message"),
    (0.15, "noisy — narrow it or exempt scripts/"),
    (9.99, "NOISE — run once as a migration, do not merge as a gate"),
]


def rate(result, report: ScanReport) -> float:
    """Findings per file scanned by this rule (can exceed 1 — a file may hold many)."""
    if not result.files_scanned:
        return 0.0
    return result.count / result.files_scanned


def file_rate(result, report: ScanReport) -> float:
    """Share of scanned files containing at least one finding (capped at 100%).

    This is the number that predicts review fatigue: a rule that touches 1 in 5
    *files* buries real findings, regardless of how many hits sit in each.
    """
    if not result.files_scanned:
        return 0.0
    return min(result.files_affected / result.files_scanned, 1.0)


def band_for(r: float) -> str:
    for threshold, label in BANDS:
        if r < threshold:
            return label
    return BANDS[-1][1]


def verdict(report: ScanReport) -> str:
    """One-paragraph assessment of the rule set against this corpus."""
    if not report.results:
        return "no rules were run"

    lines = [f"scanned {report.files_scanned:,} files "
             f"({report.lines_scanned:,} lines) in {report.elapsed_seconds:.1f}s",
             f"{report.total_findings:,} total findings across "
             f"{len(report.results)} rule(s)"]

    noisy = []
    dead = []
    for rid, result in sorted(report.results.items()):
        fr = file_rate(result, report)
        if fr >= 0.15:
            noisy.append((rid, fr, rate(result, report)))
        elif result.count == 0:
            dead.append(rid)

    if noisy:
        lines.append("")
        for rid, fr, per_file in noisy:
            lines.append(f"  {rid} touches {fr:.0%} of files "
                         f"({per_file:.1f} findings/file) — {band_for(fr).lower()}")
    if dead:
        lines.append("")
        lines.append(f"  never fired: {', '.join(dead)} — verify each still matches reality")
    if report.parse_errors:
        lines.append("")
        lines.append(f"  {len(report.parse_errors)} file(s) failed to parse and were skipped")

    return "\n".join(lines)


def render_text(report: ScanReport, *, show_findings: int = 0) -> str:
    out = [verdict(report), "",
           f"  {'RULE':<12} {'FINDINGS':>9} {'FILES':>7} {'FILE%':>7} {'/FILE':>7}"]
    out.append("  " + "-" * 50)
    for rid, result in sorted(report.results.items(), key=lambda kv: -file_rate(kv[1], report)):
        fr = file_rate(result, report)
        pf = rate(result, report)
        bar = "#" * min(int(fr * 40), 30)
        out.append(f"  {rid:<12} {result.count:>9,} {result.files_affected:>7,} "
                   f"{fr:>6.1%} {pf:>7.2f}  {bar}")
        for err in result.errors[:3]:
            out.append(f"      error: {err}")

    if show_findings:
        out.append("")
        out.append("  SAMPLE FINDINGS")
        for rid, result in sorted(report.results.items()):
            for f in result.findings[:show_findings]:
                out.append(f"    {f}")
    return "\n".join(out)


def render_json(report: ScanReport) -> str:
    payload = {
        "root": report.root,
        "files_scanned": report.files_scanned,
        "lines_scanned": report.lines_scanned,
        "elapsed_seconds": round(report.elapsed_seconds, 3),
        "total_findings": report.total_findings,
        "parse_errors": report.parse_errors[:50],
        "rules": {
            rid: {
                "name": result.name,
                "findings": result.count,
                "files_affected": result.files_affected,
                "file_rate": round(file_rate(result, report), 4),
                "findings_per_file": round(rate(result, report), 4),
                "band": band_for(file_rate(result, report)),
                "errors": result.errors[:10],
            }
            for rid, result in sorted(report.results.items())
        },
    }
    return json.dumps(payload, indent=2)
