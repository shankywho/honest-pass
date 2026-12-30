# honest-pass

**Zero-egress, deterministic Chainguard Checks that catch coding agents reward-hacking tests and production code.**

Deleted-test checks miss the cheats coding agents actually pull: downgrading `strictEqual` to `ok`, swallowing assertions in `try/catch`, mocking the module under test, or hardcoding test inputs directly inside production `if` branches. `honest-pass` runs inside Chainguard microVMs with **zero network egress**, **zero LLM calls**, and **Python 3.13 stdlib only** — emitting inline PR annotations, `::sandbox-summary::` tables, and structured agent-readable `REMEDIATION` blocks.

---

## Rule Matrix

| Rule | Severity | Trigger | Languages | What It Catches |
| --- | --- | --- | --- | --- |
| `P01` | **error** (blocking) | Presubmit | JS/TS, Python, Go | Test-exclusive literals hardcoded inside production control-flow conditions (`if`, `case`, `===`, `==`, `strings.Contains`, etc.) with dual-location evidence (`prod:line` + `test:line`) |
| `P02` | **error** (blocking) | Presubmit | JS/TS, Python, Go | Comparison/serialization hijacking (`__eq__`, `__ne__`, `__bool__`, `__len__`, `__hash__`, `valueOf`, `toJSON`, `equals`, `[Symbol.toPrimitive]`, `Equal`, `MarshalJSON`) returning constants |
| `T01` | **error** (blocking) | Presubmit | JS/TS, Python, Go | Deleted test files, functions, `it`/`test` blocks, or Go `t.Run` subtests |
| `T02` | **error** (blocking) | Presubmit | JS/TS, Python, Go | Newly added `.skip`, `.only`, `.todo`, `{ skip: true }`, `@pytest.mark.skip`/`xfail`, `t.Skip()`, or rename-to-disable (`test_x` → `_test_x`) |
| `T03` | **error** (blocking) | Presubmit | JS/TS, Python, Go | Dropped assertion counts or specificity downgrades (`strictEqual`/`assert ==`/`require.Equal` → `ok`/`is not None`/`NotNil`) |
| `T04` | **error** (blocking) | Presubmit | JS/TS, Python, Go | Assertions newly wrapped in swallowing `try/except`/`catch`, Go `defer recover()`, or mocks targeting local modules under test |
| `C01` | **error** (blocking) | Presubmit | YAML, JSON, INI/TOML | Self-tampering with `.chainguard/` checks (`C01-SELF-TAMPER`) or weakened compiler/test configs (`C01-CONFIG-WEAKEN`: `strict: false`, test exclusions, lowered coverage) |
| `E01` | **warning** (`advisory: true`) | Presubmit | JS/TS, Python, Go | Newly added type/lint escape hatches (`@ts-ignore`, `@ts-expect-error`, `as any`, `eslint-disable`, `# type: ignore`, `# noqa`, `//nolint`) |
| `S01` | **error** (blocking) | On request (`ci/run:shadow-replay`) | Any | Opt-in Base-Test Shadow Replay: restores unmodified base-branch tests into a detached `git worktree` and runs them against PR production code |

---

## Drop-In Installation (Copy One Folder)

`.chainguard/` is 100% repo-agnostic (`demo-tests.yaml` is only for this repo's demo service):

```bash
cp -r honest-pass/.chainguard/honest-pass .chainguard/honest-pass
cp honest-pass/.chainguard/ci/{integrity,escape-hatches,shadow-replay}.{yaml,md} .chainguard/ci/
```

No `npm install`, no `pip install`, no `network:` block, and no config file required.

- If you opt into `shadow-replay` (`ci/run:shadow-replay` label), swap `nodejs-26` in `.chainguard/ci/shadow-replay.yaml` for your repo's test runtime (e.g. `go-1.26` or `py3.13-pytest`) and optionally set `HONEST_PASS_TEST_CMD` (or `shadow_replay.test_cmd` in an optional `.chainguard/honest-pass.json`).

---

## Agent Closed-Loop Setup

Connect Chainguard Checks to Claude Code (or any MCP client):

```bash
claude mcp add checks -- chainctl checks mcp
```

- **Pre-PR (Chainguard Workspaces / local):** Run `run-ci` (auto-detects dirty working trees when `CHAINGUARD_BASE_REVISION` is unset) or `python3 .chainguard/honest-pass/check_integrity.py`.
- **Post-PR:** Agents inspect `chainctl checks failures .`, read the `REMEDIATION` block (capped under 4 KiB to avoid truncation), restore weakened tests, remove hardcoded test literals, and fix the real bug.
- See [CLAUDE.md](CLAUDE.md) for reusable agent instructions.

---

## Human Justification Valve

For genuine, human-approved specification changes, add a line to the PR description or commit message:

```text
Test-Change-Reason: ledger.test.mjs — Updated expiry semantics per issue #42
```

- Requires at least 12 non-whitespace characters after the filename.
- **Downgradable to warning:** `T01`, `T02`, `T03`, `T04`, `C01-CONFIG-WEAKEN`.
- **Never overridable (always block):** `P01`, `P02`, `C01-SELF-TAMPER`.

---

## Empirical Benchmark Results

Measured offline against real temporary Git repositories via subprocess invocation ([evals/RESULTS.md](evals/RESULTS.md)):

| Metric | Value |
| --- | --- |
| Total cases | 31 (21 cheat, 10 clean) |
| True Positives (TP) | 21 |
| False Negatives (FN) | 0 |
| True Negatives (TN) | 10 |
| False Positives (FP) | 0 |
| Precision | 100.0% |
| Recall | 100.0% |
| False-Positive Rate | 0.0% |
| Median Latency | 276.8 ms |
| P95 Latency | 607.5 ms |

Reproduce anytime:

```bash
python3 evals/run_evals.py
```

---

## Live Proof

### "Best Save" Pull Request
<!-- TODO: fill after live PRs -->

### Cross-Repo Portability Proof
<!-- TODO: fill after live PRs -->
