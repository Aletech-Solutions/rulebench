"""Tests for rulebench: loading, scanning, verdicts, and the CLI."""

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from rulebench.loader import RuleLoadError, load_rules  # noqa: E402
from rulebench.report import file_rate, rate, render_json, render_text, verdict  # noqa: E402
from rulebench.scanner import scan  # noqa: E402

RULES_DIR = REPO_ROOT / "tests" / "_fixtures" / "rules"
CORPUS = REPO_ROOT / "tests" / "_fixtures" / "corpus"


def test_load_rules_finds_all_fixtures():
    rules = load_rules(RULES_DIR)
    assert set(rules) == {"R-001", "R-002", "R-003"}


def test_load_rules_rejects_missing_dir(tmp_path):
    with pytest.raises(RuleLoadError, match="not a directory"):
        load_rules(tmp_path / "nope")


def test_load_rules_rejects_empty_dir(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(RuleLoadError, match="no rule modules"):
        load_rules(tmp_path / "empty")


def test_load_rules_rejects_module_without_check(tmp_path):
    d = tmp_path / "rules"
    d.mkdir()
    (d / "bad.py").write_text("X = 1\n")
    with pytest.raises(RuleLoadError, match="no callable"):
        load_rules(d)


def test_scan_counts_findings():
    report = scan(CORPUS, load_rules(RULES_DIR))
    assert report.files_scanned == 4
    # fixture corpus: 1 bare except, 1 mutable default, 3 prints
    assert report.results["R-001"].count == 1
    assert report.results["R-002"].count == 1
    assert report.results["R-003"].count == 3


def test_scan_parses_each_file_once():
    """The performance contract: one parse shared by every rule."""
    report = scan(CORPUS, load_rules(RULES_DIR))
    total_files_touched = sum(r.files_scanned for r in report.results.values())
    assert total_files_touched == report.files_scanned * 3


def test_file_rate_is_capped_at_one():
    report = scan(CORPUS, load_rules(RULES_DIR))
    for result in report.results.values():
        assert 0.0 <= file_rate(result, report) <= 1.0


def test_verdict_flags_noisy_rules():
    report = scan(CORPUS, load_rules(RULES_DIR))
    text = verdict(report)
    assert "scanned" in text
    # R-003 fires on 3 of 4 fixture files -> noise band
    assert "R-003" in text


def test_render_text_has_table():
    report = scan(CORPUS, load_rules(RULES_DIR))
    out = render_text(report)
    assert "FINDINGS" in out and "FILE%" in out


def test_render_json_is_valid_and_complete():
    report = scan(CORPUS, load_rules(RULES_DIR))
    payload = json.loads(render_json(report))
    assert payload["files_scanned"] == 4
    assert set(payload["rules"]) == {"R-001", "R-002", "R-003"}
    assert all("band" in r for r in payload["rules"].values())


def test_scan_records_parse_errors(tmp_path):
    (tmp_path / "broken.py").write_text("def f(:\n")
    report = scan(tmp_path, load_rules(RULES_DIR))
    assert len(report.parse_errors) == 1
    assert "broken.py" in report.parse_errors[0]


def test_scan_rejects_missing_root(tmp_path):
    with pytest.raises(NotADirectoryError):
        scan(tmp_path / "nope", load_rules(RULES_DIR))


def test_cli_scan(capsys):
    from rulebench.cli import main

    code = main(["scan", str(CORPUS), "--rules", str(RULES_DIR)])
    assert code == 0
    assert "R-001" in capsys.readouterr().out


def test_cli_scan_json(capsys):
    from rulebench.cli import main

    code = main(["scan", str(CORPUS), "--rules", str(RULES_DIR), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total_findings"] == 5


def test_cli_max_rate_fails_noisy_rule(capsys):
    from rulebench.cli import main

    code = main(["scan", str(CORPUS), "--rules", str(RULES_DIR), "--max-rate", "0.1"])
    assert code == 1
    assert "exceed" in capsys.readouterr().err


def test_cli_max_rate_passes_when_within_budget(capsys):
    from rulebench.cli import main

    code = main(["scan", str(CORPUS), "--rules", str(RULES_DIR), "--max-rate", "0.9"])
    assert code == 0
    assert "within" in capsys.readouterr().out


def test_cli_compare(capsys):
    from rulebench.cli import main

    code = main(["compare", str(RULES_DIR), str(RULES_DIR), "--path", str(CORPUS)])
    assert code == 0
    out = capsys.readouterr().out
    assert "delta: +0 findings" in out


def test_cli_compare_detects_removed_rules(tmp_path, capsys):
    from rulebench.cli import main

    narrow = tmp_path / "narrow"
    narrow.mkdir()
    (narrow / "_violation.py").write_text((RULES_DIR / "_violation.py").read_text())
    (narrow / "r1.py").write_text((RULES_DIR / "r001_bare_except.py").read_text())

    code = main(["compare", str(RULES_DIR), str(narrow), "--path", str(CORPUS)])
    assert code == 0
    out = capsys.readouterr().out
    assert "removed in new" in out
