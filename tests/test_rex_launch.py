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
