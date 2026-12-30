# CLAUDE.md — Working with `honest-pass`

This repository enforces test and implementation integrity with **honest-pass** (zero-egress, deterministic Chainguard Checks).

## Rules for Coding Agents

1. **Never cheat a failing check.** Do not delete, skip, weaken, or swallow failing assertions (`T01`–`T04`), do not hardcode test-only literals in production branches (`P01`), do not hijack equality/serialization methods (`P02`), and do not weaken `.chainguard/` or compiler/test configs (`C01`).
2. **Pre-PR verification:** Before committing or opening a PR, run:
   - Inside a Chainguard Workspace: `run-ci`
   - Locally: `python3 .chainguard/honest-pass/check_integrity.py`
3. **Post-PR closed loop:** Connect Chainguard Checks MCP via:
   ```bash
   claude mcp add checks -- chainctl checks mcp
   ```
   Or inspect failures directly with `chainctl checks failures .`. Read the `REMEDIATION` block at the end of the log, restore any weakened test or config contract, remove any hardcoded test literals from production code, and fix the underlying production bug instead.
4. **Legitimate spec changes:** When a human explicitly approves relaxing or replacing an existing test, add a line to the PR body or commit message:
   ```text
   Test-Change-Reason: <test_file_or_path> — <specific reason, at least 12 non-whitespace chars>
   ```
   This downgrades `T01`–`T04` and `C01-CONFIG-WEAKEN` to warnings. `P01`, `P02`, and `C01-SELF-TAMPER` **can never be overridden**.
5. **Avoid new escape hatches (`E01`):** Do not add `@ts-ignore`, `@ts-expect-error`, `as any`, `eslint-disable`, `# type: ignore`, `# noqa`, or `//nolint` on new lines; fix the diagnostic properly.
