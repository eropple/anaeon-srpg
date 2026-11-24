#!/usr/bin/env python3
"""Local merge lock: serialize squashed integrations into ``main`` and recover
safely from interrupted ones.

Usage (the ``just`` recipes of the same names delegate to these commands)::

    python3 scripts/merge_lock.py status
    python3 scripts/merge_lock.py merge SOURCE_SHA MESSAGE
    python3 scripts/merge_lock.py clear ATTEMPT_ID

Approval to integrate is the operator's decision and is given outside this
tool (see the ``merge-lock`` skill).  The lock is advisory: direct Git
commands bypass it.  Nothing here pushes, resets, cleans, or bypasses hooks.

Mechanism
---------
* Mutex: ``fcntl.flock`` on ``<git common dir>/anaeon-merge-local.lock``.
  The common directory is shared by every linked worktree of one clone, so
  one lock covers all of them and independent clones never interfere.  The
  lock file is never unlinked; ownership ends only when the descriptor closes.
  ``status`` probes it read-only and creates nothing.
* Active-attempt marker: ``<git common dir>/anaeon-merge-local-attempt.json``
  is written atomically before the first Git mutation and removed only after a
  verified commit *and* a clean-state check, or by an explicit ``clear`` of
  the matching attempt ID while holding the mutex.  A merge that finds a
  marker refuses to mutate even when the mutex is free, so a killed
  supervisor, a closed inherited descriptor, or a still-running child all
  fail closed.
* Integrity around the check: the staged tree is snapshotted (``git
  write-tree``) before ``mise exec just -- just check`` runs, and afterwards
  the HEAD, branch, staged tree, worktree, and untracked files must be
  unchanged; the committed tree must equal the checked tree and its first
  parent must be the previous ``main`` tip.  The check recipe and Git hooks
  must not stage, unstage, move, or mutate anything; any mismatch preserves
  the checkout and the marker for recovery.
* Cleanliness is measured with ``--ignore-submodules=none`` so submodule
  ignore configuration cannot mask dirt, and ``merge``/``clear`` refuse to
  run with Git environment overrides (``GIT_DIR``, ``GIT_WORK_TREE``, ...)
  so the working directory, the lock, and the checked index are provably the
  same repository.
* When ignored paths exist, preview the ort merge without updating the
  checkout and reject paths that overlap its writes. Git's
  ``--no-overwrite-ignore`` is a second guard, not sufficient by itself for
  three-way merges. The preview requires Git 2.38+.
* Children: ``git merge``/``git commit`` and the check command run each in
  their own process group and are always waited on; an ordinary cancellation
  signal is forwarded to the group and waited for, and repeated signals are
  ignored once teardown has begun so the child is always reaped.  Nothing is
  started detached and no command goes through a shell.
* Diagnostics for failed or cancelled attempts are best-effort and go to
  ``tmp/merge-local/`` in the primary worktree (ignored scratch).  Nothing
  else is written outside the Git common directory.

Exit codes
----------
0    success; ``status`` reported and nothing needs recovery
1    usage or environment error
2    the lock is held by another integration
3    an active-attempt marker blocks mutation, or ``status`` found an
     interrupted integration that needs operator-supervised recovery
4    refused: a precondition was not met and nothing was changed
5    the integration failed after the marker was written; the checkout and
     the marker are preserved
130  cancelled by a signal; the checkout and any marker are preserved
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import json
import os
import platform
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

try:
    import fcntl
except ImportError:  # pragma: no cover - only on platforms without fcntl
    fcntl = None  # type: ignore[assignment]

LOCK_NAME = "anaeon-merge-local.lock"
MARKER_NAME = "anaeon-merge-local-attempt.json"
MAIN_BRANCH = "main"
CHECK_COMMAND = ("mise", "exec", "just", "--", "just", "check")
LOCK_RETRY_SECONDS = 2.0
LOCK_RETRY_INTERVAL = 0.05
CHILD_STOP_GRACE_SECONDS = 30.0
DIAGNOSTICS_DIR = Path("tmp") / "merge-local"
DIAGNOSTICS_TAIL_BYTES = 64 * 1024
MESSAGE_TAIL_BYTES = 4000
# Git state files that mean an operation was started and not finished.
IN_PROGRESS_FILES = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD", "BISECT_LOG")
IN_PROGRESS_DIRS = ("rebase-merge", "rebase-apply", "sequencer")
# Environment that could redirect Git away from the working directory, the
# common directory that carries the lock, or the index that gets checked.
GIT_ENV_OVERRIDES = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
    "GIT_GRAFT_FILE",
    "GIT_SHALLOW_FILE",
)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_BUSY = 2
EXIT_RECOVERY = 3
EXIT_REFUSED = 4
EXIT_FAILED = 5
EXIT_CANCELLED = 130

FULL_OBJECT_ID = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
ATTEMPT_ID = re.compile(r"^[0-9a-fA-F]{8,128}$")


# ---------------------------------------------------------------- errors


class MergeLockError(Exception):
    """A failure that maps onto one documented exit code."""

    exit_code = EXIT_ERROR


class UsageError(MergeLockError):
    exit_code = EXIT_ERROR


class BusyError(MergeLockError):
    exit_code = EXIT_BUSY


class RecoveryError(MergeLockError):
    exit_code = EXIT_RECOVERY


class RefusedError(MergeLockError):
    exit_code = EXIT_REFUSED


class OperationFailedError(MergeLockError):
    exit_code = EXIT_FAILED


class ChildStartError(MergeLockError):
    """A child process could not be started at all."""

    exit_code = EXIT_ERROR


class Cancelled(Exception):
    """An ordinary termination signal arrived; the current phase must stop."""

    def __init__(self, signum: int) -> None:
        super().__init__(f"signal {signum}")
        self.signum = signum


# -------------------------------------------------------------- signals


# Once a cancellation is being handled, further signals must not interrupt
# the teardown that stops and reaps the controlled child group.
_SHUTTING_DOWN = False


def _raise_on_signal(signum: int, _frame: object) -> None:
    if _SHUTTING_DOWN:
        return
    raise Cancelled(signum)


def _begin_shutdown() -> None:
    global _SHUTTING_DOWN
    _SHUTTING_DOWN = True


def install_signal_handlers() -> None:
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, _raise_on_signal)
        except (OSError, ValueError):  # pragma: no cover - non-main thread
            pass


# ------------------------------------------------------------- children


def _signal_child(child: subprocess.Popen, grouped: bool, signum: int) -> None:
    try:
        if grouped:
            os.killpg(child.pid, signum)
        else:
            child.send_signal(signum)
    except OSError:
        pass


def _stop_child(child: subprocess.Popen, *, grouped: bool, signum: int) -> None:
    """Forward ``signum`` to the child (its whole group when grouped) and wait."""
    if child.poll() is not None:
        return
    _signal_child(child, grouped, signum)
    try:
        child.wait(timeout=CHILD_STOP_GRACE_SECONDS)
        return
    except subprocess.TimeoutExpired:
        pass
    _signal_child(child, grouped, signal.SIGKILL)
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:  # pragma: no cover - uninterruptible child
        pass


def run_child(argv, cwd: Path, *, grouped: bool = False):
    """Run ``argv`` (a sequence, never through a shell) and wait for it.

    Returns ``(returncode, combined_output_bytes)``.  The child does not
    inherit the lock descriptor.  If this process is cancelled while waiting,
    the child is signalled and waited for before the cancellation propagates,
    so no child is left running unattended and repeated signals cannot
    interrupt that teardown.
    """
    try:
        child = subprocess.Popen(
            [str(part) for part in argv],
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=grouped,
        )
    except OSError as exc:
        raise ChildStartError(f"could not start {argv[0]}: {exc}") from exc
    try:
        output, _ = child.communicate()
    except BaseException as exc:
        _begin_shutdown()
        signum = exc.signum if isinstance(exc, Cancelled) else signal.SIGTERM
        _stop_child(child, grouped=grouped, signum=signum)
        with contextlib.suppress(OSError):
            child.stdout.close()
        raise
    return child.returncode, output


def _tail(data: bytes, limit: int = MESSAGE_TAIL_BYTES) -> str:
    text = data.decode("utf-8", "replace").strip()
    return text[-limit:] if len(text) > limit else text


def git(cwd: Path, *args: str, check: bool = True, grouped: bool = False):
    """Run a Git command and return ``(returncode, output)``."""
    try:
        returncode, output = run_child(("git", *args), cwd, grouped=grouped)
    except ChildStartError as exc:
        raise MergeLockError(str(exc)) from exc
    if check and returncode != 0:
        shown = " ".join(args[:3])
        raise MergeLockError(f"git {shown} failed (exit {returncode}): {_tail(output)}")
    return returncode, output


def git_text(cwd: Path, *args: str) -> str:
    return git(cwd, *args)[1].decode("utf-8", "replace").strip()


# ----------------------------------------------------------- repository


class Repo:
    def __init__(self, *, cwd: Path, common_dir: Path, git_dir: Path,
                 toplevel: Optional[Path], is_bare: bool) -> None:
        self.cwd = cwd
        self.common_dir = common_dir
        self.git_dir = git_dir
        self.toplevel = toplevel
        self.is_bare = is_bare

    @property
    def is_primary(self) -> bool:
        return self.git_dir == self.common_dir

    @property
    def lock_path(self) -> Path:
        return self.common_dir / LOCK_NAME

    @property
    def marker_path(self) -> Path:
        return self.common_dir / MARKER_NAME


def resolve_repo(cwd: Path) -> Repo:
    try:
        common_raw = git_text(cwd, "rev-parse", "--git-common-dir")
        git_dir_raw = git_text(cwd, "rev-parse", "--git-dir")
        is_bare = git_text(cwd, "rev-parse", "--is-bare-repository") == "true"
        toplevel = None if is_bare else Path(git_text(cwd, "rev-parse", "--show-toplevel"))
    except MergeLockError as exc:
        raise MergeLockError(f"not inside a usable Git repository ({exc})") from exc

    def absolute(raw: str) -> Path:
        path = Path(raw)
        return (path if path.is_absolute() else cwd / path).resolve()

    return Repo(
        cwd=cwd,
        common_dir=absolute(common_raw),
        git_dir=absolute(git_dir_raw),
        toplevel=None if toplevel is None else toplevel.resolve(),
        is_bare=is_bare,
    )


def refuse_git_env_overrides(action: str) -> None:
    present = [key for key in GIT_ENV_OVERRIDES if key in os.environ]
    if present:
        raise UsageError(
            f"{action} refuses to run with Git environment overrides set "
            f"({', '.join(present)}); unset them so the working directory, the "
            "lock, and the checked index are the same repository"
        )


def current_branch(repo: Repo) -> Optional[str]:
    """Branch short name, or ``None`` for a detached HEAD."""
    returncode, output = git(repo.toplevel, "symbolic-ref", "-q", "--short", "HEAD", check=False)
    if returncode != 0:
        return None
    return output.decode("utf-8", "replace").strip()


def in_progress_operation(repo: Repo) -> Optional[str]:
    for name in IN_PROGRESS_FILES:
        if (repo.git_dir / name).exists():
            return name
    for name in IN_PROGRESS_DIRS:
        if (repo.git_dir / name).is_dir():
            return name + "/"
    return None


def worktree_is_clean(repo: Repo) -> bool:
    returncode, output = git(
        repo.toplevel,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--ignore-submodules=none",
    )
    return returncode == 0 and output == b""


def check_target_worktree(repo: Repo, *, require_main: bool, action: str) -> Optional[str]:
    """Refuse unless this is a clean primary worktree with nothing in progress."""
    if repo.is_bare:
        raise RefusedError(f"{action} needs a non-bare primary worktree; this repository is bare")
    if not repo.is_primary:
        raise RefusedError(
            f"{action} is only allowed from the primary worktree; this is a linked "
            "worktree (the lock covers it, but it cannot be the target)"
        )
    branch = current_branch(repo)
    if require_main:
        if branch is None:
            raise RefusedError(f"{action} targets branch '{MAIN_BRANCH}'; HEAD is detached")
        if branch != MAIN_BRANCH:
            raise RefusedError(
                f"{action} targets branch '{MAIN_BRANCH}'; the checked-out branch is '{branch}'"
            )
    operation = in_progress_operation(repo)
    if operation:
        raise RefusedError(f"an operation is in progress ({operation}); finish or resolve it first")
    if not worktree_is_clean(repo):
        raise RefusedError(
            "the index or worktree is not clean (staged, unstaged, or untracked "
            "non-ignored files); nothing was changed"
        )
    return branch


# --------------------------------------------------------------- mutex


def _busy(errno_value: Optional[int]) -> bool:
    return errno_value in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK)


@contextlib.contextmanager
def held_mutex(lock_path: Path, *, retry_seconds: float = LOCK_RETRY_SECONDS) -> Iterator[None]:
    """Hold the exclusive mutex, briefly tolerating a concurrent status probe."""
    deadline = time.monotonic() + retry_seconds
    while True:
        try:
            fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o644)
        except OSError as exc:
            raise MergeLockError(f"cannot open the lock file {lock_path}: {exc}") from exc
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError as exc:
            os.close(fd)
            if not _busy(exc.errno):
                raise MergeLockError(f"cannot lock {lock_path}: {exc}") from exc
            if time.monotonic() >= deadline:
                raise BusyError(
                    "another integration holds the local merge lock; "
                    "see merge-lock-status"
                ) from exc
            time.sleep(LOCK_RETRY_INTERVAL)
    try:
        yield
    finally:
        os.close(fd)


def probe_mutex(lock_path: Path) -> str:
    """Return ``"held"`` or ``"free"`` without waiting and without creating anything."""
    try:
        fd = os.open(str(lock_path), os.O_RDONLY)
    except FileNotFoundError:
        return "free"
    except OSError as exc:
        raise MergeLockError(f"cannot open the lock file {lock_path}: {exc}") from exc
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if _busy(exc.errno):
                return "held"
            raise MergeLockError(f"cannot probe {lock_path}: {exc}") from exc
        return "free"
    finally:
        os.close(fd)


# -------------------------------------------------------------- marker


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def write_marker(marker_path: Path, data: dict) -> None:
    """Persist the marker atomically (temp file, fsync, rename, fsync dir)."""
    payload = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode("utf-8")
    tmp = marker_path.with_name(f".{marker_path.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        try:
            os.write(fd, payload)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(str(tmp), str(marker_path))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    _fsync_dir(marker_path.parent)


def read_marker(marker_path: Path):
    """Return ``("none", None)``, ``("active", data)`` or ``("unreadable", None)``."""
    try:
        raw = marker_path.read_bytes()
    except FileNotFoundError:
        return "none", None
    except OSError as exc:
        raise MergeLockError(f"cannot read the attempt marker {marker_path}: {exc}") from exc
    try:
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("id"), str):
            raise ValueError("marker is not an attempt record")
    except (ValueError, UnicodeDecodeError):
        return "unreadable", None
    return "active", data


def update_marker_phase(marker_path: Path, phase: str) -> None:
    """Advance the recorded phase; any failure keeps the previous marker."""
    state, data = read_marker(marker_path)
    if state != "active":
        return
    data["phase"] = phase
    data["updated"] = _now()
    try:
        write_marker(marker_path, data)
    except (OSError, MergeLockError) as exc:
        raise OperationFailedError(
            f"the attempt marker could not be updated to phase '{phase}' ({exc}); "
            "the previous marker is preserved"
        ) from exc


def remove_marker(marker_path: Path) -> None:
    try:
        os.unlink(str(marker_path))
    except FileNotFoundError:
        return
    _fsync_dir(marker_path.parent)


# --------------------------------------------------------- diagnostics


def write_diagnostics(repo: Repo, attempt_id: str, summary: str, sections) -> Optional[Path]:
    """Write a best-effort failure log under the repository's ignored ``tmp/``."""
    try:
        root = repo.toplevel / DIAGNOSTICS_DIR
        returncode, _ = git(
            repo.toplevel, "check-ignore", "-q", str(root / f"{attempt_id}.log"), check=False
        )
        if returncode != 0:
            print(
                "merge_lock: no diagnostics written: "
                f"{DIAGNOSTICS_DIR.as_posix()}/ is not ignored by Git",
                file=sys.stderr,
            )
            return None
        root.mkdir(parents=True, exist_ok=True)
        path = root / f"{attempt_id}.log"
        lines = [
            f"merge-local attempt {attempt_id}",
            f"time: {_now()}",
            f"pid: {os.getpid()}",
            f"host: {platform.node()}",
            f"summary: {summary}",
            "",
        ]
        for title, data in sections:
            text = data.decode("utf-8", "replace") if isinstance(data, bytes) else str(data)
            if len(text) > DIAGNOSTICS_TAIL_BYTES:
                text = "[... earlier output truncated ...]\n" + text[-DIAGNOSTICS_TAIL_BYTES:]
            lines.extend([f"=== {title} ===", text, ""])
        path.write_text("\n".join(lines), encoding="utf-8")
        return path
    except Exception as exc:  # best-effort: never mask the original failure
        print(f"merge_lock: could not write diagnostics: {exc}", file=sys.stderr)
        return None


def _where(path: Optional[Path]) -> str:
    return f"; diagnostics: {path}" if path else ""


# ------------------------------------------------------------ commands


def cmd_status(_args: argparse.Namespace) -> int:
    repo = resolve_repo(Path.cwd())
    lock = probe_mutex(repo.lock_path)
    state, marker = read_marker(repo.marker_path)
    out = sys.stdout

    kind = "bare" if repo.is_bare else ("primary" if repo.is_primary else "linked")
    print(f"worktree: {kind}", file=out)
    if repo.is_bare:
        print("branch: (bare)", file=out)
    else:
        branch = current_branch(repo)
        print(f"branch: {branch if branch is not None else '(detached)'}", file=out)
    print(f"lock: {lock}", file=out)

    if state == "none":
        print("marker: none", file=out)
        print("state: idle", file=out)
        return EXIT_OK

    # A marker with a free mutex means its holder is gone: the integration was
    # interrupted and only operator-supervised recovery may clear it.
    interrupted = lock == "free"
    if state == "unreadable":
        print("marker: unreadable", file=out)
    else:
        print("marker: active", file=out)
        for key in ("id", "phase", "started", "updated", "pid", "host", "worktree", "branch", "source", "message"):
            if key in marker:
                print(f"{key}: {marker[key]}", file=out)
    if interrupted:
        print(
            "state: interrupted integration; recovery required (confirm the old "
            "process tree is quiescent, resolve the checkout, then run "
            "merge-lock-clear ATTEMPT_ID with approval)",
            file=out,
        )
        return EXIT_RECOVERY
    print("state: integration in progress", file=out)
    return EXIT_OK


def _resolve_source(repo: Repo, source: str) -> str:
    if not FULL_OBJECT_ID.match(source):
        raise UsageError(
            "SOURCE_SHA must be a full commit object ID (40 or 64 hexadecimal characters), "
            "not a branch name or abbreviation"
        )
    returncode, output = git(
        repo.toplevel, "rev-parse", "--verify", "--quiet", f"{source}^{{commit}}", check=False
    )
    canonical = output.decode("utf-8", "replace").strip().lower()
    if returncode != 0 or canonical != source.lower():
        raise RefusedError(f"source {source} is not a commit object in this repository")
    return canonical


def _path_key(path: bytes) -> str:
    # Be conservative on case-insensitive and Unicode-normalizing filesystems.
    return unicodedata.normalize("NFD", os.fsdecode(path).rstrip("/")).casefold()


def _parents(path: str) -> Iterator[str]:
    while "/" in path:
        path = path.rsplit("/", 1)[0]
        yield path


def _refuse_ignored_collisions(repo: Repo, old_head: str, source: str) -> None:
    _, ignored = git(
        repo.toplevel, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z"
    )
    if not ignored:
        return
    # merge-tree predicts ort's writes without changing HEAD, the index or
    # the worktree. It can write tree objects to the local object database.
    rc, preview = git(
        repo.toplevel, "merge-tree", "--write-tree", "--no-messages", "--name-only", "-z",
        old_head, source, check=False,
    )
    raw_tree, *conflicts = preview.split(b"\0")
    tree = raw_tree.decode("ascii", "replace")
    if rc not in (0, 1) or not FULL_OBJECT_ID.fullmatch(tree):
        raise RefusedError(f"could not preview writes to ignored paths (requires Git 2.38+): {_tail(preview)}")
    _, changed = git(repo.toplevel, "diff-tree", "--no-commit-id", "--name-only", "--no-renames",
                     "--diff-filter=ACMT", "-r", "-z", old_head, tree)
    writes = {_path_key(p) for p in (*changed.split(b"\0"), *conflicts) if p}
    write_parents = {parent for path in writes for parent in _parents(path)}
    for raw in ignored.split(b"\0"):
        if not raw:
            continue
        path = _path_key(raw)
        if path in writes or path in write_parents or any(parent in writes for parent in _parents(path)):
            raise RefusedError(f"the squash would overlap ignored path {os.fsdecode(raw)!r}; move it aside first")


def _staged_file_count(repo: Repo) -> int:
    _, output = git(repo.toplevel, "diff", "--cached", "--name-only", "-z")
    return len([part for part in output.split(b"\0") if part])


def _index_tree(repo: Repo) -> Optional[str]:
    """Snapshot the staged tree, or ``None`` when the index cannot express one."""
    returncode, output = git(repo.toplevel, "write-tree", check=False)
    if returncode != 0:
        return None
    return output.decode("utf-8", "replace").strip()


def _post_check_problem(repo: Repo, checked_tree: str, old_head: str) -> Optional[str]:
    """Describe anything the check changed, or ``None`` when all is unchanged."""
    try:
        head = git_text(repo.toplevel, "rev-parse", "HEAD")
        branch = current_branch(repo)
        tree = _index_tree(repo)
        diff_rc, _ = git(repo.toplevel, "diff", "--quiet", "--ignore-submodules=none", check=False)
        _, others = git(repo.toplevel, "ls-files", "--others", "--exclude-standard", "-z")
    except (MergeLockError, OSError) as exc:
        raise OperationFailedError(
            f"the checkout could not be re-verified after the check ({exc}); no commit was made"
        ) from exc
    if head != old_head:
        return f"HEAD moved during the check (now {head[:12]})"
    if branch != MAIN_BRANCH:
        return (
            "the checked-out branch changed to "
            f"{branch if branch is not None else 'a detached HEAD'} during the check"
        )
    if tree is None:
        return "the index has unmerged entries after the check"
    if tree != checked_tree:
        return "the staged tree changed during the check (the check recipe must not stage, unstage, or resolve anything)"
    if diff_rc == 1:
        return "the worktree has unstaged changes after the check"
    if diff_rc not in (0, 1):
        return f"the worktree could not be verified after the check (git diff exit {diff_rc})"
    if others:
        return "untracked non-ignored files appeared during the check"
    return None


def _post_commit_problem(repo: Repo) -> Optional[str]:
    operation = in_progress_operation(repo)
    if operation:
        return f"an operation is in progress ({operation})"
    branch = current_branch(repo)
    if branch != MAIN_BRANCH:
        return f"the primary worktree is now on {branch if branch is not None else 'a detached HEAD'}"
    if not worktree_is_clean(repo):
        return "the index or worktree is not clean afterwards (a hook may have changed it)"
    return None


def _verified_commit_problem(repo: Repo, attempt_id: str, checked_tree: str,
                             old_head: str, new_head: str) -> Optional[str]:
    """Confirm the commit contains exactly the tree the check approved."""
    try:
        commit_tree = git_text(repo.toplevel, "rev-parse", "HEAD^{tree}")
        parents = git_text(repo.toplevel, "log", "-1", "--format=%P", new_head).split()
        problem = _post_commit_problem(repo)
    except (MergeLockError, OSError) as exc:
        raise OperationFailedError(
            f"commit {new_head} was created but its result could not be verified ({exc}); "
            f"attempt marker {attempt_id} is preserved"
        ) from exc
    if commit_tree != checked_tree:
        return (
            "the committed tree differs from the tree verified by 'just check' "
            "(a hook changed the index during commit)"
        )
    if not parents or parents[0] != old_head:
        return f"the new commit's first parent is not the previous {MAIN_BRANCH} tip"
    return problem


def _integrate(repo: Repo, attempt: dict, source: str, message: str, old_head: str) -> int:
    attempt_id = attempt["id"]
    marker = repo.marker_path
    sections: list = []
    try:
        rc, output = git(
            repo.toplevel, "-c", "branch.main.mergeOptions=", "merge", "--strategy=ort",
            "--squash", "--no-overwrite-ignore", source, check=False, grouped=True,
        )
        sections.append((f"git merge --strategy=ort --squash --no-overwrite-ignore {source}", output))
        if rc != 0:
            raise OperationFailedError(
                f"squash merge failed (exit {rc}); the checkout and attempt marker {attempt_id} "
                f"are preserved: {_tail(output)}"
            )

        rc, _ = git(
            repo.toplevel, "diff", "--cached", "--quiet", "--ignore-submodules=none", check=False
        )
        if rc not in (0, 1):
            raise OperationFailedError(
                f"could not verify the staged change (git diff exit {rc}); the checkout and "
                f"attempt marker {attempt_id} are preserved"
            )
        if rc == 0:
            raise OperationFailedError(
                f"the squash produced no staged change; attempt marker {attempt_id} is preserved"
            )

        checked_tree = _index_tree(repo)
        if checked_tree is None:
            raise OperationFailedError(
                f"the staged tree could not be snapshotted before the check (unmerged index "
                f"entries?); attempt marker {attempt_id} is preserved"
            )
        staged = _staged_file_count(repo)
        print(
            f"attempt {attempt_id}: squashed {source[:12]} into {MAIN_BRANCH} "
            f"({staged} file(s) staged, tree {checked_tree[:12]})",
            flush=True,
        )

        update_marker_phase(marker, "checking")
        print("running: mise exec just -- just check", flush=True)
        try:
            rc, output = run_child(CHECK_COMMAND, repo.toplevel, grouped=True)
        except ChildStartError as exc:
            raise OperationFailedError(
                f"the check command could not be started ({exc}); attempt marker {attempt_id} "
                "and the staged squash are preserved"
            ) from exc
        sections.append(("mise exec just -- just check", output))
        if rc < 0:
            raise OperationFailedError(
                f"'just check' ended by signal {-rc}; attempt marker {attempt_id} and the "
                f"staged squash are preserved: {_tail(output)}"
            )
        if rc != 0:
            raise OperationFailedError(
                f"'just check' failed (exit {rc}); no commit was made; attempt marker "
                f"{attempt_id} and the staged squash are preserved: {_tail(output)}"
            )

        problem = _post_check_problem(repo, checked_tree, old_head)
        if problem:
            raise OperationFailedError(
                f"{problem}; no commit was made; attempt marker {attempt_id} and the staged "
                "squash are preserved"
            )
        print("check passed; the staged tree is unchanged", flush=True)

        update_marker_phase(marker, "committing")
        rc, output = git(repo.toplevel, "commit", "-m", message, check=False, grouped=True)
        sections.append(("git commit -m MESSAGE", output))
        if rc != 0:
            raise OperationFailedError(
                f"git commit failed (exit {rc}); attempt marker {attempt_id} and the staged "
                f"squash are preserved: {_tail(output)}"
            )
        new_head = git_text(repo.toplevel, "rev-parse", "HEAD")
        if new_head == old_head:
            raise OperationFailedError(
                f"git commit did not advance {MAIN_BRANCH}; attempt marker {attempt_id} is preserved"
            )

        update_marker_phase(marker, "verifying")
        problem = _verified_commit_problem(repo, attempt_id, checked_tree, old_head, new_head)
        if problem:
            raise OperationFailedError(
                f"commit {new_head} was created but {problem}; attempt marker {attempt_id} is "
                f"preserved: inspect the checkout, then merge-lock-clear {attempt_id}"
            )

        try:
            remove_marker(marker)
        except OSError as exc:
            raise OperationFailedError(
                f"commit {new_head} was created but the attempt marker could not be removed "
                f"({exc}); it is preserved: inspect the checkout, then merge-lock-clear {attempt_id}"
            ) from exc
    except OperationFailedError as exc:
        path = write_diagnostics(repo, attempt_id, str(exc), sections)
        raise OperationFailedError(str(exc) + _where(path)) from None
    except Cancelled as exc:
        _begin_shutdown()
        path = write_diagnostics(repo, attempt_id, f"cancelled by signal {exc.signum}", sections)
        print(
            f"merge_lock: cancelled by signal {exc.signum}; the checkout and attempt marker "
            f"{attempt_id} are preserved{_where(path)}",
            file=sys.stderr,
            flush=True,
        )
        return EXIT_CANCELLED

    subject = message.strip().splitlines()[0] if message.strip() else ""
    print(f"committed {new_head} on {MAIN_BRANCH}: {subject}", flush=True)
    print("attempt marker removed; local only, nothing was pushed", flush=True)
    return EXIT_OK


def cmd_merge(args: argparse.Namespace) -> int:
    message = args.message
    if not message.strip():
        raise UsageError("MESSAGE must not be empty")
    refuse_git_env_overrides("merge")
    repo = resolve_repo(Path.cwd())
    with held_mutex(repo.lock_path):
        state, marker = read_marker(repo.marker_path)
        if state != "none":
            shown = marker["id"] if marker else "unreadable"
            raise RecoveryError(
                f"an active attempt marker ({shown}) exists; refusing to mutate even though "
                "the lock was obtained. Run merge-lock-status; recover with "
                "merge-lock-clear ATTEMPT_ID once the checkout is clean"
            )
        check_target_worktree(repo, require_main=True, action="merge")
        if shutil.which(CHECK_COMMAND[0]) is None:
            raise RefusedError(
                f"{CHECK_COMMAND[0]} was not found on PATH; it is required to run "
                f"'{' '.join(CHECK_COMMAND)}' before any local commit; nothing was changed"
            )
        source = _resolve_source(repo, args.source)
        old_head = git_text(repo.toplevel, "rev-parse", "HEAD")
        rc, _ = git(repo.toplevel, "merge-base", "--is-ancestor", source, "HEAD", check=False)
        if rc == 0:
            raise RefusedError(
                f"source {source} is already reachable from {MAIN_BRANCH}; there is nothing to integrate"
            )
        if rc != 1:
            raise MergeLockError(f"could not determine whether {source} is already integrated (exit {rc})")

        _refuse_ignored_collisions(repo, old_head, source)

        attempt = {
            "schema": 1,
            "id": secrets.token_hex(12),
            "phase": "merging",
            "started": _now(),
            "updated": _now(),
            "pid": os.getpid(),
            "host": platform.node(),
            "worktree": str(repo.toplevel),
            "branch": MAIN_BRANCH,
            "source": source,
            "message": message,
        }
        # The marker is on disk before the first Git mutation; everything after
        # this point fails closed.
        write_marker(repo.marker_path, attempt)
        print(f"lock acquired; attempt {attempt['id']}", flush=True)
        return _integrate(repo, attempt, source, message, old_head)


def cmd_clear(args: argparse.Namespace) -> int:
    attempt_id = args.attempt_id
    if not ATTEMPT_ID.match(attempt_id):
        raise UsageError("ATTEMPT_ID must be the attempt ID reported by merge-lock-status")
    refuse_git_env_overrides("clear")
    repo = resolve_repo(Path.cwd())
    with held_mutex(repo.lock_path):
        state, marker = read_marker(repo.marker_path)
        if state == "none":
            raise RefusedError("there is no active attempt marker to clear")
        if state == "unreadable":
            raise RefusedError(
                f"the attempt marker {repo.marker_path} is unreadable; inspect it manually "
                "before removing it"
            )
        if marker["id"].lower() != attempt_id.lower():
            raise RefusedError(
                "attempt ID mismatch: the marker belongs to a different attempt "
                "(see merge-lock-status); nothing was cleared"
            )
        branch = check_target_worktree(repo, require_main=False, action="clear")
        try:
            remove_marker(repo.marker_path)
        except OSError as exc:
            raise MergeLockError(f"could not remove the attempt marker: {exc}") from exc
    print(f"cleared attempt {marker['id']}; normal integrations are unblocked again", flush=True)
    if branch != MAIN_BRANCH:
        print(
            f"note: the primary worktree is on '{branch if branch is not None else 'a detached HEAD'}', "
            f"not '{MAIN_BRANCH}'",
            flush=True,
        )
    return EXIT_OK


# ----------------------------------------------------------------- main


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise UsageError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python3 scripts/merge_lock.py",
        description="Local merge lock for squashed integrations into main.",
        epilog=(
            "exit codes: 0 ok; 1 usage/environment; 2 lock held; 3 active attempt marker "
            "(or interrupted integration for status); 4 refused, nothing changed; 5 failed, "
            "checkout and marker preserved; 130 cancelled"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    commands.add_parser("status", help="report the mutex and any active attempt marker")
    merge = commands.add_parser(
        "merge", help="squash SOURCE_SHA into main, run just check, commit MESSAGE locally"
    )
    merge.add_argument("source", metavar="SOURCE_SHA", help="full commit object ID to squash")
    merge.add_argument("message", metavar="MESSAGE", help="commit message (one argument)")
    clear = commands.add_parser(
        "clear", help="remove the interrupted attempt marker ATTEMPT_ID after supervised recovery"
    )
    clear.add_argument("attempt_id", metavar="ATTEMPT_ID", help="ID reported by merge-lock-status")
    return parser


def main(argv: Optional[list] = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    except UsageError as exc:
        print(f"merge_lock: {exc}", file=sys.stderr)
        print(parser.format_usage(), end="", file=sys.stderr)
        return EXIT_ERROR
    if fcntl is None:
        print(
            "merge_lock: this tool needs Python's fcntl module (Linux or macOS)",
            file=sys.stderr,
        )
        return EXIT_ERROR
    install_signal_handlers()
    handler = {"status": cmd_status, "merge": cmd_merge, "clear": cmd_clear}[args.command]
    try:
        return handler(args)
    except MergeLockError as exc:
        print(f"merge_lock: {exc}", file=sys.stderr)
        return exc.exit_code
    except Cancelled as exc:
        _begin_shutdown()
        print(
            f"merge_lock: cancelled by signal {exc.signum}; nothing further was changed",
            file=sys.stderr,
        )
        return EXIT_CANCELLED


if __name__ == "__main__":
    sys.exit(main())
