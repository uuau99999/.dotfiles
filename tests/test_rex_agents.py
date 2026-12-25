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

    def test_claude_background_server_does_not_extend_turn(self):
        main = dict(app="claude-code", owner={"pid": 42}, state="working")
        job = dict(main, title="Vite", updated_at="2026-12-25T14:39:51+08:00")

        def report(key, record):
            payload = dict(name="program_status_changed", block_id="b",
                           payload=dict(id=key, record=record))
            self.ui.event(dict(payload=dict(event=dict(payload=payload))))

        report("", main)
        report("server", job)
        report("", dict(main, state="done"))
        self.assertEqual(self.ui.agents["b"]["state"], "done")
        self.assertIn("b", self.ui.unread)
        report("server", job)
        self.assertEqual(len(self.ui.recent), 1)
        report("", main)
        self.assertNotIn("b", self.ui.unread)
        self.assertEqual(self.ui.agents["b"]["state"], "working")

    def test_claude_background_scope_on_scan(self):
        main = dict(app="claude-code", owner={"pid": 42}, state="idle")
        job = dict(main, id="server", state="working")
        self.assertEqual(rex.agent([job, main])["state"], "idle")
        self.assertEqual(rex.agent([job])["state"], "working")
        for other in (dict(job, owner={"pid": 43}), dict(job, owner=None),
                      dict(job, app="codex"), dict(job, state="blocked"),
                      dict(job, state="error")):
            self.assertEqual(rex.agent([main, other])["state"], other["state"])

    def test_priority_and_current(self):
        self.state("busy", "working")
        self.finish("done")
        self.state("error", "error")
        self.state("question", "blocked", kind="question")
        self.state("auth", "blocked", kind="permission")
        self.state("rest", "idle")
        self.assertEqual(self.ui.tasks(), ["auth", "question", "error", "done", "busy", "rest"])
        self.assertEqual(self.ui.target("next", "busy"), "rest")
        self.assertEqual(self.ui.target("next", "auth"), "question")
        self.assertEqual(self.ui.target("previous", "auth"), "rest")

    def test_working_and_idle_loop(self):
        self.state("codex", "working")
        self.state("claude", "idle")
        self.assertEqual(self.ui.target("next", "codex"), "claude")
        self.assertEqual(self.ui.target("next", "claude"), "codex")
        self.state("codex", "idle")
        self.assertEqual(self.ui.target("next", "codex"), "claude")

    @patch.object(rex, "focus_block")
    def test_cycle_survives_acknowledgement_and_membership_changes(self, focus):
        self.state("auth", "blocked", kind="permission")
        self.finish("done")
        self.state("busy", "working")
        self.state("rest", "idle")
        current = "shell"
        for mode, order in [("next", ["auth", "done", "busy", "rest", "auth"]),
                            ("previous", ["rest", "busy", "done", "auth"])]:
            for expected in order:
                focus.reset_mock()
                self.ui.mouse(["tasks", mode, current])
                focus.assert_called_once_with(expected, activate=False)
                current = expected
        self.assertFalse(self.ui.unread)
        self.ui.remove("done")
        self.assertEqual(self.ui.target("next", current), "busy")
        self.state("error", "error")
        self.assertEqual(self.ui.target("next", current), "error")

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
        focus.assert_called_with("d", activate=False)
        self.ui.mouse(["mouse.clicked", "c", None])
        focus.assert_called_with("c", activate=True)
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
        focus.assert_called_once_with("a", activate=False)
        remember.assert_called_once_with("source", "destination")
        self.ui.remove("a")
        self.ui.mouse(["tasks", "pick", ["a", "picker"]])
        focus.assert_called_once()

    def session_view(self, focused="other", connected=True, bid="b"):
        app = {"client_id": "mac", "info": {"kind": "app", "platform": "macos"}}
        window = {"window_id": "w", "focused_block_id": focused,
                  "layers": [{"blocks": [{"block_id": bid}]}]}
        return json.dumps({"session_id": "s", "windows": [window], "clients": [app] if connected else []})

    @patch.object(subprocess, "run")
    @patch.object(rex, "rex")
    def test_jump_to_selected_pane_only_inspects_and_selects(self, cli, run):
        cli.side_effect = [self.session_view(focused="b"), ""]
        self.assertEqual(rex.focus_block("b", activate=False), "s")
        run.assert_not_called()
        self.assertEqual(cli.call_count, 2)
        self.assertEqual(cli.call_args_list[0].args, ("session", "inspect", "b", "--json"))
        self.assertEqual(cli.call_args.args[3], "session.select")

    @patch.object(subprocess, "run")
    @patch.object(rex, "rex")
    def test_select_window_before_focus(self, cli, run):
        cli.side_effect = [self.session_view(), "", ""]
        self.assertEqual(rex.focus_block("b"), "s")
        run.assert_called_once_with(["/usr/bin/open", "-a", "Rex"], check=True, timeout=3)
        self.assertEqual(cli.call_args_list[-2].args,
                         ("-C", "mac", "do", "session.select", "session_id=s", "window_id=w", "--json"))
        self.assertEqual(cli.call_args.args, ("block", "focus", "-s", "s", "b"))

    @patch.object(subprocess, "run")
    @patch.object(rex, "rex")
    def test_missing_client_keeps_unread(self, cli, run):
        cli.return_value = self.session_view(connected=False, bid="a")
        self.finish("a")
        with self.assertRaises(ValueError):
            self.ui.mouse(["tasks", "unread", "other"])
        self.assertIn("a", self.ui.unread)

    def test_overview_age_filter_only_affects_resting_rows(self):
        for bid, status in (("a", "working"), ("b", "blocked"), ("c", "error"),
                            ("d", "idle"), ("e", "done"), ("f", "idle")):
            self.state(bid, status)
        self.finish("g")
        with patch.object(rex, "time", return_value=3600):
            for r in self.ui.agents.values():
                r["since"] = 1800
            self.ui.agents["f"]["since"] = 1801
            rows = list(self.ui.task_rows())
        items = rex.overview_items(rows, 90)
        self.assertEqual({item.split("\t")[0] for item in items}, set("abcf"))
        self.assertEqual(len(rows), 7)
        self.assertEqual(self.ui.target("unread", "a"), "g")

    def test_overview_keeps_only_current_public_reply(self):
        self.state("a", "working")
        packet = dict(block="a", app="Codex", session="chat", event="PreToolUse",
                      activity="正在处理消息", call="1")
        self.ui.activity(packet)
        self.state("a", "blocked")
        self.assertEqual(next(self.ui.task_rows())[-1], "正在处理消息")
        self.state("a", "done")
        self.ui.activity(dict(packet, event="Stop", activity="处理完成"))
        self.ui.activity(dict(packet, event="Stop", session="other", activity="另一条消息"))
        self.assertEqual(next(self.ui.task_rows())[-1], "处理完成")
        self.state("a", "working")
        self.assertEqual(next(self.ui.task_rows())[-1], "")
        self.ui.activity(packet)
        self.ui.remove("a")
        self.assertNotIn("a", self.ui.public_updates)

    def test_overview_multiline_and_control_characters(self):
        item, = rex.overview_items([["block:1", "空闲", "Codex", "repo", "修复\n任务",
                                     "03:20", "回复\x00\t\x1b[31m"]], 85)
        self.assertTrue(item.startswith("block:1\t"))
        self.assertEqual(item.count("\n"), 1)
        self.assertEqual(item.count("\t"), 1)
        self.assertNotIn("\x00", item)
        self.assertNotIn("\x1b[31m", item)
        self.assertIn("回复", item)

    @patch.object(rex, "task_rows")
    @patch.object(subprocess, "run")
    def test_overview_refresh_and_selection(self, run, rows):
        rows.side_effect = [[], [["b", "运行中", "Codex", "repo", "title", "45:00", "progress"]]]
        run.side_effect = [subprocess.CompletedProcess([], 1, "prog\nctrl-r\n"),
                           subprocess.CompletedProcess([], 0, "prog\n\nb\n")]
        self.assertEqual(rex.overview(), "b")
        self.assertIn("prog", run.call_args.args[0])
        self.assertIn("progress", run.call_args.kwargs["input"])

    @patch.object(rex, "task_rows", return_value=[])
    @patch.object(rex.socket, "socket")
    @patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 130))
    def test_overview_escape_never_focuses(self, run, sock, rows):
        rex.task_command("overview", "")
        sock.assert_not_called()
