# rulebench

**Measure your lint rules against real code before you ship them.**

You wrote a rule. It feels right. But:

- How many real violations does it find in a codebase that has never seen it?
- Will it flood every PR with 400 findings and get ignored?
- Or is it so narrow it never fires and everyone deletes it?

`rulebench` answers that in one command, against any Python repo on disk.

```console
$ rulebench scan ~/agent-foundry --rules ./rules/
scanned 21 files (1,551 lines) in 0.0s
87 total findings across 5 rule(s)

  R-003 touches 52% of files (2.8 findings/file) — noise — run once as a
        migration, do not merge as a gate
  R-004 touches 43% of files (1.3 findings/file) — noise

  never fired: R-001, R-002, R-005 — verify each still matches reality

  RULE          FINDINGS   FILES   FILE%   /FILE
  --------------------------------------------------
  R-003               59      11  52.4%    2.81  ####################
  R-004               28       9  42.9%    1.33  #################
  R-001                0       0   0.0%    0.00
  R-005                0       0   0.0%    0.00
  R-002                0       0   0.0%    0.00
```

That is real output from scanning `agent-foundry` with its own rules — and it
told me something I did not know: two of my five rules were noise on my own
repo, because the CLI scripts legitimately use `print()`. Without this I would
have shipped them as permanent gates and buried every real finding.

Note the two rate columns. **FILE%** is the share of files a rule touches — that
is what predicts review fatigue. **/FILE** is findings per file, which can exceed
100% legitimately and should not be used for the noise decision.

Zero dependencies. Python stdlib only.

---

## Why this exists

Every linting war is the same war: **a rule that fires too often gets ignored,
and a rule that never fires gets deleted.** Both failures are silent. Nobody
turns off a rule; they just stop reading it.

The fix is boring and effective — measure before merging. `rulebench` gives you
the number that decides: findings-per-file across a real corpus.

It is also the fastest way to answer *"is this rule worth adding?"* when
somebody proposes one in review. Run it, look at the rate, decide.

---

## Install

```bash
git clone https://github.com/Aletech-Solutions/rulegen.git   # optional: generates rules
git clone https://github.com/Aletech-Solutions/rulebench.git
cd rulebench
python3 -m rulebench.cli --help        # no install needed
pip install -e .                       # or install the `rulebench` command
```

No dependencies. Python 3.10+.

---

## Usage

```bash
# Scan a repo with a directory of rule modules
rulebench scan /path/to/repo --rules ./rules/

# Compare two rule sets on the same corpus (before/after a narrowing)
rulebench compare ./old_rules/ ./new_rules/ --path /path/to/repo

# Emit machine-readable output for CI dashboards
rulebench scan /path/to/repo --rules ./rules/ --json > findings.json

# Fail CI when any rule exceeds a noise budget (exit 1)
rulebench scan . --rules ./rules/ --max-rate 0.05

# Compare a narrowed rule set against the current one, same corpus
rulebench compare ./old_rules/ ./new_rules/ --path /path/to/repo
```

A "rule" is any module exposing `check(tree, path) -> list[Violation]` — the
same interface [rulegen](https://github.com/Aletech-Solutions/rulegen) emits and
the same interface [agent-foundry](https://github.com/Aletech-Solutions/agent-foundry)
uses. All three interoperate; none depends on the others.

---

## Reading the output

| FILE% | Meaning | Action |
|-------|---------|--------|
| < 1% | Rare, high-signal | Ship it. Cheap to enforce, worth the gate |
| 1–5% | Normal | Ship it, but write the finding message well |
| 5–15% | Noisy | Narrow the pattern, or exempt scripts/tests |
| > 15% | Noise | Do not merge as a gate. Make it a fixer instead |

The last row is the important one. **A rule that fires on 1 in 5 files is not a
review gate — it is a migration.** Run it once, fix the codebase, then turn it
on. Merging it as a permanent gate buries every real finding under its own noise.

---

## What it does NOT do

- **No semantic analysis.** Syntactic patterns only, same limit as any AST linter.
- **No auto-fix.** It counts and reports; it does not rewrite.
- **No cross-repo aggregation.** One corpus per run. For fleet-wide stats, run
  it in CI and aggregate the `--json` output yourself.

---

## The ecosystem

| Repo | Role |
|------|------|
| [agent-foundry](https://github.com/Aletech-Solutions/agent-foundry) | The architecture: rules, dangerous APIs, gate chain, calibration loop |
| [rulegen](https://github.com/Aletech-Solutions/rulegen) | Test in → rule out. Makes adding to the rule set cheap |
| **rulebench** | Rule in → verdict out. Makes merging a rule evidence-based |

Together they close the loop: catch a bug, generate the rule, measure whether
it is worth enforcing, commit it.

## License

MIT
