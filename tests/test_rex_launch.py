"""Exercise the launcher's CLI, picker and Rex target without starting a real client."""
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch


class Launcher(unittest.TestCase):
    def worktree_api(self):
        return {key: Mock() for key in ("sessions", "session_file", "dispatch_checkout", "rex")}

    def setUp(self):
        helper = Path(__file__).resolve().parents[1] / ".config/rex/ai"
        self.main = runpy.run_path(str(helper))["main"]
        env = patch.dict(os.environ, REX_BLOCK="block:picker")
        env.start()
        self.addCleanup(env.stop)

    @patch("shutil.which", side_effect=lambda name: "/bin/" + name)
    def test_dispatch_json_preview_and_failure(self, which):
        args = ["dispatch", "cursor", "--branch", "feature/task"]
        with patch("runpy.run_path") as load, patch("sys.stdout", new_callable=io.StringIO) as output:
            api = load.return_value = self.worktree_api()
            checkout = api["dispatch_checkout"]
            checkout.side_effect = lambda *args: args[-2].update(worktree="/tmp/checkout")
            self.main(args + ["--dry-run"])
            self.assertEqual(json.loads(output.getvalue())["stage"], "preview")
            self.assertTrue(checkout.call_args.args[-1])
            checkout.reset_mock()
            for raw in (b"", b"x" * 32769, b"bad\0input", b"\xff"):
                with patch("sys.stdin", io.TextIOWrapper(io.BytesIO(raw))), self.assertRaises(SystemExit):
                    self.main(args)
            checkout.assert_not_called()
            prompt = b"private task\nline two"
            with patch("sys.stdin", io.TextIOWrapper(io.BytesIO(prompt))), \
                    patch.dict(self.main.__globals__, send_task=Mock(side_effect=TimeoutError)), \
                    patch("sys.stdout", new_callable=io.StringIO) as failure, self.assertRaises(SystemExit):
                self.main(args)
            data = json.loads(failure.getvalue())
            self.assertFalse(data["ok"])
            self.assertEqual(data["stage"], "session")
            self.assertNotIn("private task", failure.getvalue())

    def test_dispatch_requires_matching_block_before_sending(self):
        task = "private handoff"
        result = dict(client="codex", label="demo-task", cwd="/tmp")
        tab = dict(window_id="window:1", block_ids=["block:target"])
        rex = Mock(return_value=json.dumps(dict(session_id="session:new", initial_windows=[tab])))
        with patch("socket.socket") as sock:
            server = sock.return_value.__enter__.return_value
            worker = server.accept.return_value[0].__enter__.return_value
            worker.makefile.return_value.__enter__.return_value.readline.return_value = b"block:other\n"
            with self.assertRaisesRegex(ValueError, "终端不匹配"):
                self.main.__globals__["send_task"](rex, result, "/bin/codex", task)
            worker.sendall.assert_not_called()
        self.assertEqual(rex.call_args.args[:4], ("new", "demo-task", "--cwd", "/tmp"))
        self.assertEqual(result["session_id"], "session:new")
        self.assertEqual(result["window_id"], "window:1")
        self.assertNotIn(task, str(rex.call_args))
        self.assertNotIn(task, json.dumps(result))

    def test_initial_prompt_is_one_argument(self):
        task = "--unsafe\n$(touch should-not-run)"
        for key, agent in (("codex", None), ("cursor", None), ("claude", None),
                           ("grok", None), ("opencode", None), ("claude", "plugin:reviewer")):
            with patch("socket.socket") as sock, patch("os.execv", side_effect=SystemExit) as execute:
                client = sock.return_value.__enter__.return_value
                payload = [key, "/tmp/client path", task, os.environ["PATH"], agent]
                client.makefile.return_value.__enter__.return_value.read.return_value = json.dumps(payload)
                with self.assertRaises(SystemExit):
                    self.main(["_receive", "/tmp/example.sock"])
                args = ["--prompt=" + task] if key == "opencode" else ["--", task]
                if agent:
                    args = ["--agent", agent, *args]
                execute.assert_called_once_with(payload[1], [payload[1], *args])

    @patch("shutil.which", return_value="/bin/claude")
    def test_session_only_claude_role_never_touches_git_or_worktree_cache(self, which):
        with tempfile.TemporaryDirectory() as temp, patch("runpy.run_path") as load:
            api = load.return_value = self.worktree_api()
            api["sessions"].return_value = {"session:source": "source"}
            args = ["dispatch", "claude", "--repo", temp, "--session", "review", "--agent", "reviewer"]
            launch = Mock()
            with patch.dict(self.main.__globals__, send_task=launch), \
                    patch("sys.stdin", io.TextIOWrapper(io.BytesIO(b"inspect changes"))), \
                    patch("sys.stdout", new_callable=io.StringIO) as output:
                self.main(args + ["--dry-run"])
                launch.assert_not_called()
                api["sessions"].assert_not_called()
                self.main(args)
            preview, receipt = map(json.loads, output.getvalue().splitlines())
            self.assertEqual(preview["stage"], "preview")
            self.assertEqual(receipt["cwd"], str(Path(temp).resolve()))
            self.assertEqual(receipt["agent"], "reviewer")
            self.assertNotIn("worktree", receipt)
            launch.assert_called_once_with(api["rex"], receipt, "/bin/claude", "inspect changes")
            api["dispatch_checkout"].assert_not_called()
            api["session_file"].assert_not_called()

    @patch("shutil.which", return_value="/bin/claude")
    def test_dispatch_refuses_duplicate_session_and_misplaced_role(self, which):
        with patch("runpy.run_path") as load, patch("sys.stdout"):
            api = load.return_value = self.worktree_api()
            api["sessions"].return_value = {"session:source": "busy"}
            for args in (["claude", "--session", "busy"], ["claude", "--session", "a", "--existing"],
                         ["codex", "--session", "a", "--agent", "reviewer"],
                         ["claude", "--session", "a", "--agent", "bad role"]):
                with patch("sys.stdin", io.TextIOWrapper(io.BytesIO(b"task"))), self.assertRaises(SystemExit):
                    self.main(["dispatch", *args])
            api["rex"].assert_not_called()
            api["dispatch_checkout"].assert_not_called()

    def test_shared_dispatch_rules_preserve_existing_instructions(self):
        helper = Path(__file__).resolve().parents[1] / ".config/rex/rex-title"
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp):
            install = runpy.run_path(str(helper))["install_rules"]
            rule = Path(tmp) / ".config/rex/title-rule.md"
            rule.parent.mkdir(parents=True)
            rule.write_text(helper.with_name("title-rule.md").read_text())
            for directory in (".codex", ".grok", ".config/opencode"):
                path = Path(tmp) / directory / "AGENTS.md"
                path.parent.mkdir(parents=True)
                path.write_text("Existing notes")
            install()
            install()
            for path in Path(tmp).rglob("AGENTS.md"):
                self.assertTrue(path.read_text().startswith("Existing notes"))
                self.assertEqual(path.read_text().count(rule.read_text().strip()), 1)

    def test_cursor_outside_rex_receives_only_dispatch_guidance(self):
        helper = Path(__file__).resolve().parents[1] / ".config/sketchybar/plugins/rex_activity.py"
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp, REX_BLOCK=""):
            rule = Path(tmp) / ".config/rex/title-rule.md"
            rule.parent.mkdir(parents=True)
            rule.write_text("ai dispatch")
            report = runpy.run_path(str(helper))["report"]
            for event, child in (("sessionStart", False), ("beforeSubmitPrompt", False),
                                 ("beforeSubmitPrompt", True), ("preToolUse", False)):
                data = dict(hook_event_name=event, subagent_id=child)
                with patch("sys.stdin", io.StringIO(json.dumps(data))), patch("socket.socket") as sock:
                    result = report("Cursor")
                sock.assert_not_called()
                expected = None if child or event == "preToolUse" else {"additional_context": "ai dispatch"}
                self.assertEqual(result, expected)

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
