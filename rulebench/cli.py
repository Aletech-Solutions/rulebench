#!/usr/bin/env python3
"""rulebench CLI — measure rules against a real corpus.

Usage:
    rulebench scan <repo> --rules <dir> [--json] [--max-rate R] [-n N]
    rulebench compare <old_rules> <new_rules> --path <repo>
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rulebench.loader import RuleLoadError, load_rules
from rulebench.report import file_rate, rate, render_json, render_text, verdict
from rulebench.scanner import scan


def cmd_scan(args: argparse.Namespace) -> int:
    try:
        rules = load_rules(args.rules)
    except RuleLoadError as e:
        print(f"error loading rules: {e}", file=sys.stderr)
        return 2

    report = scan(args.path, rules, limit_files=args.limit)

    if args.json:
        print(render_json(report))
    else:
        print(render_text(report, show_findings=args.show))

    if args.max_rate is not None:
        # The budget applies to FILE rate — the share of files a rule touches.
        # Findings-per-file can exceed 100% legitimately and is not the fatigue signal.
        exceeded = [(rid, file_rate(r, report)) for rid, r in report.results.items()
                    if file_rate(r, report) > args.max_rate]
        if exceeded:
            print(f"\nFAIL: {len(exceeded)} rule(s) exceed the {args.max_rate:.0%} "
                  "file-rate budget:", file=sys.stderr)
            for rid, r in sorted(exceeded, key=lambda kv: -kv[1]):
                print(f"  {rid}: {r:.1%} of files", file=sys.stderr)
            return 1
        print(f"\nOK: all rules within the {args.max_rate:.0%} budget")

    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    try:
        old = load_rules(args.old_rules)
        new = load_rules(args.new_rules)
    except RuleLoadError as e:
        print(f"error loading rules: {e}", file=sys.stderr)
        return 2

    old_report = scan(args.path, old)
    new_report = scan(args.path, new)

    print(f"corpus: {old_report.files_scanned:,} files "
          f"({old_report.lines_scanned:,} lines)\n")
    print(f"  {'RULE SET':<28} {'FINDINGS':>9} {'RULES':>7}")
    print("  " + "-" * 48)
    print(f"  {'old (' + args.old_rules + ')':<28} {old_report.total_findings:>9,} "
          f"{len(old):>7}")
    print(f"  {'new (' + args.new_rules + ')':<28} {new_report.total_findings:>9,} "
          f"{len(new):>7}")

    delta = new_report.total_findings - old_report.total_findings
    pct = (100.0 * delta / old_report.total_findings) if old_report.total_findings else 0.0
    print(f"\n  delta: {delta:+,} findings ({pct:+.1f}%)")

    only_old = set(old) - set(new)
    only_new = set(new) - set(old)
    if only_old:
        print(f"  removed in new: {', '.join(sorted(only_old))}")
    if only_new:
        print(f"  added in new:   {', '.join(sorted(only_new))}")

    shared = set(old) & set(new)
    if shared:
        print("\n  per-rule change:")
        for rid in sorted(shared):
            o, n = old_report.results[rid].count, new_report.results[rid].count
            mark = "=" if o == n else ("-" if n < o else "+")
            print(f"    {mark} {rid}: {o:,} -> {n:,}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rulebench", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("scan", help="measure rules against a corpus")
    p1.add_argument("path", help="repository or directory to scan")
    p1.add_argument("--rules", required=True, help="directory of rule modules")
    p1.add_argument("--json", action="store_true", help="machine-readable output")
    p1.add_argument("--max-rate", type=float, help="fail if any rule exceeds this rate")
    p1.add_argument("-n", "--limit", type=int, help="scan at most N files")
    p1.add_argument("--show", type=int, default=0, metavar="N",
                    help="print up to N sample findings per rule")
    p1.set_defaults(func=cmd_scan)

    p2 = sub.add_parser("compare", help="compare two rule sets on one corpus")
    p2.add_argument("old_rules")
    p2.add_argument("new_rules")
    p2.add_argument("--path", required=True, help="repository to scan")
    p2.set_defaults(func=cmd_compare)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
