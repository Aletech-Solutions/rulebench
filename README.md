# rulebench

**Measure your lint rules against real code before you ship them.**

You wrote a rule. It feels right. But:

- How many real violations does it find in a codebase that has never seen it?
- Will it flood every PR with 400 findings and get ignored?
- Or is it so narrow it never fires and everyone deletes it?

`rulebench` answers that in one command, against any Python repo on disk.

```console
$ for lib in click httpx anyio cryptography; do
    rulebench scan ~/.local/lib/python3.13/site-packages/$lib --rules ./rules/ --json
  done

LIB              FILES    LINES   FINDINGS   TIME
click               17     11,882          0   0.28s
httpx               23      8,851          8   0.18s
anyio               42     13,992        153   0.26s
cryptography        77     13,581         63   0.25s
TOTAL              159     48,306        224
```

(Findings shown are *after* the R-001 narrowing described below — see the
before/after in `compare` output further down.)

Four real third-party libraries — 159 files, 48,306 lines, each scanned in under
three tenths of a second. The spread is the point: **click trips one rule; anyio trips
two hundred.** Same rules, wildly different verdicts. That difference is exactly
what you need before deciding whether a rule belongs in CI.

Per-rule detail on the two extremes:

```console
$ rulebench scan .../click --rules ./rules/     # before narrowing
  RULE          FINDINGS   FILES   FILE%   /FILE
  R-001                1       1   5.9%    0.06  ##
  (R-002..R-005: zero)

$ rulebench scan .../click --rules ./rules/     # after narrowing
  0 findings — click's only hit was a legitimate `except BaseException`

$ rulebench scan .../anyio --rules ./rules/
  R-001 touches 24% of files — noise — run once as a migration, do not merge
  R-004 touches 17% of files — noise

  RULE          FINDINGS   FILES   FILE%   /FILE
  R-001               49      10  23.8%    1.17  #########   <- before narrowing
  R-004              153       7  16.7%    3.64  ######

$ rulebench scan .../anyio --rules ./rules/     # after narrowing: 153 findings,
                                                # R-001 gone entirely
```

### What the benchmark actually proved

Scanning `anyio` flagged 49 instances of `except BaseException`. My rule's message
said: *"`except BaseException` catches KeyboardInterrupt/SystemExit — be specific."*

That is **wrong**, and the benchmark is what told me. Here is anyio's code at
`_backends/_asyncio.py:804`:

```python
except BaseException as exc:
    if self.cancel_scope.__exit__(type(exc), exc, exc.__traceback__):
        return True
    raise
```

Catching `BaseException` here is not a bug — it is the *point*. anyio must
intercept `KeyboardInterrupt` to tear down cancel scopes before re-raising. The
rule was enforcing a preference, not preventing a bug.

So I narrowed the rule (bare `except:` only; drop the `BaseException` clause) and
measured the change on the same corpus:

```console
$ rulebench compare ./old_rules/ ./new_rules/ --path .../anyio
  old    202 findings      new    153 findings
  delta: -49 findings (-24.3%)

  per-rule change:
    - R-001: 49 -> 0        <- the false positives, gone
    = R-004: 153 -> 153     <- untouched, as it should be
```

And on `click`, whose single finding was also a legitimate `except BaseException`
(`_compat.py:549`, resetting ANSI state before re-raising), the narrowed rule
correctly reports zero. **False positives eliminated without touching any other
rule — and I only knew that because I measured.**

Without the benchmark I would have shipped a rule firing 49 times on a
well-written async library, and trained everyone to ignore it.

Note the two rate columns. **FILE%** is the share of files a rule touches — that
is what predicts review fatigue. **/FILE** is findings per file, which can exceed
100% legitimately and must not drive the noise decision.

Zero dependencies. Python stdlib only.

---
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
