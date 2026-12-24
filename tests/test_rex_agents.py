"""Run with python3 -B -m unittest discover -s tests."""
from concurrent.futures import Future
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".config/sketchybar/plugins"))
import rex_agents as rex


class Tasks(unittest.TestCase):
    def setUp(self):
        self.ui = rex.Island()

    def state(self, bid, state, **kwargs):
        self.ui.records[bid] = {"main": dict(app="Codex", state=state, **kwargs)}
        self.ui.refresh(bid)

    def finish(self, bid):
        self.state(bid, "working")
        self.state(bid, "done")

    def test_priority_and_current(self):
        self.state("busy", "working")
        self.finish("done")
        self.state("error", "error")
        self.state("question", "blocked", kind="question")
        self.state("auth", "blocked", kind="permission")
        self.state("rest", "idle")
        self.assertEqual(self.ui.tasks(), ["auth", "question", "error", "done", "busy", "rest"])
        self.assertEqual(self.ui.target("next", "busy"), "auth")
        self.assertEqual(self.ui.target("next", "auth"), "question")
        self.assertEqual(self.ui.target("previous", "auth"), "busy")

    def test_equal_priority_wrap_and_single(self):
        self.state("a", "working")
        self.assertIsNone(self.ui.target("next", "a"))
        for bid in "bc":
            self.state(bid, "working")
        self.assertEqual(self.ui.target("next", "b"), "c")
        self.assertEqual(self.ui.target("next", "c"), "a")
        self.assertEqual(self.ui.target("previous", "a"), "c")

    @patch.object(rex, "focus_block")
    def test_unread_is_independent_of_three_recent_rows(self, focus):
        self.state("initial", "done")
        for bid in "abcd":
            self.finish(bid)
        self.assertEqual(len(self.ui.recent), 3)
        self.assertEqual(list(self.ui.unread), list("abcd"))
        self.assertEqual(self.ui.target("unread", "d"), "c")
        focus.side_effect = ValueError("closed")
        with self.assertRaises(ValueError):
            self.ui.mouse(["tasks", "unread", "other"])
        self.assertIn("d", self.ui.unread)
        focus.side_effect = None
        self.ui.mouse(["tasks", "pick", ["d", "picker"]])
        focus.assert_called_with("d")
        self.ui.mouse(["mouse.clicked", "c", None])
        self.assertEqual(list(self.ui.unread), ["a", "b"])
        self.assertEqual(len(self.ui.recent), 3)

    def test_stale_completions(self):
        for bid in "abcd":
            self.finish(bid)
        self.state("a", "working")
        self.state("b", "blocked")
        self.state("c", "idle", owner="new")
        self.ui.remove("d")
        self.assertFalse(self.ui.unread)
        self.assertFalse(self.ui.recent)

    def test_scan_does_not_reopen_read_completion(self):
        self.finish("a")
        self.ui.unread.clear()
        self.state("a", "done")
        self.state("a", "idle")
        self.assertFalse(self.ui.unread)

    def test_snapshot_cannot_overwrite_newer_event_or_revive_removed_block(self):
        self.state("a", "blocked")
        self.state("b", "working")
        self.ui.titles["b"] = "fresh"
        old = dict(session="test", sid="s", label="", title="old",
                   records={"main": dict(app="Codex", state="done")})
        self.ui.merge(dict.fromkeys("abc", old), True, {"a", "c"}, {"b"})
        self.assertEqual(self.ui.agents["a"]["state"], "blocked")
        self.assertNotIn("c", self.ui.agents)
        self.assertEqual(self.ui.titles["b"], "fresh")
        self.assertIn("b", self.ui.unread)

    def test_pending_scan_is_nonblocking_and_coalesces_targets(self):
        scans = rex.Reconciler()
        pool = Mock()
        future = pool.submit.return_value = Future()
        scans.tick(self.ui, pool)
        scans.pending.update(["a", "a"])
        scans.tick(self.ui, pool)
        pool.submit.assert_called_once_with(rex.scan_panes, None)
        future.set_result({})
        scans.tick(self.ui, pool)
        pool.submit.assert_called_with(rex.scan_panes, {"a"})

    def test_early_cursor_hook_respects_owner(self):
        scans = rex.Reconciler()
        pool = Mock()
        future = pool.submit.return_value = Future()
        scans.tick(self.ui, pool)
        packet = dict(block="a", app="Cursor", session="chat", event="UserPromptSubmit", cursor_pid=11)
        scans.hook(self.ui, packet)
        future.set_result({"a": dict(session="test", sid="s", label="Task", records={},
                                     process=dict(foreground=dict(pid=11, name="cursor-agent")))})
        scans.tick(self.ui, pool)
        self.assertEqual(self.ui.agents["a"]["state"], "working")
        self.ui.activity(dict(packet, event="Stop", cursor_pid=12))
        self.assertEqual(self.ui.agents["a"]["state"], "working")
        self.ui.activity(dict(packet, event="Stop"))
        self.assertIn("a", self.ui.unread)

    @patch.object(rex, "rex")
    def test_single_target_does_not_enumerate_sessions(self, cli):
        cli.side_effect = [json.dumps(obj) for obj in [
            dict(session_id="s", block=dict(block_id="a", flavor="terminal")),
            dict(label="project"), dict(records=[dict(app="Codex", state="idle")]), dict(title="t")]]
        self.assertEqual(rex.scan_panes({"a"})["a"]["title"], "t")
        self.assertEqual(cli.call_count, 4)
        self.assertFalse(any("ls" in call.args for call in cli.call_args_list))

    @patch.object(rex, "task_rows", return_value=[["a", "idle", "Codex", "name", "x\n\t", "00:00", "private"]])
    @patch.object(rex.socket, "socket")
    @patch.object(subprocess, "run")
    def test_picker_cancel(self, run, sock, rows):
        run.return_value = subprocess.CompletedProcess([], 130)
        rex.task_command("pick", "")
        sock.assert_not_called()
        self.assertNotIn("private", run.call_args.kwargs["input"])
        self.assertNotIn("\n", run.call_args.kwargs["input"])

    @patch.object(rex, "remember_switch")
    @patch.object(rex, "focus_block", return_value="destination")
    def test_cross_session_return_pair(self, focus, remember):
        self.ui.session_ids["picker"] = "source"
        self.finish("a")
        self.ui.mouse(["tasks", "pick", ["a", "picker"]])
        focus.assert_called_once_with("a")
        remember.assert_called_once_with("source", "destination")
        self.ui.remove("a")
        self.ui.mouse(["tasks", "pick", ["a", "picker"]])
        focus.assert_called_once()

    @patch.object(subprocess, "run")
    @patch.object(rex, "rex")
    def test_select_window_before_focus(self, cli, run):
        cli.side_effect = ['{"session_id":"s"}', '{"block":{"window_id":"w"}}',
                           '{"clients":[{"client_id":"mac","session_ids":["s"],'
                           '"info":{"kind":"app","platform":"macos"}}]}', "", ""]
        self.assertEqual(rex.focus_block("b"), "s")
        self.assertEqual(cli.call_args_list[-2].args,
                         ("-C", "mac", "do", "session.select", "session_id=s", "window_id=w", "--json"))
        self.assertEqual(cli.call_args.args, ("block", "focus", "-s", "s", "b"))

    @patch.object(subprocess, "run")
    @patch.object(rex, "rex", side_effect=['{"session_id":"s"}', '{"block":{"window_id":"w"}}',
                                         '{"clients":[]}'])
    def test_missing_client_keeps_unread(self, cli, run):
        self.finish("a")
        with self.assertRaises(ValueError):
            self.ui.mouse(["tasks", "unread", "other"])
        self.assertIn("a", self.ui.unread)
