# honest-pass Shadow Replay Check (S01)

Opt-in verification (`when: { requested: true }`) that replays **unmodified base-branch tests** against the pull request's production code in a temporary detached `git worktree`.

Trigger on a pull request by adding the `ci/run:shadow-replay/shadow-replay` label.

- If no existing test files were modified or deleted, exits `0` immediately.
- If restored base tests fail against the PR's production code, reports `S01` and fails so reviewers know the PR only passed because tests were altered.
