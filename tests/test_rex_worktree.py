"""Integration tests against temporary Git repositories, without a live Rex app."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HELPER = Path(__file__).resolve().parents[1] / ".config/rex/rex-worktree"


class WorktreeTests(unittest.TestCase):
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
