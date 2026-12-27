"""Exercise the launcher's CLI, picker and Rex target without starting a real client."""
import os
from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch


class Launcher(unittest.TestCase):
    def setUp(self):
        helper = Path(__file__).resolve().parents[1] / ".config/rex/ai"
        self.main = runpy.run_path(str(helper))["main"]
        env = patch.dict(os.environ, REX_BLOCK="block:picker")
        env.start()
        self.addCleanup(env.stop)

    @patch("shutil.which", return_value="/tmp/agent tools/codex")
    @patch("subprocess.run")
    def test_tab_in_current_directory(self, run, which):
        self.main(["codex"])
        self.assertEqual(run.call_args.args[0], [
            "rex", "--autostart=false", "window", "new", "-s", "block:picker",
            "--cwd", str(Path.cwd()), "--", "/tmp/agent tools/codex"])

    @patch("shutil.which", side_effect=lambda name: "/bin/" + name)
    @patch("subprocess.run")
    def test_cli_resume_and_split(self, run, which):
        for client, executable, resume in (
            ("codex", "codex", "resume"), ("claude", "claude", "--resume"),
            ("grok", "grok", "--resume"), ("cursor", "cursor-agent", "--resume"),
        ):
            self.main(["new", "--" + client, "--split", "--resume"])
            self.assertEqual(run.call_args.args[0], [
                "rex", "--autostart=false", "split", "-b", "block:picker", "--split=right",
                "-s", "block:picker", "--cwd", str(Path.cwd()), "--", "/bin/" + executable, resume])

    @patch("shutil.which", side_effect=lambda name: "/bin/" + name)
    @patch("subprocess.run")
    def test_picker_anchors_to_original_block(self, run, which):
        for shortcut in ("ctrl-s", "ctrl-r", ""):
            run.side_effect = [subprocess.CompletedProcess([], 0, shortcut + "\ncodex\tCodex\n"), None]
            self.main(["--origin", "block:origin"])
            command = run.call_args.args[0]
            self.assertNotIn("block:picker", command)
            self.assertEqual(command[command.index("-s") + 1], "block:origin")
            self.assertEqual("split" in command, shortcut == "ctrl-s")
            self.assertEqual("resume" in command, shortcut == "ctrl-r")

    @patch("shutil.which", side_effect=lambda name: "/bin/" + name)
    @patch("subprocess.run")
    def test_parallel_picker_and_cli(self, run, which):
        with patch("runpy.run_path") as load, patch("builtins.input", return_value="feat/ui"):
            launch = load.return_value["launch_agents"]
            launch.return_value = ("session:first", "demo-feat/ui-cursor")
            run.return_value = subprocess.CompletedProcess([], 0, "\ncursor\tCursor\ncodex\tCodex\n")
            self.main([])
            self.assertIn("--multi", run.call_args_list[0].args[0])
            expected = [("cursor", "feat/ui-cursor", "/bin/cursor-agent"),
                        ("codex", "feat/ui-codex", "/bin/codex")]
            launch.assert_called_once_with(Path.cwd(), expected)
            self.assertEqual(run.call_args.args[0][-3:],
                             ["--rex-select", "session:first", "demo-feat/ui-cursor"])
            self.main(["parallel", "feat/ui", "cursor", "codex"])
            launch.assert_called_with(Path.cwd(), expected)
            run.return_value = subprocess.CompletedProcess([], 0, "ctrl-w\ncodex\tCodex\n")
            for args in ([], ["codex", "--worktree", "feat/ui"]):
                launch.reset_mock()
                self.main(args)
                launch.assert_called_once_with(Path.cwd(), [("codex", "feat/ui", "/bin/codex")])

    @patch("subprocess.run")
    def test_invalid_batch_never_launches(self, run):
        with patch("shutil.which", side_effect=lambda key: None if key == "grok" else "/bin/" + key):
            for keys in (["codex", "codex"], ["codex", "grok"]):
                with self.assertRaises(ValueError):
                    self.main(["parallel", "task", *keys])
            run.assert_not_called()
            with patch("builtins.input", return_value=""), patch("sys.stderr"):
                for action in ("ctrl-s", "ctrl-r"):
                    run.side_effect = [subprocess.CompletedProcess([], 0, action + "\ncodex\nclaude\n"),
                                       subprocess.CompletedProcess([], 130)]
                    self.main([])
            self.assertTrue(all(call.args[0][0] == "fzf" for call in run.call_args_list))

    @patch("subprocess.run", return_value=subprocess.CompletedProcess([], 130))
    def test_escape_and_unavailable_client(self, run):
        with patch("shutil.which", return_value=None):
            self.main([])
            with self.assertRaises(ValueError):
                self.main(["codex"])
        with patch("shutil.which", return_value="/bin/opencode"), self.assertRaises(ValueError):
            self.main(["opencode", "--resume"])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][0], "fzf")

    @patch("shutil.which", return_value="/bin/codex")
    @patch("os.execv", side_effect=SystemExit)
    def test_cli_without_rex(self, execute, which):
        os.environ.pop("REX_BLOCK")
        with self.assertRaises(ValueError):
            self.main(["codex", "--split"])
        with self.assertRaises(SystemExit):
            self.main(["codex", "--resume"])
        execute.assert_called_once_with("/bin/codex", ["/bin/codex", "resume"])
