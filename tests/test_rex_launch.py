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
        api = {key: Mock() for key in ("sessions", "session_file", "dispatch_checkout", "dispatch_target", "rex")}
        api["placement_lock"] = self.placement_lock
        return api

    def setUp(self):
        helper = Path(__file__).resolve().parents[1] / ".config/rex/ai"
        self.placement_lock = runpy.run_path(str(helper.with_name("rex-worktree")))["placement_lock"]
        self.main = runpy.run_path(str(helper))["main"]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, REX_BLOCK="block:picker", HOME=tmp.name)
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

    @patch("shutil.which", return_value="/bin/codex")
    def test_background_tab_defaults_and_keep(self, which):
        with patch("runpy.run_path") as load, patch("sys.stdout", new_callable=io.StringIO) as output:
            api = load.return_value = self.worktree_api()
            api["dispatch_target"].side_effect = lambda cwd, row: row.update(
                placement="tab", session_id="session:source", label="source")
            args = ["dispatch", "codex", "--task-name", "review", "--keep"]
            self.main(args + ["--dry-run"])
            api["rex"].assert_not_called()
            api["rex"].return_value = json.dumps(dict(window_id="window:review", block_ids=["block:new"]))
            with patch("socket.socket") as sock, patch("sys.stdin", io.TextIOWrapper(io.BytesIO(b"review"))):
                worker = sock.return_value.__enter__.return_value.accept.return_value[0].__enter__.return_value
                worker.makefile.return_value.__enter__.return_value.readline.return_value = b"block:picker\n"
                with self.assertRaises(SystemExit):
                    self.main(args)
                worker.sendall.assert_not_called()
            preview, failure = map(json.loads, output.getvalue().splitlines())
            self.assertTrue(preview["keep"])
            self.assertEqual(preview["placement"], "tab")
            self.assertEqual(failure["block_id"], "block:new")
            self.assertEqual(api["rex"].call_args.args[:6],
                             ("window", "new", "-s", "session:source", "review", "--focus=false"))
            api["dispatch_checkout"].assert_not_called()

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

    def test_deployed_tracking_commands_without_listener(self):
        root = Path(__file__).resolve().parents[1] / ".config"
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            bindir = home / ".local/bin"
            bindir.mkdir(parents=True)
            script = bindir / "ai"
            script.symlink_to(root / "rex/ai")
            (bindir / "rex_dispatch.py").symlink_to(root / "sketchybar/plugins/rex_dispatch.py")
            env = dict(os.environ, HOME=tmp, REX_BLOCK="block:parent")
            task = "block:child"
            with patch.dict(os.environ, env):
                api = runpy.run_path(str(bindir / "rex_dispatch.py"))
                api["register"](dict(client="grok", block_id=task), os.getpid())

            def command(code, *args, stdin=None):
                result = subprocess.run([script, *args], env=env, input=stdin, text=True,
                                        capture_output=True, timeout=5)
                self.assertEqual(result.returncode, code, result.stderr)
                return json.loads(result.stdout)

            self.assertEqual(command(0, "status")["tasks"][0]["task_id"], task)
            self.assertTrue(command(124, "wait", task, "--timeout", "0")["timed_out"])
            self.assertFalse(command(4, "result", task)["ok"])
            self.assertFalse(command(2, "wait", task, "--timeout", "nan")["ok"])
            self.assertFalse(command(2, "report", stdin="wrong caller")["ok"])
            env.update(REX_BLOCK=task, REX_DISPATCH_ID=task)
            self.assertTrue(command(0, "report", stdin="ready")["ok"])
            env.update(REX_BLOCK="block:parent")
            self.assertTrue(command(0, "wait", task)["ok"])
            self.assertEqual(command(0, "result", task)["tasks"][0]["summary"], "ready")
            self.assertNotIn("summary", command(0, "status")["tasks"][0])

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
            clients = {".codex": "codex", ".grok": "grok", ".config/opencode": "opencode"}
            for directory in clients:
                path = Path(tmp) / directory / "AGENTS.md"
                path.parent.mkdir(parents=True)
                path.write_text("Existing notes\n<!-- rex-title:start -->\nOld rule\n<!-- rex-title:end -->\nUser notes")
            install()
            install()
            for directory, client in clients.items():
                text = (Path(tmp) / directory / "AGENTS.md").read_text()
                self.assertTrue(text.startswith("Existing notes"))
                self.assertTrue(text.endswith("User notes"))
                self.assertNotIn("Old rule", text)
                self.assertEqual(text.count(f"The current host client is `{client}`."), 1)
                self.assertEqual(text.count(rule.read_text().strip()), 1)

    def test_dispatch_policy_covers_all_clients_and_claude_skill(self):
        root = Path(__file__).resolve().parents[1]
        rule = (root / ".config/rex/title-rule.md").read_text()
        self.assertIn("Default to `~/.local/bin/ai dispatch CLIENT`", rule)
        self.assertIn("native subagents", rule)
        self.assertIn("Never delegate a received handoff", rule)
        for key in self.main.__globals__["CLIENTS"]:
            self.assertIn(key, rule)
        self.assertIn("@~/.config/rex/title-rule.md", (root / ".claude/CLAUDE_GLOBAL.md").read_text())
        skill = (root / ".claude/skills/rex-agent/SKILL.md").read_text()
        self.assertIn("ai dispatch claude", skill)
        for flag in ("--task-name NAME", "--keep", "--session LABEL", "--branch BRANCH", "--dry-run", "ai wait", "ai result"):
            self.assertIn(flag, rule)
            self.assertIn(flag, skill)

    def test_cursor_receives_shared_dispatch_policy_inside_and_outside_rex(self):
        helper = Path(__file__).resolve().parents[1] / ".config/sketchybar/plugins/rex_activity.py"
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp, GROK_HOOK_EVENT=""):
            rule = Path(tmp) / ".config/rex/title-rule.md"
            rule.parent.mkdir(parents=True)
            rule.write_text((helper.parents[2] / "rex/title-rule.md").read_text())
            report = runpy.run_path(str(helper))["report"]
            report.__globals__["cursor_pid"] = Mock(return_value=42)
            for block in ("", "block:picker"):
                for event, child in (("sessionStart", False), ("beforeSubmitPrompt", False),
                                     ("beforeSubmitPrompt", True), ("preToolUse", False)):
                    if block and event == "preToolUse":
                        continue
                    data = dict(hook_event_name=event, subagent_id=child, session_id="session:caller")
                    with patch.dict(os.environ, REX_BLOCK=block), \
                            patch("sys.stdin", io.StringIO(json.dumps(data))), patch("socket.socket") as sock:
                        result = report("Cursor")
                    if not block or child:
                        sock.assert_not_called()
                    if child or event == "preToolUse":
                        self.assertIsNone(result)
                    else:
                        context = result["additional_context"]
                        self.assertIn("The current host client is `cursor`.", context)
                        self.assertTrue(context.endswith(rule.read_text().strip()))
                        self.assertEqual("REX_BLOCK is set." in context, bool(block))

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
