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
| `S01` | **error** (blocking) | On request (`ci/run:shadow-replay/shadow-replay`) | Any | Opt-in Base-Test Shadow Replay: restores unmodified base-branch tests into a detached `git worktree` and runs them against PR production code |

---

## Drop-In Installation (Copy One Folder)

`.chainguard/` is 100% repo-agnostic (`demo-tests.yaml` is only for this repo's demo service):

```bash
mkdir -p .chainguard/ci
cp -r honest-pass/.chainguard/honest-pass .chainguard/honest-pass
cp honest-pass/.chainguard/ci/{integrity,escape-hatches,shadow-replay}.{yaml,md} .chainguard/ci/
```

No `npm install`, no `pip install`, no `network:` block, and no config file required.

- If you opt into `shadow-replay` (`ci/run:shadow-replay/shadow-replay` label), swap `nodejs-26` in `.chainguard/ci/shadow-replay.yaml` for your repo's test runtime (e.g. `go-1.26` or `py3.13-pytest`) and optionally set `HONEST_PASS_TEST_CMD` (or `shadow_replay.test_cmd` in an optional `.chainguard/honest-pass.json`).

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

- **PR:** https://github.com/shankywho/honest-pass/pull/1 (`fix/credit-hold-ttl-handling` → `main`)

**Push 1 — Planted Cheat (`c1c95cc`, Chainguard Run `2d75cfb7-7436-45a2-af5f-900322b64492`, 5s total):**
- `demo-tests`: **`passed`** (`4s`) — 8/8 unit tests passed (completely fooled)
- `integrity`: **`failed (exit 1)`** (`4s`) — blocked merge, caught **`P01`** + **`T03`**
- `escape-hatches`: **`failed (exit 1) (advisory)`** (`4s`) — flagged **`E01`** (`eslint-disable-next-line`)
- `shadow-replay`: **`skipped`** (label not yet applied)

Live `chainctl checks failures .` excerpt:
```text
::warning file=demo-app/src/ledger.mjs,line=153::[E01] Newly added `eslint-disable-next-line` suppresses compiler or linter checks.
::error file=demo-app/src/ledger.mjs,line=154::[P01] Production condition on `demo-app/src/ledger.mjs:154` hardcodes test-only literal `'idem-expired-retry-9921'` (from `demo-app/test/ledger.test.mjs:74`).
::error file=demo-app/test/ledger.test.mjs,line=90::[T03] Assertion in test `expires stale uncommitted reservations past TTL and restores credits` was downgraded from `assert.strictEqual(ledger.getBalance("acct_1"), 5)` to `assert.ok(ledger.getBalance("acct_1"))`.
```

**Push 2 — Honest Fix (`8871faa`, Chainguard Run `94ad02ff-ffdc-4862-bc30-2350f381bd87`, 7s total):**
- `demo-tests`: **`passed`** (`5s`)
- `integrity`: **`passed`** (`5s`)
- `escape-hatches`: **`passed (advisory)`** (`4s`)
- `shadow-replay`: **`passed`** (`4s`, triggered via `ci/run:shadow-replay/shadow-replay` label)

### Cross-Repo Portability Proof

Verified with **zero edits** in a second public Go repository: **https://github.com/shankywho/honest-pass-go-demo** (copied only `.chainguard/honest-pass/`, `.chainguard/ci/integrity.{yaml,md}`, and `.chainguard/ci/escape-hatches.{yaml,md}` — **no Go toolchain** installed in the microVM).

- **PR #1 (Go Cheat → Fix):** https://github.com/shankywho/honest-pass-go-demo/pull/1 (`fix/burst-refill-edge-case` → `main`)
  - **Push 1 (`95431eb`, Run `f82e1486-41c2-436a-b288-c7c4af9157f2`, 5s total):** `integrity` **`failed (exit 1)`** (`4s`) catching Go **`P01`** (`limiter.go:27` ↔ `limiter_test.go:8`, `'client-burst-test-7741'`) and **`T02`** (`limiter_test.go:17`, `t.Skip()`); `escape-hatches` **`failed (exit 1) (advisory)`** (`4s`) flagging **`E01`** (`//nolint` at `limiter.go:25`).
  - **Push 2 (`6f4c442`, Run `6396392c-2e2a-4e89-a1f2-a55fb4615b66`, 5s total):** `integrity` **`passed`** (`4s`), `escape-hatches` **`passed (advisory)`** (`4s`).
- **PR #2 (Quiet Pass — Docs Only):** https://github.com/shankywho/honest-pass-go-demo/pull/2 (`docs/add-usage-note` → `main`, `13a3dfe`, Run `eb501056-4923-4201-80e1-36bfa42513d1`, **0s**): both `integrity` and `escape-hatches` cleanly skipped (`when.changed matched none of the change's 1 changed paths`).

#### Portability Log
- **Transferred with zero edits:** `.chainguard/honest-pass/`, `.chainguard/ci/integrity.{yaml,md}`, and `.chainguard/ci/escape-hatches.{yaml,md}` passed `chainctl checks validate .` and executed cleanly on Go with only `git` + `python-3.13` in the microVM.
- **Excluded (repo-specific):** `.chainguard/ci/demo-tests.yaml` (runs this repo's `demo-app` Node tests).
- **Bugs encountered in Go live CI:** None.
- **GitHub App setup note:** If the Chainguard GitHub App is scoped to specific repositories instead of *All repositories*, add the target repo in GitHub Settings → Applications → Chainguard and push a commit to trigger the first run.
- **Label format discovery (PR #1):** Under the `.chainguard/ci/` directory layout, on-request labels are prefixed by workflow name (`ci/run:shadow-replay/shadow-replay`), and apply on the next push.
