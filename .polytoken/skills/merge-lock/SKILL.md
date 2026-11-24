---
description: Use before any supported local integration into main, to inspect or test the local merge lock, or to recover an interrupted integration. The lock coordinates local work but does not grant merge approval.
---

# Integrate locally with the merge lock

Read `justfile` first. The supported interface is:

- `just merge-lock-status` — inspect mutex and persistent interrupted-attempt marker.
- `just merge-lock-test` — run the lock's local test suite.
- `just merge-local SOURCE_SHA MESSAGE` — squash and locally commit the specified source.
- `just merge-lock-clear ATTEMPT_ID` — operator-supervised recovery only.

Before `just merge-local SOURCE_SHA MESSAGE`, obtain explicit operator approval for that exact local squash/commit. Run only from the primary, non-bare worktree on `main`; supply a full commit object ID. The command should recheck branch, source, conflicts/in-progress operations, clean index/worktree, and untracked nonignored files under lock, run `just check`, and commit only a nonempty staged change. Never push, reset, clean, bypass hooks, or treat the lock as authorization.

The advisory `fcntl.flock` file under the Git common directory is stable and shared by linked worktrees of one clone. It is local only: it does not coordinate independent clones/hosts or direct Git commands. Its existence/age is not ownership; do not unlink or time-steal it.

A persistent attempt marker blocks later mutations after abnormal interruption even if the OS releases the mutex. On conflict, failed checks, or abnormal exit, preserve the checkout and marker. For recovery, establish the old process tree is quiescent (restart the host if uncertain), explicitly resolve the checkout, confirm it is clean, obtain separate operator approval, then clear only the matching ID while holding the mutex. Never clear automatically or by PID/age alone. Keep diagnostics under repo `tmp/`.