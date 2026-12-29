"""Integration tests against temporary Git repositories, without a live Rex app."""
from contextlib import contextmanager
import json
import os
import runpy
from unittest.mock import patch, MagicMock
from pathlib import Path
import subprocess
import tempfile
import unittest

HELPER = Path(__file__).resolve().parents[1] / ".config/rex/rex-worktree"


class WorktreeTests(unittest.TestCase):
    jobs = [("codex", "feat/ui-codex", "/bin/codex"),
            ("claude", "feat/ui-claude", "/bin/claude")]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "demo repo"
        self.root.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=Tester", "-c", "user.email=test@example.org",
                 "commit", "-qm", "initial", "--allow-empty")
        self.git("branch", "feature/foo")
        env = patch.dict(os.environ, self.env)
        env.start()
        self.addCleanup(env.stop)
        self.w = runpy.run_path(str(HELPER))["panel"].__globals__

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.root, *args], env=self.env, text=True).strip()

    def run_helper(self, *args, cwd=None, fail=False):
        result = subprocess.run([HELPER, cwd or self.root, *args], capture_output=True,
                                text=True, env=self.env)
        if fail:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.rstrip("\n")

    @patch("builtins.print")
    def test_batch_from_linked_checkout(self, output):
        source = self.home / "linked"
        self.git("worktree", "add", "-q", "--detach", str(source))
        self.git("-C", source, "-c", "user.name=T", "-c", "user.email=t@example.org",
                 "commit", "-qm", "linked commit", "--allow-empty")
        (source / ".env").write_text("local")
        (source / "src").mkdir()
        calls = []

        def rex(*args):
            if args[0] == "ls":
                return '{"sessions":[]}'
            calls.append(args)
            if args[0] == "new":
                return json.dumps({"session_id": "id-" + args[1]})

        with patch.dict(self.w, rex=rex), patch("builtins.input", return_value="y"):
            first = self.w["launch_agents"](source / "src", self.jobs)
        self.assertEqual(first, ("id-demo repo-feat/ui-codex", "demo repo-feat/ui-codex"))
        for index, (key, branch, exe) in enumerate(self.jobs):
            target = self.root / ".worktrees" / ("feat~ui-" + key)
            label = "demo repo-" + branch
            self.assertEqual(self.git("-C", target, "rev-parse", "HEAD"),
                             self.git("-C", source, "rev-parse", "HEAD"))
            self.assertEqual(self.git("-C", target, "branch", "--show-current"), branch)
            self.assertFalse((target / ".env").exists())
            self.assertEqual(calls[2 * index], ("new", label, "--cwd", str(target), "--json"))
            self.assertEqual(calls[2 * index + 1], ("window", "new", "-s", "id-" + label,
                                                     "--cwd", str(target), "--json", "--", exe))

    @patch("builtins.print")
    def test_batch_revalidates_before_any_creation(self, output):
        launch = self.w["launch_agents"]
        with patch.dict(self.w, sessions=lambda: {}):
            with patch("builtins.input", return_value="n"):
                self.assertIsNone(launch(self.root, self.jobs))

            def change_head(prompt):
                self.git("-c", "user.name=T", "-c", "user.email=t@example.org",
                         "commit", "-qm", "changed", "--allow-empty")
                return "yes"

            with patch("builtins.input", side_effect=change_head), self.assertRaises(ValueError):
                launch(self.root, self.jobs)
            self.git("branch", "feat/ui-claude")
            with patch("builtins.input", return_value="y"), self.assertRaises(ValueError):
                launch(self.root, self.jobs)
        self.assertFalse((self.root / ".worktrees").exists())
        self.assertFalse(self.git("branch", "--list", "feat/ui-codex"))

    @patch("builtins.print")
    def test_batch_rejects_live_session_for_missing_checkout(self, output):
        target = self.root / ".worktrees/feat~ui-claude"
        self.w["session_file"](target).write_text("stale\n")
        with patch.dict(self.w, sessions=lambda: {"stale": "old"}), patch("builtins.input", return_value="y"):
            with self.assertRaisesRegex(ValueError, "Rex"):
                self.w["launch_agents"](self.root, self.jobs)
        self.assertFalse((self.root / ".worktrees").exists())

    @patch("builtins.print")
    def test_batch_keeps_work_on_partial_failure(self, output):
        rex = MagicMock(side_effect=['{"sessions":[]}', '{"session_id":"first"}',
                                     "ok", ValueError("offline")])
        with patch.dict(self.w, rex=rex), patch("builtins.input", return_value="yes"):
            with self.assertRaisesRegex(ValueError, "feat/ui-claude.*1/2"):
                self.w["launch_agents"](self.root, self.jobs)
        for key, _, _ in self.jobs:
            self.assertTrue((self.root / ".worktrees" / ("feat~ui-" + key) / ".git").exists())

    def test_dispatch_matches_roots_and_rejects_ambiguous_sessions(self):
        sub = self.root / "src"
        sub.mkdir()
        other = self.home / "other" / self.root.name
        other.mkdir(parents=True)
        self.git("-C", other, "init", "-q")
        paths = {"session:caller": sub, "session:second": self.root, "session:other": other}

        def rex(*args):
            if args[0] == "ls":
                return json.dumps({"sessions": [dict(session_id=sid, label=sid) for sid in paths]})
            if args[:2] == ("block", "inspect"):
                return json.dumps(dict(session_id="session:caller"))
            if args[:2] == ("block", "ls"):
                return json.dumps(dict(blocks=[dict(block_id="block:" + args[3].split(":")[1])]))
            self.assertEqual(args[:3], ("block", "call", "process"))
            return json.dumps(dict(foreground=dict(cwd=str(paths[args[4]]))))

        def target(path):
            result = {}
            self.w["dispatch_target"](path, result)
            return result["session_id"]

        with patch.dict(self.w, rex=rex), patch.dict(os.environ, REX_BLOCK="block:caller"):
            self.assertEqual(target(self.root), "session:caller")
            self.assertEqual(target(other), "session:other")
            os.environ.pop("REX_BLOCK")
            with self.assertRaisesRegex(ValueError, "多个会话"):
                target(sub)
            self.w["session_file"](self.root).write_text("session:second")
            self.assertEqual(target(sub), "session:second")
            paths["session:second"] = other
            self.assertEqual(target(sub), "session:caller")

    def test_dispatch_base_preview_and_duplicate(self):
        dispatch = self.w["dispatch_checkout"]
        base = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/stable", base)
        self.git("-c", "user.name=T", "-c", "user.email=t@example.org",
                 "commit", "-qm", "advance", "--allow-empty")
        result = {}
        args = (self.root, "task/foo", "origin/stable", False, result)
        dispatch(*args, True)
        self.assertEqual(result["commit"], base)
        self.assertFalse((self.root / ".worktrees").exists())
        self.assertFalse((self.home / ".cache").exists())
        rex = MagicMock(return_value='{"sessions":[]}')
        with patch.dict(self.w, rex=rex):
            dispatch(*args, False)
            with self.assertRaises(ValueError):
                dispatch(self.root, "task/foo", None, False, {}, False)
            reused = {}
            dispatch(self.root, "task/foo", None, True, reused, False)
            self.assertTrue(reused["reuse_checkout"])
            self.assertEqual(reused["worktree"], result["worktree"])
        target = self.root / ".worktrees/task~foo"
        self.assertEqual(result["worktree"], str(target))
        self.assertNotIn("session_id", result)
        self.assertEqual(result["label"], "demo repo-task/foo")
        self.assertEqual(self.git("-C", target, "rev-parse", "HEAD"), base)
        rex.assert_called_once_with("ls", "--json")

    def test_dispatch_existing_branch_and_remote_ambiguity(self):
        dispatch = self.w["dispatch_checkout"]
        self.git("remote", "add", "origin", str(self.home / "unused"))
        self.git("update-ref", "refs/remotes/origin/feat/demo", "HEAD")
        self.git("update-ref", "refs/remotes/other/feat/demo", "HEAD")
        for branch in ("feat/demo", "missing", "../bad"):
            with self.assertRaises(ValueError):
                dispatch(self.root, branch, None, True, {}, True)
        self.git("update-ref", "-d", "refs/remotes/other/feat/demo")
        for branch, source in (("feature/foo", "refs/heads/feature/foo"),
                               ("feat/demo", "refs/remotes/origin/feat/demo")):
            result = {}
            rex = MagicMock(return_value='{"sessions":[]}')
            with patch.dict(self.w, rex=rex):
                dispatch(self.root, branch, None, True, result, False)
            self.assertEqual(result["source"], source)
            self.assertEqual(self.git("-C", result["worktree"], "branch", "--show-current"), branch)
        self.assertEqual(self.git("rev-parse", "--symbolic-full-name", "feat/demo@{u}"),
                         "refs/remotes/origin/feat/demo")

    def test_list_and_checkout_from_subdirectory(self):
        subdir = self.root / "src"
        subdir.mkdir()
        listing = self.run_helper(cwd=subdir)
        self.assertIn("refs/heads/feature/foo\tfeature/foo\tLocal", listing)
        self.assertIn("refs/heads/main\tmain\tChecked out", listing)
        self.assertFalse((self.root / ".worktrees").exists())
        info = self.run_helper("refs/heads/feature/foo", cwd=subdir)
        target, label, cache = info.split("\t")
        self.assertEqual(Path(target), self.root / ".worktrees/feature~foo")
        self.assertEqual(label, "demo repo-feature/foo")
        self.assertTrue(Path(cache).is_relative_to(self.home))
        self.assertEqual(self.git("-C", target, "branch", "--show-current"), "feature/foo")
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertEqual(self.git("status", "--porcelain", "--", ".worktrees"), "")
        self.assertFalse((self.root / ".gitignore").exists())
        self.assertEqual(self.run_helper("refs/heads/feature/foo"), info)
        self.git("branch", "second")
        self.assertEqual(self.run_helper("refs/heads/second", cwd=target).split("\t")[0],
                         str(self.root / ".worktrees/second"))

    def test_flat_paths_keep_similar_branch_names_distinct(self):
        names = ("feature/foo", "feature-foo", "feature/foo-bar/test")
        for name in names[1:]:
            self.git("branch", name)
        targets = [Path(self.run_helper("refs/heads/" + name).split("\t")[0]) for name in names]
        self.assertEqual([p.name for p in targets], ["feature~foo", "feature-foo", "feature~foo-bar~test"])
        self.assertTrue(all(p.parent == self.root / ".worktrees" for p in targets))

    def test_reuse_existing_nested_checkout(self):
        old = self.root / ".worktrees/feature/foo"
        self.git("worktree", "add", "-q", str(old), "feature/foo")
        self.assertEqual(self.run_helper("refs/heads/feature/foo").split("\t")[0], str(old))
        self.assertFalse((self.root / ".worktrees/feature~foo").exists())

    def test_remote_only_and_conflicting_local(self):
        self.git("remote", "add", "origin", str(self.root))
        for branch in ("fix/test", "feature/foo"):
            self.git("update-ref", "refs/remotes/origin/" + branch, "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/fix/test")
        self.assertNotIn("origin/HEAD", self.run_helper())
        ref = "refs/remotes/origin/fix/test"
        self.assertIn(ref, self.run_helper())
        info = self.run_helper(ref)
        self.assertEqual(info.split("\t")[0], str(self.root / ".worktrees/fix~test"))
        self.assertEqual(info.split("\t")[1], "demo repo-fix/test")
        self.assertEqual(self.git("rev-parse", "--symbolic-full-name", "fix/test@{upstream}"), ref)
        self.assertEqual(self.run_helper(ref), info)
        self.assertIn("upstream", self.run_helper("refs/remotes/origin/feature/foo", fail=True))

    def test_existing_checkout_and_stale_selection(self):
        self.assertEqual(self.run_helper("refs/heads/main").split("\t")[0], str(self.root))
        other = self.home / "other"
        self.git("worktree", "add", str(other), "feature/foo")
        self.assertEqual(self.run_helper("refs/heads/feature/foo").split("\t")[0], str(other))
        self.run_helper("refs/heads/missing", fail=True)
        self.run_helper(cwd=self.home, fail=True)
        self.assertFalse((self.root / ".worktrees").exists())

    def test_redirect_and_occupied_directory_are_untouched(self):
        folder = self.root / ".worktrees"
        folder.symlink_to(self.home, target_is_directory=True)
        self.run_helper("refs/heads/feature/foo", fail=True)
        self.assertFalse((self.home / "feature~foo").exists())
        folder.unlink()
        occupied = folder / "feature~foo"
        occupied.mkdir(parents=True)
        (occupied / "keep").write_text("original")
        self.run_helper("refs/heads/feature/foo", fail=True)
        self.assertEqual((occupied / "keep").read_text(), "original")

    def test_new_branch_from_remote_and_cancel_preview(self):
        ref = "refs/remotes/origin/base"
        self.git("update-ref", ref, "HEAD")
        self.git("-c", "user.name=T", "-c", "user.email=t@example.org",
                 "commit", "-qm", "advance", "--allow-empty")
        args = (self.root, *self.w["branches"](self.root), ref)
        planned = self.w["checkout"](*args, preview=True)
        self.assertFalse(planned.exists())
        target, label = self.w["checkout"](*args, "new/topic/sub")
        self.assertEqual(label, "demo repo-new/topic/sub")
        self.assertEqual(target.name, "new~topic~sub")
        self.assertEqual(self.git("-C", target, "rev-parse", "HEAD"), self.git("rev-parse", ref))
        for bad in ("main", "../wrong", "-f", "@{-1}"):
            with self.assertRaises(ValueError):
                self.w["checkout"](*args, bad)

    def test_detached_checkout_is_visible_and_protected(self):
        target = self.home / "detached"
        self.git("worktree", "add", "-q", "--detach", str(target), "HEAD")
        ref = next(k for k in self.w["branches"](self.root)[1] if k.startswith("detached/"))
        self.assertEqual(self.run_helper(ref).split("\t")[0], str(target))
        with self.assertRaises(ValueError):
            self.w["remove_checkout"](self.root, ref, target)

    def test_order_and_agent_attribution(self):
        target = Path(self.run_helper("refs/heads/feature/foo").split("\t")[0])
        self.git("branch", "aaa")
        (target / "change").touch()
        real_run = subprocess.run
        snapshots = []

        def simulate_fzf(argv, **kwargs):
            if argv[0] != "fzf":
                return real_run(argv, **kwargs)
            self.assertIn("--track", argv)
            self.assertIn("--preview-window=right:42%:wrap", argv)
            self.assertIn('"$WT_INPUT" {1}', argv[argv.index("--preview") + 1])
            self.assertIn("reload-sync", argv[argv.index("--bind") + 1])
            self.assertIn("feature/foo", kwargs["input"])
            self.assertNotIn("Codex", kwargs["input"])
            self.assertNotIn("个变更", kwargs["input"])
            snapshot = Path(kwargs["env"]["WT_INPUT"])
            snapshots.append(snapshot)
            self.assertEqual(snapshot.stat().st_mode & 0o777, 0o600)
            self.git("branch", "aa-new")
            rows = self.w["status_rows"](snapshot)
            self.assertNotIn("aa-new", "\n".join(rows))
            self.assertEqual(len(rows), len(kwargs["input"].splitlines()))
            return rows[1:]

        client = MagicMock()
        task = ["block:1", "运行中", "Codex", "", "", "", "secret-message", 123.0]
        with patch("socket.socket", return_value=client), patch("json.load", return_value=[task]), \
                patch.dict(self.w, block_dir=lambda bid: target / "src"), \
                patch("subprocess.run", side_effect=simulate_fzf):
            keys, rows = self.w["pick_branch"](target, *self.w["branches"](target), "")
        self.assertFalse(snapshots[0].exists())
        self.assertEqual(keys[:2], ["refs/heads/feature/foo", "refs/heads/main"])
        self.assertIn("1 个变更", rows[0])
        self.assertIn("Codex 运行中", rows[0])
        self.assertNotIn("secret-message", rows[0])
        self.assertNotIn("Codex", rows[1])

    def test_preview_snapshot_checkout_and_unchecked_branch(self):
        root, paths, refs = self.w["branches"](self.root)
        snapshot = self.home / "preview input"
        snapshot.write_text(json.dumps([root, root, paths, list(refs)], default=str))

        def preview(ref):
            return subprocess.check_output([HELPER, "--preview", snapshot, str(list(refs).index(ref))],
                                           env=self.env, text=True)

        self.assertIn("工作区干净", preview("refs/heads/main"))
        self.assertIn("initial", preview("refs/heads/feature/foo"))
        self.assertEqual(paths, self.w["branches"](self.root)[1])
        path = root / "测试 file"
        path.touch()
        self.git("add", path.name)
        path.write_text("more")
        (root / "draft").touch()
        output = preview("refs/heads/main")
        for entry in ("已暂存", "A 测试 file", "未暂存", "M 测试 file", "未跟踪", "? draft"):
            self.assertIn(entry, output)

    def test_status_worker_timeout_and_listener_offline_keep_rows(self):
        root, paths, refs = self.w["branches"](self.root)
        snapshot = self.home / "input with spaces"
        snapshot.write_text(json.dumps([root, root, paths, list(refs)], default=str))
        timeout = subprocess.TimeoutExpired("git", 3)
        with patch.dict(self.w, git=MagicMock(side_effect=timeout)), \
                patch("socket.socket", side_effect=ConnectionRefusedError):
            rows = self.w["status_rows"](snapshot)
        self.assertIn("Agent 状态不可用", rows[0])
        self.assertIn("Git 状态未知", "\n".join(rows))
        self.assertEqual([row.split("\t")[0] for row in rows[1:]], ["0", "1"])
        result = subprocess.run([HELPER, "--status", snapshot], env=self.env, text=True,
                                capture_output=True, check=True)
        self.assertIn("干净", result.stdout)
        self.assertIn("feature/foo", result.stdout)

    @contextmanager
    def confirmation(self, return_value=""):
        key = MagicMock(return_value=return_value)
        with patch.dict(self.w, removal_key=key):
            yield key

    def test_removal_key_no_enter_and_terminal_restored(self):
        import sys
        import termios
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        master, slave = os.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        original = termios.tcgetattr(slave)
        for key in (b"y", b"Y", b"n", b"\x1b", b"\r"):
            with self.subTest(key=key), os.fdopen(os.dup(slave)) as terminal, \
                    patch.object(sys, "stdin", terminal), patch("builtins.print") as output, \
                    ThreadPoolExecutor(max_workers=1) as pool:
                ready = Event()
                output.side_effect = lambda *args, **kwargs: ready.set()
                future = pool.submit(self.w["removal_key"], "test")
                self.assertTrue(ready.wait(2))
                os.write(master, key)
                try:
                    result = future.result(timeout=2)
                finally:
                    if not future.done():
                        os.write(master, b"\n")
                self.assertEqual(result.lower() == "y", key.lower() == b"y")
                self.assertEqual(termios.tcgetattr(slave), original)

    def test_removed_review_path_recovers_only_same_branch_and_history(self):
        ref = "refs/heads/feature/foo"
        directory, _, cache = self.run_helper(ref).split("\t")
        target = Path(directory)
        old = str(self.home / "old path")
        summary = dict(root=old, branch="feature/foo", head=self.git("rev-parse", "HEAD"))
        Path(cache).write_text("gone")
        live = {"source": "parent", "worker": "custom-name"}
        calls = []

        def rex(*args, **kwargs):
            if args[:2] == ("block", "inspect"):
                return json.dumps({"session_id": "worker"})
            calls.append(args)

        with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), patch("builtins.print") as output, \
                patch.dict(self.w, sessions=lambda: live, checkout_blocks=lambda path: ({"a", "b"}, set()),
                           session_blocks=lambda sid: {"a", "b"}, block_dir=lambda bid: target, rex=rex), \
                self.confirmation() as confirm:
            remove = self.w["remove_from_overview"]
            for invalid in (dict(summary, branch="other"), dict(summary, head="0"*40), dict(root=old)):
                with self.assertRaises(ValueError):
                    remove(old, "b", invalid, list)
            confirm.assert_not_called()
            self.assertFalse(remove(old, "b", summary, list))
            self.assertIn(str(target), str(output.call_args_list))
            self.assertFalse(calls)
            self.assertTrue(target.exists())
            confirm.return_value = "y"
            self.assertTrue(remove(old, "b", summary, list))
            self.assertEqual(calls, [("session", "kill", "worker")])
        self.assertFalse(target.exists())
        self.assertTrue(self.git("rev-parse", ref))

    def test_custom_session_matches_from_worktree_picker_despite_stale_cache(self):
        ref = "refs/heads/feature/foo"
        directory, _, cache = self.run_helper(ref).split("\t")
        target = Path(directory)
        live = {"source": "parent", "worker": "custom-name", "obsolete": "unrelated"}
        members = {"worker": {"b"}, "obsolete": {"other"}}
        cli = MagicMock(return_value=json.dumps({"session_id": "worker"}))
        with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), \
                patch.dict(self.w, sessions=lambda: live, checkout_blocks=lambda path: ({"b"}, set()),
                           session_blocks=members.get, rex=cli):
            for value in ("gone", "obsolete", "worker", ""):
                Path(cache).write_text(value)
                result = self.w["removal_session"](self.root, target, "demo repo-feature/foo", None)
                self.assertEqual(result.sid, "worker")
            members["worker"] = {"b", "foreign"}
            with patch.dict(self.w, block_dir=lambda bid: self.home), self.assertRaisesRegex(ValueError, "其他目录"):
                self.w["removal_session"](self.root, target, "demo repo-feature/foo", None)

    def test_overview_removal_rechecks_and_preserves_branch(self):
        ref = "refs/heads/feature/foo"
        directory, label, cache = self.run_helper(ref).split("\t")
        target = Path(directory)
        live = {"source": "parent", "worker": label}
        Path(cache).write_text("worker")
        remove = self.w["remove_from_overview"]
        rows = MagicMock(return_value=[["b", "完成"]])
        args = (directory, "b", {}, rows)
        with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), patch("builtins.print"), \
                patch.dict(self.w, sessions=lambda: live, checkout_blocks=lambda path: ({"b"}, set()),
                           session_blocks=lambda sid: {"b"}, rex=MagicMock()) as api, \
                self.confirmation() as confirm:
            with patch.dict(os.environ, REX_LAUNCH_SOURCE="worker"), self.assertRaisesRegex(ValueError, "其他"):
                remove(*args)
            with patch.dict(api, session_blocks=lambda sid: {"b", "other"}, block_dir=lambda bid: self.home), \
                    self.assertRaisesRegex(ValueError, "其他目录"):
                remove(*args)
            with patch.dict(api, checkout_blocks=lambda path: ({"b", "outside"}, set())), \
                    self.assertRaisesRegex(ValueError, "其他 Rex 会话"):
                remove(*args)
            rows.return_value = [["b", "运行中"]]
            confirm.return_value = ""
            self.assertFalse(remove(*args))
            confirm.assert_called_once()
            confirm.reset_mock()
            rows.return_value = [["b", "完成"]]
            with patch.dict(api, checkout_blocks=MagicMock(side_effect=[({"b"}, set()), ({"c"}, set())]),
                            rex=MagicMock(return_value='{"session_id":"new"}')), self.assertRaisesRegex(ValueError, "变化"):
                remove(*args)
            api["rex"].assert_not_called()
            self.assertTrue(target.exists())
            self.assertTrue(remove(*args))
            confirm.assert_not_called()
            api["rex"].assert_called_once_with("session", "kill", "worker")
        self.assertFalse(target.exists())
        self.assertFalse(Path(cache).exists())
        self.assertEqual(self.git("rev-parse", ref), self.git("rev-parse", "HEAD"))

    def test_overview_dirty_cancel_change_and_confirm(self):
        ref = "refs/heads/feature/foo"
        directory, label, cache = self.run_helper(ref).split("\t")
        target = Path(directory)
        Path(cache).write_text("worker")
        live = {"source": "parent", "worker": label}
        with (self.root / ".git/info/exclude").open("a") as out:
            out.write("\n.env\n")
        (target / ".env").touch()
        remove = self.w["remove_from_overview"]
        args = (directory, "b", {}, list)
        with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), patch("builtins.print") as output, \
                patch.dict(self.w, sessions=lambda: live, checkout_blocks=lambda path: ({"b"}, set()),
                           session_blocks=lambda sid: {"b"}, rex=MagicMock()) as api, \
                self.confirmation() as confirm:
            self.assertFalse(remove(*args))
            self.assertIn("将丢失", str(output.call_args_list))
            self.assertTrue((target / ".env").exists())
            (target / "staged").touch()
            self.git("-C", directory, "add", "staged")
            draft = target / "draft"
            draft.touch()
            confirm.return_value = "n"
            self.assertFalse(remove(*args))

            def edit_during_prompt(prompt):
                draft.write_text("new work")
                return "y"

            confirm.side_effect = edit_during_prompt
            with self.assertRaisesRegex(ValueError, "内容已变化"):
                remove(*args)
            self.assertEqual(draft.read_text(), "new work")
            confirm.side_effect = None
            confirm.return_value = "Y"
            self.git("worktree", "lock", directory)
            with self.assertRaises(ValueError):
                remove(*args)
            self.git("worktree", "unlock", directory)
            api["rex"].assert_not_called()
            self.assertTrue(remove(*args))
            api["rex"].assert_called_once_with("session", "kill", "worker")
        self.assertFalse(target.exists())
        self.assertFalse(Path(cache).exists())
        self.assertEqual(self.git("rev-parse", ref), self.git("rev-parse", "HEAD"))

    def test_cached_agent_running_in_primary_root_with_linked_terminal(self):
        ref = "refs/heads/feature/foo"
        directory, label, cache = self.run_helper(ref).split("\t")
        target = Path(directory)
        Path(cache).write_text("worker")
        live = {"source": "parent", "worker": label}
        pwd = target.as_uri().replace("file:///", "file://host/")
        kills = []

        def rex(*args, **kwargs):
            if args[:3] == ("block", "call", "pwd"):
                return json.dumps({"pwd": pwd})
            if args[:3] == ("block", "inspect", "b"):
                return json.dumps({"session_id": "worker"})
            kills.append(args)

        with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), patch("builtins.print") as output, \
                patch.dict(self.w, sessions=lambda: live, session_blocks=lambda sid: {"b"},
                           checkout_blocks=lambda path: (set(), set()), block_dir=lambda bid: self.root,
                           listener_rows=list, rex=rex), self.confirmation() as confirm:
            remove = self.w["remove_checkout"]
            self.assertFalse(remove(self.root, ref, target))
            self.assertIn("前台进程在主目录", str(output.call_args_list))
            confirm.assert_called_once()
            original = pwd
            pwd = self.root.as_uri()
            with self.assertRaisesRegex(ValueError, "其他目录"):
                remove(self.root, ref, target)
            pwd = original

            def move(prompt):
                nonlocal pwd
                pwd = self.root.as_uri()
                return "y"

            confirm.side_effect = move
            with self.assertRaisesRegex(ValueError, "其他目录"):
                remove(self.root, ref, target)
            self.assertFalse(kills)
            self.assertTrue(target.exists())
            pwd = original
            confirm.reset_mock()
            confirm.side_effect = None
            confirm.return_value = "y"
            with self.assertRaisesRegex(ValueError, "所选终端"):
                self.w["remove_from_overview"](self.root, "other", {}, list, live_pane=True)
            Path(cache).unlink()
            live["worker"] = "renamed"
            self.assertTrue(self.w["remove_from_overview"](self.root, "b", {}, list, live_pane=True))
            confirm.assert_called_once()
            self.assertEqual(kills, [("session", "kill", "worker")])
            self.assertFalse(target.exists())

    def test_cleanup_scopes_missing_login_cwd_to_candidate_session(self):
        ref = "refs/heads/feature/foo"
        directory, label, cache = self.run_helper(ref).split("\t")
        target = Path(directory)
        live = {"source": "parent", "worker": label, "other": "other"}
        members = {"worker": {"b"}, "other": {"login"}}
        calls = []

        def rex(*args, **kwargs):
            if args[:3] == ("block", "ls", "-A"):
                return "parent\nb\nlogin\n"
            if args[:2] == ("block", "call"):
                if args[-1] == "login":
                    return json.dumps({"foreground": {"name": "login"}, "child": {"name": "login"}})
                return json.dumps({"foreground": {"cwd": str(target if args[-1] == "b" else self.root)}})
            if args[:2] == ("block", "inspect"):
                return json.dumps({"session_id": "worker"})
            calls.append(args)

        with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), \
                patch.dict(self.w, rex=rex, sessions=lambda: live, session_blocks=members.get, listener_rows=list), \
                patch("builtins.input", side_effect=AssertionError):
            resolve = self.w["removal_session"]
            self.assertEqual(resolve(self.root, target, label, None)[0], "worker")
            with self.assertRaisesRegex(ValueError, "目标"):
                resolve(self.root, target, label, "login")
            Path(cache).write_text("worker")
            members["worker"].add("login")
            with self.assertRaisesRegex(ValueError, "目标"):
                self.w["remove_checkout"](self.root, ref, target)
            self.assertTrue(target.exists())
            self.assertFalse(calls)
            members["worker"].remove("login")
            self.assertTrue(self.w["remove_checkout"](self.root, ref, target))
            self.assertEqual(calls, [("session", "kill", "worker")])
            self.assertFalse(target.exists())

    def test_cleanup_unknown_directories_without_cached_session(self):
        resolve = self.w["removal_session"]
        with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), \
                patch.dict(self.w, sessions=lambda: {"source": "parent", "other": "demo-topic"},
                           session_blocks=lambda sid: {"login"},
                           checkout_blocks=lambda path: (set(), {"login"})):
            self.assertIsNone(resolve(self.root, self.root, "demo-different", None))
            with self.assertRaisesRegex(ValueError, "目标"):
                resolve(self.root, self.root, "demo-topic", None)
        with patch.dict(self.w, rex=lambda *args: "b\n", block_dir=MagicMock(side_effect=ValueError)):
            with self.assertRaisesRegex(ValueError, "任何"):
                self.w["checkout_blocks"](self.root)

    def test_overview_uncached_session_and_partial_failure(self):
        target = Path(self.run_helper("refs/heads/feature/foo").split("\t")[0])
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        calls = []

        def rex(*args, **kwargs):
            calls.append(args)
            if args[0] == "ls":
                return json.dumps({"sessions": [{"session_id": "source"}, {"session_id": "worker", "label": "custom"}]})
            if args[:3] == ("block", "ls", "-A"):
                return "b\nparent\n"
            if args[:2] == ("block", "call"):
                return json.dumps({"foreground": {"cwd": str(target if args[-1] == "b" else self.root)}})
            if args[:2] == ("block", "inspect"):
                return json.dumps({"session_id": "worker"})
            if args[:2] == ("block", "ls"):
                return json.dumps({"blocks": [{"block_id": "b"}]})
            self.assertEqual(args, ("session", "kill", "worker"))
            self.assertFalse(target.exists())
            raise ValueError("offline")

        with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), patch("builtins.print"), \
                patch.dict(self.w, rex=rex), patch("builtins.input", return_value="feature/foo"):
            with self.assertRaisesRegex(ValueError, "工作树已移除.*worker"):
                self.w["remove_from_overview"](target, "b", {}, list)
        self.assertEqual(calls.count(("session", "kill", "worker")), 1)

    def test_overview_without_session_and_protected_branches(self):
        self.git("branch", "-m", "trunk")
        self.git("update-ref", "refs/remotes/origin/trunk", "HEAD")
        remove = self.w["remove_from_overview"]
        for branch in ("master", "main"):
            target = self.home / branch
            self.git("worktree", "add", "-q", "-b", branch, str(target))
            with self.assertRaisesRegex(ValueError, "master"):
                remove(target, "b", {}, list)
        target = Path(self.run_helper("refs/heads/feature/foo").split("\t")[0])
        with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), patch("builtins.print"), \
                patch.dict(self.w, sessions=lambda: {"source": "parent"}, checkout_blocks=lambda path: (set(), set()),
                           rex=MagicMock()) as api, patch("builtins.input", return_value="feature/foo"):
            with self.assertRaisesRegex(ValueError, "验收"):
                remove(target, "b", {"branch": "old"}, list)
            self.assertTrue(remove(target, "b", {}, list))
            api["rex"].assert_not_called()
        self.assertFalse(target.exists())

    def test_worktree_panel_removes_session_without_branch_prompt(self):
        ref = "refs/heads/feature/foo"
        for mode in ("clean", "dirty", "active", "both", "offline"):
            with self.subTest(mode=mode):
                directory, label, cache = self.run_helper(ref).split("\t")
                target = Path(directory)
                Path(cache).write_text("worker")
                if mode in ("dirty", "both"):
                    (target / "draft").touch()
                rows = MagicMock(return_value=[["b", "运行中" if mode in ("active", "both") else "完成"]])
                if mode == "offline":
                    rows.side_effect = ConnectionRefusedError
                live = {"source": "parent", "worker": label}
                picks = [([ref], subprocess.CompletedProcess([], 0, "foo\nctrl-d\n0\tfoo\n")),
                         ([], subprocess.CompletedProcess([], 130))]
                with patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), patch("builtins.print"), \
                        patch.dict(self.w, sessions=lambda: live, checkout_blocks=lambda path: ({"b"}, set()),
                                   session_blocks=lambda sid: {"b"}, rex=MagicMock(), listener_rows=rows,
                                   pick_branch=MagicMock(side_effect=picks)) as api, \
                        self.confirmation("y") as confirm:
                    self.assertIsNone(self.w["panel"](self.root))
                    if mode == "clean":
                        confirm.assert_not_called()
                    else:
                        confirm.assert_called_once()
                        self.assertIn("[y/N]", confirm.call_args.args[0])
                    api["rex"].assert_called_once_with("session", "kill", "worker")
                self.assertFalse(target.exists())
                self.assertFalse(Path(cache).exists())
                self.assertEqual(self.git("rev-parse", ref), self.git("rev-parse", "HEAD"))

    def test_cleanup_protects_current_primary_and_stale_selection(self):
        ref = "refs/heads/feature/foo"
        target = Path(self.run_helper(ref).split("\t")[0])
        remove = self.w["remove_checkout"]
        with self.assertRaisesRegex(ValueError, "主目录"):
            remove(self.root, "refs/heads/main", self.root)
        with self.assertRaisesRegex(ValueError, "当前"):
            remove(target, ref, target)
        self.git("-C", str(target), "branch", "-m", "renamed")
        with self.assertRaisesRegex(ValueError, "变化"):
            remove(self.root, ref, target)
        self.assertTrue(target.exists())

    def test_init_confirmation_and_exact_session_reuse(self):
        config = self.home / ".config/rex/worktree-init.json"
        config.parent.mkdir(parents=True)
        config.write_text('{"%s":["pnpm","install"]}' % self.root)
        with patch("builtins.print"), patch("builtins.input", side_effect=["no", "yes"]):
            self.assertIsNone(self.w["init_command"](self.root, self.root))
            command = self.w["init_command"](self.root, self.root)
        self.assertEqual(command, ["pnpm", "install"])
        rex = MagicMock(return_value='{"session_id":"session:2"}')
        label = "demo repo-main"
        self.w["session_file"](self.root).write_text("session:1")
        with patch.dict(self.w, sessions=lambda: {"session:1": "other", "session:2": label}, rex=rex):
            self.w["open_session"](self.root, label)
            rex.assert_called_once_with("new", label, "--cwd", str(self.root), "--json")
            rex.reset_mock()
            self.w["open_session"](self.root, label, command)
            rex.assert_called_once_with("window", "new", "-s", "session:2", "Init", "--cwd",
                                        str(self.root), "--keep-open", "--shell=none", "--json",
                                        "--", "pnpm", "install")

    def select_branch(self, cwd, ref, action=""):
        selection = subprocess.CompletedProcess(["fzf"], 0, f"\n{action}\n0\tselected\n")
        with patch.dict(self.w, pick_branch=MagicMock(return_value=([ref], selection))):
            return self.w["panel"](cwd)

    def test_enter_current_checkout_keeps_invoking_session(self):
        self.git("branch", "-m", "master")
        subdir = self.root / "src"
        subdir.mkdir()
        linked = self.root / ".worktrees/feature~foo"
        with patch.dict(self.w, open_session=MagicMock(side_effect=AssertionError)):
            self.assertIsNone(self.select_branch(subdir, "refs/heads/master"))
            self.assertFalse(linked.parent.exists())
            self.git("worktree", "add", "-q", str(linked), "feature/foo")
            cache = self.w["session_file"](linked)
            cache.write_text("session:other\n")
            self.assertIsNone(self.select_branch(linked, "refs/heads/feature/foo"))
            self.assertEqual(cache.read_text(), "session:other\n")

        # The primary checkout contains the linked directory but is a different worktree.
        switch = MagicMock(return_value=("session:main", "demo repo-master"))
        with patch.dict(self.w, open_session=switch, sessions=lambda: {}):
            self.assertEqual(self.select_branch(linked, "refs/heads/master"), switch.return_value)
            switch.assert_called_once_with(self.root, "demo repo-master", None)

    def test_return_to_primary_reuses_project_session_and_review_pane(self):
        linked = Path(self.run_helper("refs/heads/feature/foo").split("\t")[0])
        live = {"linked": "demo repo-feature/foo", "original": self.root.name, "duplicate": "demo repo-main"}
        self.w["session_file"](self.root).write_text("duplicate")
        subdir = self.root / "source"
        subdir.mkdir()

        def cli(*args, **kwargs):
            if args[:2] == ("session", "inspect"):
                return json.dumps({"session_id": args[2], "windows": [{"window_id": "w", "layers": [
                    {"kind": "floating", "blocks": [{"block_id": "picker"}]},
                    {"kind": "tiled", "blocks": [{"block_id": args[2]}]}]}]})
            self.assertEqual(args[:3], ("block", "call", "pwd"))
            self.assertNotEqual(args[-1], "picker")
            return json.dumps({"pwd": (linked if args[-1] == "linked" else subdir).as_uri()})

        with patch.dict(self.w, rex=cli, sessions=lambda: live, open_session=MagicMock(side_effect=AssertionError)):
            for name in ("main", "master"):
                if name == "master":
                    self.git("branch", "-m", name)
                    self.w["session_file"](self.root).unlink()
                self.assertEqual(self.select_branch(linked, "refs/heads/" + name), ("original", self.root.name))
                self.assertEqual(self.w["review_destination"](str(subdir), {}),
                                 ("original", self.root.name, "original"))
            self.assertIsNone(self.w["review_destination"](str(subdir), {"root": str(linked)}))
            self.assertIsNone(self.w["review_destination"](str(subdir), {"branch": "other"}))
            live.pop("duplicate")
            live["original"] = "custom"
            self.assertEqual(self.select_branch(linked, "refs/heads/master"), ("original", "custom"))
            live["extra"] = "custom2"
            with self.assertRaisesRegex(ValueError, "多个"):
                self.w["review_destination"](str(self.root), {})
            live.clear()
            live["linked"] = self.root.name
            with self.assertRaisesRegex(ValueError, "核实"):
                self.w["review_destination"](str(self.root), {})

    def test_init_current_checkout_uses_invoking_session(self):
        rex = MagicMock()
        with patch.dict(os.environ, REX_LAUNCH_SOURCE="session:caller"), \
                patch.dict(self.w, rex=rex, init_command=MagicMock(return_value=["pnpm", "install"]),
                           open_session=MagicMock(side_effect=AssertionError)):
            self.assertIsNone(self.select_branch(self.root, "refs/heads/main", "tab"))
        rex.assert_called_once_with("window", "new", "-s", "session:caller", "Init", "--cwd",
                                    str(self.root), "--keep-open", "--shell=none", "--json",
                                    "--", "pnpm", "install")

    def test_refresh_and_cancel_cleanup_keep_query(self):
        target = Path(self.run_helper("refs/heads/feature/foo").split("\t")[0])
        real_run = subprocess.run
        events = iter(["foo\nctrl-r\n1\tfoo\n", "foo\nctrl-d\n1\tfoo\n", None])
        queries = []

        def run(argv, **kwargs):
            if argv[0] != "fzf":
                return real_run(argv, **kwargs)
            queries.append(argv[argv.index("--query") + 1])
            event = next(events)
            return subprocess.CompletedProcess(argv, 0 if event else 130, event)

        (target / "draft").touch()
        with patch("subprocess.run", side_effect=run), self.confirmation() as confirm, \
                patch.dict(os.environ, REX_LAUNCH_SOURCE="source"), patch("builtins.print"), \
                patch.dict(self.w, sessions=lambda: {"source": "parent"}, checkout_blocks=lambda path: (set(), set())):
            self.assertIsNone(self.w["panel"](self.root))
            confirm.assert_called_once()
            self.assertIn("[y/N]", confirm.call_args.args[0])
        self.assertEqual(queries, ["", "foo", "foo"])
        self.assertTrue(target.exists())
