#!/usr/bin/env python3
"""Reusable tests for ``scripts/merge_lock.py`` (the ``just merge-lock-test`` recipe).

Run directly::

    python3 scripts/test_merge_lock.py [TEST_NAME_PATTERN ...]

Every Git repository is a disposable fixture under this checkout's ignored
``tmp/merge-lock-tests/``; the real repository's Git state is never touched.
The ``mise`` on PATH is a stub, so ``just check`` never really runs and
neither mise, just, nor the .NET toolchain is needed.  Scratch is removed
when every test passes and kept for inspection otherwise.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

try:
    import fcntl  # noqa: F401
except ImportError:  # pragma: no cover - platforms without fcntl
    fcntl = None

REPO_ROOT = Path(__file__).resolve().parent.parent
RUN_ROOT = REPO_ROOT / "tmp" / "merge-lock-tests" / f"run-{os.getpid()}-{int(time.time())}"
MERGE_LOCK = Path(__file__).resolve().parent / "merge_lock.py"
STUB_BIN = RUN_ROOT / "bin"
MAIN = "main"
LOCK_FILE = "anaeon-merge-local.lock"
MARKER_FILE = "anaeon-merge-local-attempt.json"
GIT_OVERRIDES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")

BASE_ENV = {key: value for key, value in os.environ.items() if key not in GIT_OVERRIDES}
BASE_ENV.update(
    {
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CEILING_DIRECTORIES": str(RUN_ROOT.resolve()),
        "LC_ALL": "C",
        "MERGE_STUB_MODE": "ok",
    }
)
RUN_ROOT.mkdir(parents=True, exist_ok=True)

# The stub stands in for "mise exec just -- just check".  Its behavior is
# selected with MERGE_STUB_MODE and coordinated through sentinel files kept
# under the fixture's ignored tmp/, never in the tracked worktree.
_STUB_SOURCE = '''\
#!/usr/bin/env python3
"""Stub mise for merge-lock tests; behavior selected with MERGE_STUB_*."""
import os
import signal
import subprocess
import sys
import time

mode = os.environ.get("MERGE_STUB_MODE", "ok")
sdir = os.environ.get("MERGE_STUB_SENTINEL_DIR") or os.path.join(os.getcwd(), "tmp", "mise-stub")
os.makedirs(sdir, exist_ok=True)


def stamp(name):
    with open(os.path.join(sdir, name), "w") as fh:
        fh.write(str(os.getpid()) + " " + mode + "\\n")


stamp("started")

if mode == "fail":
    sys.stderr.write("stub check failure\\n")
    raise SystemExit(1)

target = os.environ.get("MERGE_STUB_TARGET")
mutate = os.environ.get("MERGE_STUB_MUTATE")
if mutate:
    with open(mutate, "a") as fh:
        fh.write("child mutation before sleep\\n")

# Behave like an intermediate tool that closes inherited descriptors; the
# lock must not depend on them being inherited.
for fd in range(3, 16):
    try:
        os.close(fd)
    except OSError:
        pass

if mode == "selfkill":
    os.kill(os.getpid(), signal.SIGKILL)

sleep = float(os.environ.get("MERGE_STUB_SLEEP", "0"))
if sleep:
    time.sleep(sleep)

if mode == "dirty-tracked" and target:
    with open(target, "a") as fh:
        fh.write("unstaged change made by the check\\n")

if mode == "stage-extra" and target:
    with open(target, "w") as fh:
        fh.write("file staged by the check\\n")
    subprocess.run(["git", "add", "--", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

if mode == "untracked-extra" and target:
    with open(target, "w") as fh:
        fh.write("untracked file left by the check\\n")

if mode == "commit-during-check":
    subprocess.run(
        ["git", "commit", "--allow-empty", "-m", "commit made by the check"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

if mutate:
    with open(mutate, "a") as fh:
        fh.write("child mutation after sleep\\n")

stamp("finished")
'''


def ensure_stub() -> Path:
    STUB_BIN.mkdir(parents=True, exist_ok=True)
    stub = STUB_BIN / "mise"
    stub.write_text(_STUB_SOURCE.replace("#!/usr/bin/env python3", "#!" + sys.executable, 1), encoding="utf-8")
    stub.chmod(0o755)
    return STUB_BIN


def env_for(path_first=(), stub_mode=None, sleep=None, mutate=None, target=None, extra=None) -> dict:
    env = dict(BASE_ENV)
    env["PATH"] = os.pathsep.join(str(p) for p in path_first) + os.pathsep + BASE_ENV.get("PATH", "")
    if stub_mode is not None:
        env["MERGE_STUB_MODE"] = stub_mode
    if sleep is not None:
        env["MERGE_STUB_SLEEP"] = str(sleep)
    if mutate is not None:
        env["MERGE_STUB_MUTATE"] = str(mutate)
    if target is not None:
        env["MERGE_STUB_TARGET"] = str(target)
    if extra:
        env.update(extra)
    return env


def default_env() -> dict:
    """Environment with the stub mise first on PATH, behaving as a passing check."""
    return env_for([ensure_stub()])


def sentinel_env(fixture, name, **kwargs) -> tuple[dict, Path]:
    sdir = fixture.root / "tmp" / name
    env = env_for([ensure_stub()], extra={"MERGE_STUB_SENTINEL_DIR": str(sdir)}, **kwargs)
    return env, sdir


def run_lock(args, cwd, env=None, timeout=180) -> subprocess.CompletedProcess:
    argv = [sys.executable, str(MERGE_LOCK), *args]
    return subprocess.run(argv, cwd=str(cwd), env=env or BASE_ENV, capture_output=True, text=True, timeout=timeout)


def merge(fixture, source, message, *, env=None, cwd=None, timeout=180) -> subprocess.CompletedProcess:
    return run_lock(["merge", source, message], cwd or fixture.root, env=env or default_env(), timeout=timeout)


def clear_lock(fixture, attempt_id, env=None) -> subprocess.CompletedProcess:
    return run_lock(["clear", attempt_id], fixture.root, env=env)


def status(fixture, env=None) -> subprocess.CompletedProcess:
    return run_lock(["status"], fixture.root, env=env)


def lines(completed: subprocess.CompletedProcess) -> list:
    return completed.stdout.splitlines()


def report(completed: subprocess.CompletedProcess) -> str:
    return f"exit {completed.returncode}\nstdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"


def wait_until(predicate, *, timeout=20.0, interval=0.02, what="condition") -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(interval)
    raise AssertionError(f"timed out waiting for {what}")


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stub_pid(sdir: Path) -> int:
    return int((sdir / "started").read_text(encoding="utf-8").split()[0])


def install_hook(fixture, name: str, body: str) -> None:
    hook = fixture.root / ".git" / "hooks" / name
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    hook.chmod(0o755)


class Background:
    """A merge started in the background so it can be observed or signalled."""

    def __init__(self, test: unittest.TestCase, fixture, source: str, message: str, env: dict):
        self.proc = subprocess.Popen(
            [sys.executable, str(MERGE_LOCK), "merge", source, message],
            cwd=str(fixture.root),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.output_text = ""
        test.addCleanup(self.ensure_finished)

    def output(self, timeout: float = 120) -> str:
        self.output_text, _ = self.proc.communicate(timeout=timeout)
        return self.output_text

    def ensure_finished(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.proc.communicate(timeout=10)


class Fixture:
    """A disposable Git repository with one commit on main and tmp/ ignored."""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=False)
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", f"refs/heads/{MAIN}")
        for key, value in (
            ("user.name", "Merge Lock Tests"),
            ("user.email", "merge-lock-tests@example.invalid"),
            ("commit.gpgsign", "false"),
            ("core.hooksPath", ".git/hooks"),
        ):
            self.git("config", key, value)
        self.write(".gitignore", "tmp/\nignored/\n")
        self.commit({"README.md": "base\n"}, "base commit")

    # -- raw helpers -----------------------------------------------------

    def git(self, *args, cwd=None, check=True) -> subprocess.CompletedProcess:
        proc = subprocess.run(
            ["git", *args], cwd=str(cwd or self.root), env=BASE_ENV, capture_output=True, text=True
        )
        if check and proc.returncode != 0:
            raise AssertionError(f"git {' '.join(args)} failed:\n{proc.stdout}{proc.stderr}")
        return proc

    def write(self, rel: str, content: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def append(self, rel: str, content: str) -> None:
        with open(self.root / rel, "a", encoding="utf-8") as fh:
            fh.write(content)

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

    # -- repository state ------------------------------------------------

    def commit(self, files: dict, message: str, *, force: bool = False) -> str:
        for rel, content in files.items():
            self.write(rel, content)
        self.git("add", "-A", *(["-f"] if force else []))
        self.git("commit", "-q", "-m", message)
        return self.sha("HEAD")

    def branch(self, name: str, files: dict | None, message: str = "feature commit", *, force: bool = False) -> str:
        """Create ``name`` from main with one commit and return to main."""
        self.git("checkout", "-q", "-b", name)
        sha = self.commit(files or {}, message, force=force)
        self.git("checkout", "-q", MAIN)
        return sha

    def add_worktree(self, name: str) -> Path:
        """Add a linked worktree outside the primary tree so it stays clean."""
        path = RUN_ROOT / f"{self.root.name}-wt-{name}"
        self.git("worktree", "add", "-q", "-b", name, str(path))
        return path

    def reset_hard(self, rev: str = MAIN) -> None:
        """The operator's explicit resolution of an interrupted checkout."""
        self.git("reset", "-q", "--hard", rev)

    def sha(self, rev: str, cwd=None) -> str:
        return self.git("rev-parse", rev, cwd=cwd).stdout.strip()

    def head(self) -> str:
        return self.sha("HEAD")

    def log_count(self, rev: str = "HEAD") -> int:
        return int(self.git("rev-list", "--count", rev).stdout.strip())

    def staged_files(self) -> list:
        out = self.git("diff", "--cached", "--name-only", "-z").stdout
        return [part for part in out.split("\0") if part]

    def marker(self):
        path = self.root / ".git" / MARKER_FILE
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def is_clean(self) -> bool:
        return self.git("status", "--porcelain=v1", "--untracked-files=all").stdout == ""


class MergeLockTest(unittest.TestCase):
    def fixture(self, name: str | None = None) -> Fixture:
        return Fixture(RUN_ROOT / (name or self.id().rsplit(".", 1)[-1]))

    def feature_fixture(self, name: str | None = None):
        fx = self.fixture(name)
        source = fx.branch("feature", {"feature.txt": "feature work\n", "README.md": "base\nplus feature\n"})
        return fx, source

    def recover(self, fx: Fixture, attempt_id: str, *, rev: str = MAIN) -> None:
        fx.reset_hard(rev)
        completed = clear_lock(fx, attempt_id)
        self.assertEqual(completed.returncode, 0, report(completed))
        self.assertIn("state: idle", lines(status(fx)))

    def assert_refused_without_change(self, fx: Fixture, completed: subprocess.CompletedProcess,
                                      code: int, *words, clean: bool = False):
        """A refusal must leave no marker and stage nothing."""
        self.assertEqual(completed.returncode, code, report(completed))
        for word in words:
            self.assertIn(word, completed.stderr, report(completed))
        self.assertIsNone(fx.marker(), "a marker must not be written when nothing was changed")
        self.assertEqual(fx.staged_files(), [], "nothing may be staged by a refusal")
        if clean:
            self.assertTrue(fx.is_clean(), report(completed))


class SquashTests(MergeLockTest):
    def test_successful_squash_creates_one_local_commit_and_releases(self):
        fx = self.fixture()
        fx.branch("feature", {"feature.txt": "one\n"}, "feature one")
        fx.git("checkout", "-q", "feature")
        fx.commit({"feature.txt": "one\ntwo\n", "second.txt": "second\n"}, "feature two")
        source = fx.sha("feature")
        fx.git("checkout", "-q", MAIN)
        base = fx.head()

        completed = merge(fx, source, "integrate feature work")
        self.assertEqual(completed.returncode, 0, report(completed))
        self.assertIn("committed", completed.stdout)

        self.assertEqual(fx.log_count(), 2, "exactly one squash commit is added to main")
        self.assertEqual(fx.git("log", "-1", "--format=%B").stdout.strip(), "integrate feature work")
        self.assertEqual(fx.sha("HEAD^"), base, "the commit's parent is the previous main tip")
        self.assertEqual(fx.sha("feature"), source, "the source branch is untouched")
        self.assertEqual(fx.read("feature.txt"), "one\ntwo\n")
        self.assertEqual(fx.read("second.txt"), "second\n")
        self.assertIsNone(fx.marker())
        self.assertTrue(fx.is_clean())
        self.assertTrue((fx.root / ".git" / LOCK_FILE).exists(), "the lock file is stable, never unlinked")

        # Normal release: the next integration works immediately afterwards.
        follow = fx.branch("follow", {"follow.txt": "follow\n"}, "follow up")
        completed = merge(fx, follow, "integrate follow")
        self.assertEqual(completed.returncode, 0, report(completed))
        self.assertEqual(fx.log_count(), 3)

    def test_runs_the_pinned_check_through_mise_and_never_pushes(self):
        fx, source = self.feature_fixture()
        env = default_env()
        env["MERGE_STUB_SENTINEL_DIR"] = str(fx.root / "tmp" / "stub")
        completed = merge(fx, source, "recorded check", env=env)
        self.assertEqual(completed.returncode, 0, report(completed))
        self.assertIn("mise exec just -- just check", completed.stdout)
        self.assertEqual(fx.git("remote").stdout.strip(), "", "no remote is configured, so nothing could be pushed")


class StatusTests(MergeLockTest):
    def test_status_is_idle_on_a_clean_primary_worktree(self):
        fx = self.fixture()
        completed = status(fx)
        self.assertEqual(completed.returncode, 0, report(completed))
        for expected in ("worktree: primary", "branch: main", "lock: free", "marker: none", "state: idle"):
            self.assertIn(expected, lines(completed))
        self.assertFalse((fx.root / ".git" / LOCK_FILE).exists(), "status must not create the lock file")

    def test_status_reports_a_held_lock_and_active_attempt_without_flagging_recovery(self):
        fx, source = self.feature_fixture()
        env, sdir = sentinel_env(fx, "stub-hold", stub_mode="sleep", sleep=6)
        bg = Background(self, fx, source, "held integration", env)
        wait_until((sdir / "started").exists, what="the check to start")
        completed = status(fx)
        self.assertEqual(completed.returncode, 0, report(completed))
        for expected in ("lock: held", "marker: active", "state: integration in progress", "phase: checking"):
            self.assertIn(expected, lines(completed))
        out = bg.output()
        self.assertEqual(bg.proc.returncode, 0, out)
        self.assertIn("state: idle", lines(status(fx)))

    def test_status_fails_outside_any_repository(self):
        nowhere = RUN_ROOT / "nowhere"
        nowhere.mkdir()
        (nowhere / "plain.txt").write_text("not a repository\n", encoding="utf-8")
        completed = run_lock(["status"], nowhere)
        self.assertEqual(completed.returncode, 1)
        self.assertIn("Git repository", completed.stderr)

    def test_status_describes_a_bare_repository_and_merge_refuses_it(self):
        bare = RUN_ROOT / "bare.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], env=BASE_ENV, check=True, capture_output=True)
        completed = run_lock(["status"], bare)
        self.assertEqual(completed.returncode, 0, report(completed))
        self.assertIn("worktree: bare", lines(completed))
        completed = run_lock(["merge", "0" * 40, "message"], bare, env=default_env())
        self.assertEqual(completed.returncode, 4, report(completed))
        self.assertIn("bare", completed.stderr)
        self.assertFalse((bare / MARKER_FILE).exists())


class ArgumentSafetyTests(MergeLockTest):
    def test_rejects_abbreviated_object_id(self):
        fx, source = self.feature_fixture()
        self.assert_refused_without_change(fx, merge(fx, source[:7], "message"), 1, "full commit object ID", clean=True)

    def test_rejects_non_hexadecimal_object_id(self):
        fx, _ = self.feature_fixture()
        self.assert_refused_without_change(fx, merge(fx, "z" * 40, "message"), 1, "full commit object ID", clean=True)

    def test_rejects_branch_name_as_source(self):
        fx, _ = self.feature_fixture()
        self.assert_refused_without_change(fx, merge(fx, "feature", "message"), 1, "full commit object ID", clean=True)

    def test_rejects_unknown_object_id(self):
        fx, _ = self.feature_fixture()
        self.assert_refused_without_change(fx, merge(fx, "1" * 40, "message"), 4, "not a commit object", clean=True)

    def test_rejects_blank_message(self):
        fx, source = self.feature_fixture()
        self.assert_refused_without_change(fx, merge(fx, source, "   "), 1, "MESSAGE", clean=True)

    def test_rejects_extra_arguments(self):
        fx, source = self.feature_fixture()
        completed = run_lock(["merge", source, "message", "extra"], fx.root, env=default_env())
        self.assert_refused_without_change(fx, completed, 1, "unrecognized", clean=True)

    def test_rejects_malformed_attempt_id(self):
        fx = self.fixture()
        completed = clear_lock(fx, "not-an-id!")
        self.assertEqual(completed.returncode, 1, report(completed))
        self.assertIn("ATTEMPT_ID", completed.stderr)

    def test_message_is_committed_verbatim_without_shell_evaluation(self):
        fx, source = self.feature_fixture()
        pwned = [fx.root / "pwned1", fx.root / "pwned2"]
        message = f"squash $(touch {pwned[0]}); `touch {pwned[1]}`; rm -rf / && echo done"
        completed = merge(fx, source, message)
        self.assertEqual(completed.returncode, 0, report(completed))
        for path in pwned:
            self.assertFalse(path.exists(), f"{path.name} must not be created")
        self.assertEqual(fx.git("log", "-1", "--format=%B").stdout.strip(), message)
        self.assertTrue(fx.is_clean())


class TargetRefusalTests(MergeLockTest):
    def test_refuses_linked_worktree_but_reports_its_status(self):
        fx, source = self.feature_fixture()
        linked = fx.add_worktree("topic")
        completed = run_lock(["merge", source, "message"], linked, env=default_env())
        self.assertEqual(completed.returncode, 4, report(completed))
        self.assertIn("primary worktree", completed.stderr)
        self.assertIsNone(fx.marker())
        self.assertIn("worktree: linked", lines(run_lock(["status"], linked)))

    def test_refuses_detached_head(self):
        fx, source = self.feature_fixture()
        fx.git("checkout", "-q", "--detach", "HEAD")
        self.assert_refused_without_change(fx, merge(fx, source, "message"), 4, "detached")

    def test_refuses_other_branch(self):
        fx, source = self.feature_fixture()
        fx.git("checkout", "-q", "-b", "other")
        self.assert_refused_without_change(fx, merge(fx, source, "message"), 4, "checked-out branch is 'other'")

    def test_refuses_modified_tracked_file(self):
        fx, source = self.feature_fixture()
        fx.append("README.md", "local edit\n")
        completed = merge(fx, source, "message")
        self.assertEqual(completed.returncode, 4, report(completed))
        self.assertIn("not clean", completed.stderr)
        self.assertIsNone(fx.marker())
        self.assertIn("local edit", fx.read("README.md"), "the local edit is preserved")

    def test_refuses_untracked_non_ignored_file(self):
        fx, source = self.feature_fixture()
        fx.write("stray.txt", "stray\n")
        completed = merge(fx, source, "message")
        self.assertEqual(completed.returncode, 4, report(completed))
        self.assertIn("not clean", completed.stderr)
        self.assertIsNone(fx.marker())
        self.assertTrue((fx.root / "stray.txt").exists())

    def test_allows_untracked_files_under_ignored_tmp(self):
        fx, source = self.feature_fixture()
        fx.write("tmp/scratch/note.txt", "scratch\n")
        fx.write("ignored/artifact.bin", "ignored\n")
        completed = merge(fx, source, "message")
        self.assertEqual(completed.returncode, 0, report(completed))

    def test_refuses_merge_in_progress(self):
        fx, source = self.feature_fixture()
        (fx.root / ".git" / "MERGE_HEAD").write_text(source + "\n", encoding="utf-8")
        completed = merge(fx, source, "message")
        self.assertEqual(completed.returncode, 4, report(completed))
        self.assertIn("MERGE_HEAD", completed.stderr)
        self.assertIsNone(fx.marker())

    def test_refuses_rebase_in_progress(self):
        fx, source = self.feature_fixture()
        (fx.root / ".git" / "rebase-apply").mkdir()
        completed = merge(fx, source, "message")
        self.assertEqual(completed.returncode, 4, report(completed))
        self.assertIn("rebase-apply", completed.stderr)
        self.assertIsNone(fx.marker())

    def test_refuses_source_already_reachable_from_main(self):
        fx, _ = self.feature_fixture()
        base = fx.head()
        self.assert_refused_without_change(fx, merge(fx, base, "message"), 4, "already reachable", clean=True)

    def test_refuses_git_environment_overrides_on_merge_and_clear(self):
        fx, source = self.feature_fixture()
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
            env = default_env()
            env[key] = str(fx.root / ".git")
            self.assert_refused_without_change(fx, merge(fx, source, "message", env=env), 1, key, clean=True)
            env = dict(BASE_ENV)
            env[key] = str(fx.root / ".git")
            completed = clear_lock(fx, "0" * 24, env=env)
            self.assertEqual(completed.returncode, 1, report(completed))
            self.assertIn(key, completed.stderr)

    def test_submodule_ignore_configuration_cannot_mask_dirt(self):
        fx, source = self.feature_fixture()
        sub = fx.root / "sub"
        sub.mkdir()
        fx.git("init", "-q", cwd=sub)
        for key, value in (("user.name", "Sub"), ("user.email", "sub@example.invalid")):
            fx.git("config", key, value, cwd=sub)
        (sub / "file.txt").write_text("one\n", encoding="utf-8")
        fx.git("add", "-A", cwd=sub)
        fx.git("commit", "-q", "-m", "one", cwd=sub)
        gitlink = fx.sha("HEAD", cwd=sub)
        fx.write(".gitmodules", '[submodule "sub"]\n\tpath = sub\n\turl = ./sub\n')
        fx.git("update-index", "--add", "--cacheinfo", f"160000,{gitlink},sub")
        fx.git("add", "-A")
        fx.git("commit", "-q", "-m", "add submodule")
        (sub / "file.txt").write_text("two\n", encoding="utf-8")
        fx.git("add", "-A", cwd=sub)
        fx.git("commit", "-q", "-m", "two", cwd=sub)
        fx.git("config", "submodule.sub.ignore", "all")
        self.assertEqual(fx.git("status", "--porcelain=v1").stdout, "", "plain status is masked by config")
        self.assertIn("sub", fx.git("status", "--porcelain=v1", "--ignore-submodules=none").stdout)
        completed = merge(fx, source, "message")
        self.assertEqual(completed.returncode, 4, report(completed))
        self.assertIn("not clean", completed.stderr)
        self.assertIsNone(fx.marker())


class ContentionTests(MergeLockTest):
    def test_lock_serializes_primary_and_linked_worktrees_of_one_clone(self):
        fx, source = self.feature_fixture()
        linked = fx.add_worktree("topic")
        env, sdir = sentinel_env(fx, "stub-hold", stub_mode="sleep", sleep=6)
        bg = Background(self, fx, source, "first integration", env)
        wait_until((sdir / "started").exists, what="the first integration to hold the lock")

        second = merge(fx, source, "second integration", timeout=60)
        self.assertEqual(second.returncode, 2, report(second))
        self.assertIn("holds the local merge lock", second.stderr)

        third = run_lock(["merge", source, "third integration"], linked, env=default_env(), timeout=60)
        self.assertEqual(third.returncode, 2, report(third))
        self.assertIn("holds the local merge lock", third.stderr)

        out = bg.output()
        self.assertEqual(bg.proc.returncode, 0, out)
        self.assertEqual(fx.log_count(), 2, "only the first integration committed")
        self.assertIsNone(fx.marker())
        self.assertIn("state: idle", lines(status(fx)))

    def test_independent_clones_do_not_share_the_lock(self):
        fx_a, source_a = self.feature_fixture("clone-a")
        fx_b, source_b = self.feature_fixture("clone-b")
        env, sdir = sentinel_env(fx_a, "stub-hold", stub_mode="sleep", sleep=5)
        bg = Background(self, fx_a, source_a, "clone A integration", env)
        wait_until((sdir / "started").exists, what="clone A to hold its lock")

        completed = merge(fx_b, source_b, "clone B integration", timeout=60)
        self.assertEqual(completed.returncode, 0, report(completed))
        self.assertEqual(fx_b.log_count(), 2)
        self.assertIsNotNone(fx_a.marker(), "clone A is still integrating")

        out = bg.output()
        self.assertEqual(bg.proc.returncode, 0, out)
        self.assertEqual(fx_a.log_count(), 2)


class PreservationTests(MergeLockTest):
    def test_conflict_preserves_checkout_and_marker_until_recovered(self):
        fx = self.fixture()
        source = fx.branch("conflicty", {"README.md": "feature version\n"}, "feature change")
        fx.commit({"README.md": "main version\n"}, "main change")
        head_before = fx.head()

        completed = merge(fx, source, "integrate conflict")
        self.assertEqual(completed.returncode, 5, report(completed))
        self.assertIn("squash merge failed", completed.stderr)
        marker = fx.marker()
        self.assertIsNotNone(marker)
        self.assertEqual(marker["phase"], "merging")
        self.assertEqual(fx.head(), head_before, "no commit was made")
        self.assertTrue(fx.git("ls-files", "-u").stdout.strip(), "conflicted entries are preserved")
        self.assertIn("feature version", fx.read("README.md"), "the checkout is preserved")

        current = status(fx)
        self.assertEqual(current.returncode, 3, report(current))
        for expected in ("lock: free", "marker: active", f"id: {marker['id']}"):
            self.assertIn(expected, lines(current))
        self.assertIn("state: interrupted integration", current.stdout)
        self.assertIn("recovery required", current.stdout)

        refused = clear_lock(fx, marker["id"])
        self.assertEqual(refused.returncode, 4, report(refused))
        self.assertIn("not clean", refused.stderr)
        self.assertIsNotNone(fx.marker())

        self.recover(fx, marker["id"])
        good = fx.branch("good", {"good.txt": "good\n"}, "good change")
        completed = merge(fx, good, "integrate good")
        self.assertEqual(completed.returncode, 0, report(completed))

    def test_check_failure_preserves_staged_squash_without_commit(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        env = env_for([ensure_stub()], stub_mode="fail")
        completed = merge(fx, source, "should not commit", env=env)
        self.assertEqual(completed.returncode, 5, report(completed))
        self.assertIn("'just check' failed", completed.stderr)
        marker = fx.marker()
        self.assertEqual(marker["phase"], "checking")
        self.assertEqual(fx.head(), head_before)
        self.assertEqual(sorted(fx.staged_files()), ["README.md", "feature.txt"])
        log = fx.root / "tmp" / "merge-local" / f"{marker['id']}.log"
        self.assertTrue(log.exists(), "diagnostics are written under the ignored tmp/")
        self.assertIn("stub check failure", log.read_text(encoding="utf-8"))
        self.recover(fx, marker["id"])

    def test_abnormal_child_termination_preserves_marker(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        env = env_for([ensure_stub()], stub_mode="selfkill")
        completed = merge(fx, source, "abnormal check", env=env)
        self.assertEqual(completed.returncode, 5, report(completed))
        self.assertIn("signal", completed.stderr)
        self.assertEqual(fx.head(), head_before)
        self.assertEqual(fx.marker()["phase"], "checking")
        self.assertEqual(status(fx).returncode, 3)
        self.recover(fx, fx.marker()["id"])

    def test_missing_check_command_is_refused_before_mutation(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        git_only = RUN_ROOT / "git-only"
        git_only.mkdir()
        os.symlink(shutil.which("git"), git_only / "git")
        env = dict(BASE_ENV)
        env["PATH"] = str(git_only)
        completed = merge(fx, source, "no mise available", env=env)
        self.assert_refused_without_change(fx, completed, 4, "not found on PATH", clean=True)
        self.assertEqual(fx.head(), head_before)

    def test_squash_refuses_to_overwrite_ignored_files(self):
        fx = self.fixture()
        source = fx.branch("feature", {"ignored/artifact.txt": "tracked content\n"}, "track artifact", force=True)
        # The ignored, untracked file must exist on main when the merge runs;
        # writing it before branch() would let the branch checkout remove it.
        fx.write("ignored/artifact.txt", "precious local content\n")
        completed = merge(fx, source, "integrate artifact")
        self.assert_refused_without_change(fx, completed, 4, "overlap ignored path", clean=True)
        self.assertEqual(fx.read("ignored/artifact.txt"), "precious local content\n")

    def test_three_way_squash_preserves_ignored_files(self):
        fx = self.fixture()
        source = fx.branch("feature", {"ignored/artifact.txt": "tracked content\n"}, force=True)
        main = fx.commit({"main-only.txt": "main diverged\n"}, "diverge")
        fx.write("ignored/artifact.txt", "precious local content\n")
        completed = merge(fx, source, "integrate artifact")
        self.assert_refused_without_change(fx, completed, 4, "overlap ignored path", clean=True)
        self.assertEqual(fx.head(), main)
        self.assertEqual(fx.read("ignored/artifact.txt"), "precious local content\n")

    def test_clear_without_marker_is_refused(self):
        fx = self.fixture()
        completed = clear_lock(fx, "0" * 24)
        self.assertEqual(completed.returncode, 4, report(completed))
        self.assertIn("no active attempt marker", completed.stderr)


class CheckIntegrityTests(MergeLockTest):
    """The staged tree that was checked must be exactly what gets committed."""

    def test_check_leaving_an_unstaged_change_is_rejected(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        env = env_for([ensure_stub()], stub_mode="dirty-tracked", target=fx.root / "README.md")
        completed = merge(fx, source, "dirty check", env=env)
        self.assertEqual(completed.returncode, 5, report(completed))
        self.assertIn("unstaged changes after the check", completed.stderr)
        self.assertEqual(fx.head(), head_before)
        self.assertEqual(fx.marker()["phase"], "checking")
        self.recover(fx, fx.marker()["id"])

    def test_check_staging_extra_files_is_rejected(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        env = env_for([ensure_stub()], stub_mode="stage-extra", target=fx.root / "extra.txt")
        completed = merge(fx, source, "staging check", env=env)
        self.assertEqual(completed.returncode, 5, report(completed))
        self.assertIn("staged tree changed during the check", completed.stderr)
        self.assertEqual(fx.head(), head_before)
        self.assertIn("extra.txt", fx.staged_files(), "what the check staged stays visible for diagnosis")
        self.recover(fx, fx.marker()["id"])
        self.assertFalse((fx.root / "extra.txt").exists(), "reset --hard removed the formerly staged file")

    def test_check_leaving_an_untracked_file_is_rejected(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        stray = fx.root / "check-stray.txt"
        env = env_for([ensure_stub()], stub_mode="untracked-extra", target=stray)
        completed = merge(fx, source, "untracked check", env=env)
        self.assertEqual(completed.returncode, 5, report(completed))
        self.assertIn("untracked non-ignored files appeared", completed.stderr)
        self.assertEqual(fx.head(), head_before)
        stray.unlink()
        self.recover(fx, fx.marker()["id"])

    def test_check_moving_head_is_rejected(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        env = env_for([ensure_stub()], stub_mode="commit-during-check")
        completed = merge(fx, source, "moving check", env=env)
        self.assertEqual(completed.returncode, 5, report(completed))
        self.assertIn("HEAD moved during the check", completed.stderr)
        self.assertIsNotNone(fx.marker())
        self.recover(fx, fx.marker()["id"], rev=head_before)

    def test_pre_commit_hook_staging_additions_is_rejected(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        install_hook(fx, "pre-commit", "echo hook-staged > hook-staged.txt\ngit add -- hook-staged.txt\n")
        completed = merge(fx, source, "hook stages")
        self.assertEqual(completed.returncode, 5, report(completed))
        self.assertIn("committed tree differs from the tree verified by 'just check'", completed.stderr)
        self.assertNotEqual(fx.head(), head_before, "the commit exists but is not trusted")
        self.assertIsNotNone(fx.marker())
        self.recover(fx, fx.marker()["id"], rev=head_before)
        self.assertFalse((fx.root / "hook-staged.txt").exists())

    def test_commit_hook_leaving_the_worktree_dirty_retains_marker(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        install_hook(fx, "pre-commit", "echo hook-touched > hook-touched.txt\n")
        completed = merge(fx, source, "hook dirties")
        self.assertEqual(completed.returncode, 5, report(completed))
        self.assertIn("not clean afterwards", completed.stderr)
        self.assertNotEqual(fx.head(), head_before, "the commit itself was created")
        marker = fx.marker()
        self.assertIsNotNone(marker)
        refused = clear_lock(fx, marker["id"])
        self.assertEqual(refused.returncode, 4, report(refused))
        self.assertIn("not clean", refused.stderr)
        (fx.root / "hook-touched.txt").unlink()
        completed = clear_lock(fx, marker["id"])
        self.assertEqual(completed.returncode, 0, report(completed))
        self.assertIn("state: idle", lines(status(fx)))


class InterruptedIntegrationTests(MergeLockTest):
    def test_sigkill_while_a_controlled_child_can_still_mutate_fails_closed(self):
        fx, source = self.feature_fixture()
        scratch = fx.root / "tmp" / "child-mutations.txt"
        env, sdir = sentinel_env(fx, "stub-killed", stub_mode="mutate-sleep", sleep=60, mutate=scratch)
        head_before = fx.head()
        bg = Background(self, fx, source, "interrupted integration", env)
        wait_until((sdir / "started").exists, what="the controlled child to start")
        wait_until(lambda: scratch.exists() and "before sleep" in scratch.read_text(encoding="utf-8"), what="the child's first mutation")
        marker = fx.marker()
        self.assertIsNotNone(marker, "the marker is persisted before the child can mutate")

        os.kill(bg.proc.pid, signal.SIGKILL)
        bg.proc.wait(timeout=10)
        self.assertEqual(bg.proc.returncode, -signal.SIGKILL)

        child = stub_pid(sdir)
        self.assertTrue(pid_alive(child), "the controlled child outlives its supervisor")
        current = status(fx)
        self.assertEqual(current.returncode, 3, report(current))
        for expected in ("lock: free", "marker: active"):
            self.assertIn(expected, lines(current))
        self.assertIn("state: interrupted integration", current.stdout)
        self.assertIn("recovery required", current.stdout)
        self.assertEqual(sorted(fx.staged_files()), ["README.md", "feature.txt"], "the squash is still staged")

        refused = merge(fx, source, "second integration", timeout=60)
        self.assertEqual(refused.returncode, 3, report(refused))
        self.assertIn("active attempt marker", refused.stderr)
        self.assertIn("refusing to mutate", refused.stderr)
        self.assertEqual(fx.head(), head_before)

        os.kill(child, signal.SIGKILL)
        with contextlib.suppress(AssertionError):
            wait_until(lambda: not pid_alive(child), timeout=10, what="the child to die")

        # Operator-supervised recovery, refusing at each wrong step.
        mismatch = clear_lock(fx, "deadbeefdeadbeefdeadbeef")
        self.assertEqual(mismatch.returncode, 4, report(mismatch))
        self.assertIn("attempt ID mismatch", mismatch.stderr)
        self.assertIsNotNone(fx.marker())

        dirty = clear_lock(fx, marker["id"])
        self.assertEqual(dirty.returncode, 4, report(dirty))
        self.assertIn("not clean", dirty.stderr, "clear requires the checkout to be resolved first")

        fx.reset_hard()
        cleared = clear_lock(fx, marker["id"])
        self.assertEqual(cleared.returncode, 0, report(cleared))
        self.assertIn("state: idle", lines(status(fx)))

        again = fx.branch("again", {"again.txt": "again\n"}, "another feature")
        completed = merge(fx, again, "integrate again")
        self.assertEqual(completed.returncode, 0, report(completed))
        self.assertEqual(fx.log_count(), 2)

    def test_ordinary_cancellation_signals_and_waits_for_the_child_group(self):
        fx, source = self.feature_fixture()
        head_before = fx.head()
        env, sdir = sentinel_env(fx, "stub-cancel", stub_mode="sleep", sleep=30)
        bg = Background(self, fx, source, "cancelled integration", env)
        wait_until((sdir / "started").exists, what="the check to start")
        child = stub_pid(sdir)

        bg.proc.send_signal(signal.SIGINT)
        out = bg.output(timeout=60)
        self.assertEqual(bg.proc.returncode, 130, out)
        self.assertIn("cancelled by signal", out)
        self.assertFalse(pid_alive(child), "the controlled child was signalled and waited for")
        self.assertFalse((sdir / "finished").exists(), "the child did not run to completion")
        self.assertEqual(fx.head(), head_before)
        marker = fx.marker()
        self.assertIsNotNone(marker)
        self.assertEqual(status(fx).returncode, 3)
        self.assertTrue((fx.root / "tmp" / "merge-local" / f"{marker['id']}.log").exists())
        self.recover(fx, marker["id"])


def _environment_line() -> str:
    git_version = subprocess.run(["git", "--version"], capture_output=True, text=True).stdout.strip()
    return f"{sys.platform}, Python {sys.version.split()[0]}, {git_version}; scratch: {RUN_ROOT}"


def main(argv: list) -> int:
    print(_environment_line(), flush=True)
    if fcntl is None:  # pragma: no cover
        print("SKIP: fcntl is unavailable on this platform", file=sys.stderr)
        return 0
    patterns = [arg for arg in argv[1:] if not arg.startswith("-")]
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(sys.modules[__name__])
    if patterns:
        keep = unittest.TestSuite()
        stack = [suite]
        while stack:
            item = stack.pop()
            if isinstance(item, unittest.TestSuite):
                stack.extend(item)
            elif any(pattern in item.id() for pattern in patterns):
                keep.addTest(item)
        suite = keep
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        shutil.rmtree(RUN_ROOT, ignore_errors=True)
        print(f"all {result.testsRun} tests passed; scratch removed: {RUN_ROOT}")
        return 0
    print(f"failures kept for inspection: {RUN_ROOT}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
