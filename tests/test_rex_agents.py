"""Run with python3 -B -m unittest discover -s tests."""
from concurrent.futures import Future
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".config/sketchybar/plugins"))
import rex_agents as rex


class MacSessionHistoryTests(unittest.TestCase):
    @patch.object(rex, "mac_sessions")
    def test_toggles_full_ids_without_recording_same_session_twice(self, probe):
        a, b, c = "local/session:a", "mini/session:same", "mac/session:same"
        probe.side_effect = [[a], [b], [b], [], [c], [c, b], [b, c]]
        with rex.ThreadPoolExecutor(max_workers=1) as pool:
            history = rex.MacSessionHistory(pool)
            for _ in range(5):
                history.next_poll = 0
                history.tick(pool)
                history.probe.result(timeout=2)
                history.next_poll = float("inf")
                history.tick(pool)
            self.assertEqual(history.recent, [c, b, a])
            history.jump("session:same")
            history.future.result(timeout=2)
            probe.assert_called_with("session:same", c, b, a)
            history.jump("session:same")
            history.future.result(timeout=2)
            probe.assert_called_with("session:same", b, c, a)

    @patch.object(rex, "mac_sessions")
    def test_cached_jump_bypasses_pending_probe_and_discards_stale_result(self, probe):
        a, b = "local/session:a", "mini/session:b"
        gate = Future()
        samples = Mock()
        samples.submit.return_value = gate
        probe.return_value = [b, a]
        with rex.ThreadPoolExecutor(max_workers=1) as pool:
            history = rex.MacSessionHistory(pool)
            history.recent = [b, a]
            history.tick(samples)
            history.jump("session:b")
            history.future.result(timeout=2)
            probe.assert_called_once_with("session:b", b, a)
            self.assertFalse(gate.done())
            gate.set_result([b])
            history.tick(samples)
            self.assertEqual(history.recent, [a, b])

    @patch.object(rex, "mac_sessions", return_value=[])
    def test_ready_probe_is_used_before_jump(self, probe):
        with rex.ThreadPoolExecutor(max_workers=1) as pool:
            history = rex.MacSessionHistory(pool)
            history.probe = Future()
            history.probe.set_result(["mini/session:a"])
            history.jump("session:b")
            history.future.result(timeout=2)
            probe.assert_called_once_with("session:b", "mini/session:a")

    @patch.object(subprocess, "check_output")
    def test_history_uses_opaque_ids_and_ignores_failed_probes(self, run):
        run.return_value = "mini/session:a\nmac/session:b\n"
        self.assertEqual(rex.mac_sessions("session:a", "mac/session:b"),
                         ["mini/session:a", "mac/session:b"])
        self.assertEqual(run.call_args.args[0][-2:], ["session:a", "mac/session:b"])
        run.side_effect = subprocess.TimeoutExpired("osascript", 2)
        self.assertEqual(rex.mac_sessions(), [])

    def test_older_listener_rejects_session_jump(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(rex, "ROOT", Path(tmp)):
            (Path(tmp) / "lock").write_text("overview-v2\n")
            with self.assertRaises(ValueError):
                rex.task_command("last-session", "session:a")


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

    @patch.object(rex, "rex")
    @patch.object(subprocess, "check_output")
    def test_manual_read_requires_frontmost_active_window_and_exact_pane(self, osa, cli):
        osa.return_value = ""
        self.assertIsNone(rex.focused_block(foreground_only=True))
        self.assertIn("if frontmost", osa.call_args.args[0][-1])
        cli.assert_not_called()
        osa.return_value = "host/session:visible"
        cli.return_value = json.dumps({"active_window_id": "active", "windows": [
            {"window_id": "hidden", "focused_block_id": "remembered"},
            {"window_id": "active", "focused_block_id": "selected"}]})
        self.assertEqual(rex.focused_block(foreground_only=True), "selected")
        cli.assert_called_once_with("session", "inspect", "session:visible", "--json")
        osa.side_effect = subprocess.TimeoutExpired("osascript", 1)
        self.assertIsNone(rex.focused_block(foreground_only=True))

    def test_manual_read_probe_only_clears_focused_completion(self):
        pool = Mock()
        self.ui.sync_manual_reads(pool)
        pool.submit.assert_not_called()
        self.finish("a")
        self.finish("b")
        recent = list(self.ui.recent)
        with patch.object(rex, "monotonic", return_value=10):
            for focus in (None, "picker", "b"):
                pool.submit.reset_mock()
                pool.submit.return_value = Future()
                self.ui.read_after = 0
                self.ui.sync_manual_reads(pool)
                self.ui.sync_manual_reads(pool)
                pool.submit.assert_called_once_with(rex.focused_block, foreground_only=True)
                self.assertEqual(list(self.ui.unread), ["a", "b"])
                pool.submit.return_value.set_result(focus)
                self.ui.sync_manual_reads(pool)
        self.assertEqual(list(self.ui.unread), ["a"])
        self.assertEqual(self.ui.target("unread", "b"), "a")
        self.assertEqual(self.ui.recent, recent)
        rows = {row[0]: row[1] for row in self.ui.task_rows()}
        self.assertEqual(rows["a"], "未查看")
        self.assertNotEqual(rows["b"], "未查看")

    def test_delayed_manual_focus_never_reads_a_later_completion(self):
        self.finish("a")
        pool = Mock()
        pool.submit.return_value = Future()
        self.ui.sync_manual_reads(pool)
        self.finish("a")
        self.finish("b")
        pool.submit.return_value.set_result("a")
        self.ui.sync_manual_reads(pool)
        self.assertEqual(list(self.ui.unread), ["a", "b"])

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
        self.assertIn("--preview-window=right:42%:wrap", run.call_args.args[0])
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
        return json.dumps({"session_id": "s", "active_window_id": "w", "windows": [window],
                           "clients": [app] if connected else []})

    @patch.object(subprocess, "run")
    @patch.object(rex, "rex")
    def test_jump_to_selected_pane_only_inspects_and_selects(self, cli, run):
        cli.side_effect = [self.session_view(focused="b"), ""]
        self.assertEqual(rex.focus_block("b", activate=False), "s")
        run.assert_not_called()
        self.assertEqual(cli.call_count, 2)
        self.assertEqual(cli.call_args_list[0].args, ("session", "inspect", "b", "--json"))
        self.assertEqual(cli.call_args.args[3], "session.select")

    @patch.object(rex, "rex")
    def test_inactive_tab_remembers_target_but_still_needs_window_focus(self, cli):
        view = json.loads(self.session_view(focused="b"))
        view["active_window_id"] = "other"
        cli.side_effect = [json.dumps(view), "", ""]
        self.assertEqual(rex.focus_block("b", activate=False), "s")
        self.assertEqual([call.args for call in cli.call_args_list], [
            ("session", "inspect", "b", "--json"),
            ("window", "focus", "w", "-s", "s"),
            ("-C", "mac", "do", "session.select", "session_id=s", "window_id=w", "--json"),
        ])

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

    def test_close_only_invoking_overview_layer(self):
        pane = {"block_id": "picker", "label": "agent-overview"}
        layer = {"kind": "floating", "blocks": [pane]}
        view = {"session_id": "source", "windows": [{"window_id": "win", "layers": [layer]}]}
        for kind, label, bid, count in [("floating", "agent-overview", "picker", 1),
                                       ("base", "agent-overview", "picker", 1),
                                       ("floating", "agent-picker", "picker", 1),
                                       ("floating", "agent-overview", "other", 1),
                                       ("floating", "agent-overview", "picker", 2)]:
            layer.update(kind=kind, blocks=[dict(pane, label=label, block_id=bid)] * count)
            with patch.object(rex, "rex", return_value=json.dumps(view)) as cli:
                rex.close_overview("source", "picker")
                if (kind, label, bid, count) == ("floating", "agent-overview", "picker", 1):
                    self.assertEqual(cli.call_args.args, ("block", "close", "-s", "source", "-w", "win", "picker"))
                else:
                    cli.assert_called_once_with("session", "inspect", "source", "--json")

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
        self.assertEqual(rex.overview(), ("b", "b"))
        self.assertIn("--preview-window=right:42%:wrap", run.call_args.args[0])
        self.assertIn("prog", run.call_args.args[0])
        self.assertIn("progress", run.call_args.kwargs["input"])

    @patch.object(rex, "task_rows", return_value=[])
    @patch.object(rex.socket, "socket")
    @patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 130))
    def test_overview_escape_never_focuses(self, run, sock, rows):
        rex.task_command("overview", "")
        sock.assert_not_called()


class Reviews(unittest.TestCase):
    def setUp(self):
        from contextlib import ExitStack
        stack = ExitStack()
        self.addCleanup(stack.close)
        home = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.cwd = home / "app with spaces"
        self.cwd.mkdir()
        stack.enter_context(patch.object(rex.reviews, "DIRECTORY", home / "reviews"))
        stack.enter_context(patch.object(rex.dispatch, "ROOT", home / "dispatch"))
        stack.enter_context(patch.object(rex.dispatch, "SOCKET", home / "tasks.sock"))
        self.config = home / "worktree-checks.json"
        stack.enter_context(patch.object(rex.reviews.checks, "CONFIG", self.config))
        stack.enter_context(patch.dict(os.environ, REX_BLOCK=""))
        self.pool = stack.enter_context(rex.ThreadPoolExecutor(max_workers=2))
        self.cli = Mock(return_value=json.dumps({"foreground": {"cwd": str(self.cwd)}}))
        self.restart()

    def restart(self):
        self.ui = rex.Island(recorder=rex.reviews.Recorder(self.pool, self.cli))

    def state(self, state, pid=42, **fields):
        self.ui.records["block:1"] = {"": dict(app="Codex", state=state, owner={"pid": pid}, **fields)}
        self.ui.refresh("block:1")

    def mark(self, row=None):
        row = row or next(self.ui.task_rows())
        return self.ui.reviews.request(row[0], row[8], self.ui.agents.get(row[0]))

    def finish(self):
        self.state("working")
        self.mark()
        self.state("blocked")
        self.ui.labels["block:1"] = "private title"
        self.ui.public_updates["block:1"] = ("secret", "private answer")
        self.state("done", updated_at="2026-12-25T00:00:00Z")
        key = self.ui.reviews.turns["block:1"].completed.result(timeout=2)
        return "review:" + key, rex.reviews.pending()[key]

    def rows(self):
        return rex.reviews.combine(list(self.ui.task_rows()), rex.reviews.pending())

    def register(self, task="block:1", client="codex"):
        receipt = dict(block_id=task, session_id="session:new", window_id="window:1",
                       label="demo", client=client, cwd=str(self.cwd), prompt="private task")
        rex.dispatch.register(receipt, os.getpid())
        return receipt["task_id"]

    def test_preview_matches_review_turn_and_works_offline(self):
        self.repository()
        key, record = self.finish()
        with patch.object(rex, "task_rows", return_value=list(self.ui.task_rows())) as rows, \
                patch("sys.stdout", new_callable=io.StringIO) as output, patch.object(rex, "rex") as cli:
            rex.preview(key)
            self.assertIn("private answer", output.getvalue())
            rows.return_value = [["block:1", "运行中", "Codex", "repo", "new", "00:12", "later reply"]]
            rex.preview(key)
            self.assertNotIn("later reply", output.getvalue())
            rows.side_effect = ConnectionRefusedError
            output.seek(0)
            output.truncate()
            rex.preview(key)
            self.assertIn("待验收", output.getvalue())
            self.assertIn(str(self.cwd), output.getvalue())
            cli.assert_not_called()
        self.assertEqual(rex.reviews.pending()[key[7:]], record)

    def test_preview_live_status_and_directory(self):
        self.repository()
        self.state("working")
        with patch.object(rex, "task_rows", return_value=list(self.ui.task_rows())), \
                patch.object(rex, "rex", self.cli), patch("sys.stdout", new_callable=io.StringIO) as output:
            rex.preview("block:1")
        self.assertIn("运行中", output.getvalue())
        self.assertIn("main  ·  0 项变更", output.getvalue())

    def test_dispatch_first_result_survives_later_turn_and_acceptance(self):
        self.repository()
        task = self.register()
        self.begin_review()
        self.state("working", progress=41)
        self.ui.public_updates[task] = ("secret", "live progress")
        with patch.object(rex.dispatch, "live_rows", return_value={task: next(self.ui.task_rows())}):
            code, response = rex.dispatch.query("status", [task], 0)
            self.assertEqual(code, 0)
            status = response["tasks"][0]
            self.assertEqual(status["activity"], "live progress")
            self.assertEqual(status["progress"], 41)
        (self.cwd / "clean").write_text("updated")
        self.state("done")
        self.assertTrue(self.ui.reviews.turns[task].completed.result(timeout=5))
        result = rex.dispatch.read_task(task)
        self.assertEqual(result["state"], "completed")
        key = result["review_key"]
        self.assertTrue(key)
        self.assertEqual(result["git"]["files"], 1)
        self.assertIn(task, self.ui.unread)
        self.assertNotIn("live progress", json.dumps(result))
        self.assertNotIn("private task", json.dumps(result))
        path = rex.reviews.DIRECTORY / (key + ".json")
        with patch("builtins.print"):
            rex.reviews.checks.run(self.cwd.as_posix(), [("Unit", ["true"])], path)
        rex.reviews.checks.accept({path: json.loads(path.read_text())})
        self.begin_review()
        self.ui.public_updates[task] = ("next", "unrelated answer")
        (self.cwd / "new file").touch()
        self.state("done")
        self.assertFalse(self.ui.reviews.turns[task].completed.result(timeout=5))
        self.assertFalse(rex.reviews.pending())
        with patch.object(rex.dispatch, "live_rows", return_value={task: next(self.ui.task_rows())}):
            code, response = rex.dispatch.query("result", [task], 0)
        self.assertEqual(code, 0)
        output = response["tasks"][0]
        self.assertEqual(output["checks"]["items"][0]["code"], 0)
        self.assertEqual(output["git"], result["git"])
        self.assertNotIn("unrelated answer", json.dumps(response))
        self.assertEqual(output["review_key"], key)

    def test_dispatch_no_change_still_has_pending_review(self):
        self.repository()
        task = self.register()
        self.begin_review()
        with patch.dict(os.environ, REX_BLOCK=task, REX_DISPATCH_ID=task), \
                patch.object(rex.dispatch, "live_rows", return_value={}), \
                patch("sys.stdin", io.TextIOWrapper(io.BytesIO(b"No defects found"))):
            rex.dispatch.report(False)
        self.state("done")
        key = self.ui.reviews.turns[task].completed.result(timeout=5)
        self.assertTrue(key)
        self.assertEqual(rex.dispatch.query("wait", [task], 0)[0], 0)
        result = rex.dispatch.query("result", [task], 0)[1]["tasks"][0]
        self.assertEqual(result["summary"], "No defects found")
        self.assertEqual(result["git"]["files"], 0)
        self.assertEqual(result["review_key"], key)
        self.assertEqual(list(rex.reviews.pending()), [key])

    def test_cursor_dispatch_can_recover_stop_only_from_exact_owner(self):
        task = self.register(client="cursor")
        pid = os.getpid()
        self.ui.fallback[task] = dict(app="Cursor", state="idle", owner=("Cursor", pid))
        self.ui.refresh(task)
        packet = dict(block=task, app="Cursor", event="Stop", session="child")
        for sender in (None, pid + 1):
            self.ui.activity(dict(packet, cursor_pid=sender))
            self.assertEqual(rex.dispatch.read_task(task)["state"], "launched")
        self.ui.activity(dict(packet, cursor_pid=pid))
        receipt = rex.dispatch.read_task(task)
        self.assertEqual(receipt["state"], "completed")
        row, = self.rows()
        self.assertEqual(row[0], "review:" + receipt["review_key"])
        self.assertEqual(next(self.ui.task_rows())[10], pid)

    def test_report_before_listener_finish_reuses_single_review(self):
        task = self.register()
        self.state("working", pid=os.getpid())
        with patch.dict(os.environ, REX_BLOCK=task, REX_DISPATCH_ID=task), \
                patch.object(rex.dispatch, "live_rows", return_value=None), \
                patch("sys.stdin", io.TextIOWrapper(io.BytesIO(b"finished"))):
            rex.dispatch.report(False)
        self.state("done", pid=os.getpid())
        key = self.ui.reviews.turns[task].completed.result(timeout=5)
        self.assertEqual(key, rex.dispatch.read_task(task)["review_key"])
        row, = self.rows()
        self.assertEqual(row[0], "review:" + key)
        self.assertEqual(len(rex.reviews.pending()), 1)

    def test_dispatch_wait_handles_input_timeout_and_lost_owner(self):
        task = self.register()
        self.state("idle")
        self.assertEqual(rex.dispatch.query("wait", [task], 0)[0], 124)
        self.state("working")
        self.assertEqual(rex.dispatch.query("result", [task], 0)[0], 4)
        self.state("blocked", kind="permission")
        code, response = rex.dispatch.query("wait", [task], 60)
        self.assertEqual(code, 3)
        self.assertEqual(response["tasks"][0]["needs"], "permission")
        self.state("working", pid=70)
        self.assertEqual(rex.dispatch.read_task(task)["state"], "interrupted")
        self.assertEqual(rex.dispatch.query("wait", [task], 0)[0], 1)

    def test_dispatch_failure_and_removed_block(self):
        task = self.register()
        self.state("working")
        self.state("error")
        self.assertEqual(rex.dispatch.read_task(task)["state"], "failed")
        task = self.register("block:2", "claude")
        self.ui.records[task] = {"": dict(app="claude-code", state="working", owner={"pid": 2})}
        self.ui.refresh(task)
        self.ui.remove(task)
        self.assertEqual(rex.dispatch.read_task(task)["state"], "interrupted")

    def test_dispatch_exit_before_first_event_is_not_completion(self):
        task = self.register()
        with patch("os.kill", side_effect=ProcessLookupError), \
                patch.object(rex.dispatch, "time", return_value=rex.time() + 3):
            code, response = rex.dispatch.query("wait", [task], 1)
        self.assertEqual(code, 1)
        self.assertEqual(response["tasks"][0]["reason"], "client_exited")

    def test_dispatch_parent_scope_and_offline_report(self):
        with patch.dict(os.environ, REX_BLOCK="block:parent"):
            first = self.register()
            second = self.register("block:2")
        self.register("block:3")
        with patch.dict(os.environ, REX_BLOCK="block:parent"):
            self.assertEqual(set(rex.dispatch.children()), {first, second})
            with self.assertRaises(ValueError):
                rex.dispatch.report(False)
        for child in (first, second):
            with patch.dict(os.environ, REX_BLOCK=child, REX_DISPATCH_ID=child), \
                    patch("sys.stdin", io.TextIOWrapper(io.BytesIO("交付结果".encode()))):
                rex.dispatch.report(child == second)
            self.assertEqual(rex.dispatch.path_for(child).stat().st_mode & 0o777, 0o600)
        code, result = rex.dispatch.query("result", [second, first], 0)
        self.assertEqual(code, 1)
        self.assertEqual([t["state"] for t in result["tasks"]], ["failed", "completed"])
        self.assertEqual(result["tasks"][1]["summary"], "交付结果")
        records = rex.reviews.pending()
        self.assertEqual(set(records), {task["review_key"] for task in result["tasks"]})
        for task in result["tasks"]:
            self.assertEqual(records[task["review_key"]]["block"], task["task_id"])
            self.assertNotIn("summary", records[task["review_key"]])
        with patch.dict(os.environ, REX_BLOCK=first, REX_DISPATCH_ID=first), \
                patch("sys.stdin", io.TextIOWrapper(io.BytesIO(b"overwrite"))), self.assertRaises(ValueError):
            rex.dispatch.report(False)
        for invalid in ("../parent", "block:../foo", "block:missing"):
            with self.assertRaises(ValueError):
                rex.dispatch.read_task(invalid)

    def test_ordinary_changes_stay_live_until_manual_review(self):
        self.repository()
        self.begin_review()
        (self.cwd / "clean").write_text("updated")
        self.state("done")
        turn = self.ui.reviews.turns["block:1"]
        self.assertFalse(turn.completed.result(timeout=5))
        self.assertFalse(rex.reviews.DIRECTORY.exists())
        self.assertEqual(self.rows()[0][1], "未查看")
        (self.cwd / "unrelated").touch()
        row = next(self.ui.task_rows())
        key = self.mark(row)
        self.assertTrue(key)
        self.assertEqual(self.mark(row), key)
        self.assertEqual(list(rex.reviews.pending()), [key])
        self.assertEqual(rex.reviews.pending()[key]["git"]["files"], 1)
        self.assertEqual(self.rows()[0][1], "待验收·未读")
        with patch("builtins.print"), patch("builtins.input", return_value="y"):
            rex.reviews.accept_selected(["review:" + key], rex.reviews.pending())
        self.mark(row)
        self.assertFalse(rex.reviews.pending())

    def test_mark_active_is_scoped_to_one_turn_and_owner(self):
        self.state("working")
        row = next(self.ui.task_rows())
        self.state("blocked")
        self.mark(row)
        self.assertIn("本轮完成后加入验收", self.rows()[0][6])
        self.assertFalse(rex.reviews.pending())
        stamp = "2026-12-25T00:00:00Z"
        self.state("done", updated_at=stamp)
        key = self.ui.reviews.turns["block:1"].completed.result(timeout=5)
        self.assertTrue(key)
        self.state("working")
        with self.assertRaisesRegex(ValueError, "轮次"):
            self.mark(row)
        self.state("done", updated_at=stamp)
        self.assertFalse(self.ui.reviews.turns["block:1"].completed.result(timeout=5))
        self.assertEqual(len(self.rows()), 2)
        self.state("working")
        replaced = next(self.ui.task_rows())
        self.mark(replaced)
        self.state("working", pid=43)
        with self.assertRaisesRegex(ValueError, "轮次"):
            self.mark(replaced)
        self.state("idle", pid=43)
        self.assertFalse(self.ui.reviews.turns["block:1"].completed.result(timeout=5))
        self.assertEqual(list(rex.reviews.pending()), [key])

    def test_discovered_idle_requires_manual_review_and_has_no_baseline(self):
        self.state("idle")
        row = next(self.ui.task_rows())
        self.assertFalse(rex.reviews.pending())
        self.mark(row)
        key = self.ui.reviews.turns["block:1"].completed.result(timeout=5)
        record = rex.reviews.pending()[key]
        self.assertNotIn("git", record)
        self.assertIsNone(record["elapsed"])
        self.assertIn("待验收", rex.overview_items(self.rows(), 100)[0])
        self.assertEqual(record["cwd"], str(self.cwd))

    def test_manual_review_during_collection_uses_original_turn(self):
        from threading import Event
        started, release = Event(), Event()

        def summarize(start, finished):
            started.set()
            release.wait(5)
            return {"warning": "partial"}

        with patch.object(rex.reviews.changes, "summarize", side_effect=summarize):
            self.state("working")
            self.state("done")
            turn = self.ui.reviews.turns["block:1"]
            self.assertTrue(started.wait(5))
            self.mark()
            self.state("working")
            release.set()
            key = turn.completed.result(timeout=5)
        self.assertEqual(rex.reviews.pending()[key]["git"], {"warning": "partial"})
        self.assertFalse(self.ui.reviews.turns["block:1"].requested)

    def test_missing_review_path_is_checked_by_removal_helper(self):
        old = str(self.cwd / "moved")
        record = dict(block="b", cwd=old, git={"root": old, "branch": "feat/example"})
        remove = Mock(return_value=False)
        with patch("runpy.run_path", return_value={"remove_from_overview": remove}):
            self.assertFalse(rex.remove_worktree("review:key", record))
        remove.assert_called_once_with(old, "b", record["git"], rex.task_rows, live_pane=False)

    def test_overview_remove_shortcut_keeps_query(self):
        rows = [["block:1", "完成", "Codex", "demo", "title", "00:01", ""]]
        with patch.object(rex, "task_rows", return_value=rows), \
                patch.object(rex, "remove_worktree", return_value=True) as remove, \
                patch.object(subprocess, "run", side_effect=[
                    subprocess.CompletedProcess([], 0, "demo\nctrl-d\nblock:1\n"),
                    subprocess.CompletedProcess([], 130)]) as run:
            rex.overview()
        remove.assert_called_once_with("block:1", None)
        argv = run.call_args.args[0]
        self.assertIn("ctrl-d", " ".join(argv))
        self.assertEqual(argv[argv.index("--query") + 1], "demo")
        self.assertIn("已移除工作树", " ".join(argv))

    def test_overview_keep_for_dispatch_and_pending_review(self):
        bid = self.register()
        self.state("working")
        for target in ("live", "review"):
            if target == "review":
                self.state("done")
                key = self.ui.reviews.turns[bid].completed.result(timeout=5)
                with rex.dispatch.edit(rex.dispatch.path_for(bid)) as data:
                    data["keep"] = False
            selected = bid if target == "live" else "review:" + key
            with patch.object(rex, "task_rows", side_effect=lambda: list(self.ui.task_rows())), \
                    patch.object(subprocess, "run", side_effect=[
                        subprocess.CompletedProcess([], 0, f"Codex\nctrl-k\n{selected}\n"),
                        subprocess.CompletedProcess([], 130)]) as run:
                rex.overview()
            self.assertTrue(rex.dispatch.read_task(bid)["keep"])
            self.assertIn("ctrl-k", " ".join(run.call_args.args[0]))
            self.assertIn("已保留派发终端", " ".join(run.call_args.args[0]))

    def test_overview_manual_review_via_listener(self):
        control = Mock()

        def respond(packet, address):
            self.assertEqual(address, rex.SOCK)
            sender, mode, args = json.loads(packet)
            self.assertEqual((sender, mode), ("tasks", "review"))
            rex.handle_review(self.ui, control, "reply", args)

        self.state("working")
        self.state("done")
        self.assertFalse(self.ui.reviews.turns["block:1"].completed.result(timeout=5))
        old = next(self.ui.task_rows())
        with patch.object(rex.socket, "socket") as sock:
            client = sock.return_value.__enter__.return_value
            client.sendto.side_effect = respond
            client.recv.side_effect = lambda size: control.sendto.call_args.args[0]
            with patch.object(rex, "task_rows", side_effect=lambda: list(self.ui.task_rows())), \
                    patch.object(subprocess, "run", side_effect=[
                        subprocess.CompletedProcess([], 0, "Codex\nctrl-b\nblock:1\n"),
                        subprocess.CompletedProcess([], 130)]) as run:
                rex.overview()
            self.assertIn("Codex", run.call_args.args[0])
            self.assertIn("待验收·未读", run.call_args.kwargs["input"])
            self.state("working")
            with self.assertRaisesRegex(ValueError, "轮次"):
                rex.request_review(old)
            self.assertEqual(len(rex.reviews.pending()), 1)

    def test_overview_pick_legacy_listener_uses_two_fields(self):
        with patch.object(rex, "ROOT", self.cwd), patch.dict(os.environ, REX_BLOCK="picker"):
            for version in (None, "", "old"):
                if version is not None:
                    (self.cwd / "lock").write_text(version)
                self.assertEqual(rex.overview_pick("block:1", "review:key"), ["block:1", "picker"])

    def test_overview_enter_closes_then_jumps_without_second_prompt(self):
        (self.cwd / "lock").write_text("overview-v2\n")
        key, record = self.finish()
        for mode in ("review", "later", "ordinary"):
            if mode == "later":
                self.state("working")
                self.state("done")
                self.ui.reviews.turns["block:1"].completed.result(timeout=5)
            selected = "block:1" if mode == "ordinary" else key
            events = []
            with patch.object(rex, "ROOT", self.cwd), patch.dict(os.environ, REX_BLOCK="picker", REX_LAUNCH_SOURCE="source"), \
                    patch.object(rex, "task_rows", side_effect=lambda: list(self.ui.task_rows())), \
                    patch.object(rex, "rex", self.cli), patch.object(rex.socket, "socket") as sock, \
                    patch.object(rex, "close_overview", side_effect=lambda *args: events.append(args)), \
                    patch.object(rex, "focus_block", side_effect=lambda bid, **kw: events.append((bid,))), \
                    patch("builtins.input", side_effect=AssertionError), \
                    patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
                        [], 0, f"query\n\n{selected}\n")) as pick:
                rex.task_command("overview", "")
                self.assertEqual(pick.call_count, 1)
                payload = sock.return_value.__enter__.return_value.sendto.call_args.args[0]
                self.ui.mouse(json.loads(payload))
            self.assertEqual(events, [("source", "picker"), ("block:1",)])
            self.assertEqual("block:1" in self.ui.unread, mode == "later")
            self.assertEqual(rex.reviews.pending()[key[7:]], record)

    def test_offline_review_visits_existing_checkout_without_accepting(self):
        key, record = self.finish()
        find = Mock(return_value=("project", "repo", "original"))
        with patch.object(rex, "task_rows", return_value=[]), \
                patch("runpy.run_path", return_value={"review_destination": find}), \
                patch.dict(os.environ, REX_LAUNCH_SOURCE="linked"), \
                patch.object(rex, "remember_switch") as remember, \
                patch.object(rex, "focus_block", return_value="project") as focus, \
                patch("builtins.input", side_effect=AssertionError), \
                patch.object(subprocess, "run", side_effect=[
                    subprocess.CompletedProcess([], 0, f"query\n\n{key}\n")]):
            rex.task_command("overview", "")
        find.assert_called_once_with(str(self.cwd), {})
        focus.assert_called_once_with("original", activate=False, expected_session="project")
        remember.assert_called_once_with("linked", "project")
        self.assertEqual(rex.reviews.pending()[key[7:]], record)

    def test_offline_enter_shows_inline_notice_without_prompt(self):
        key, _ = self.finish()
        with patch.object(rex, "visit_review_checkout", return_value=False), \
                patch.object(rex, "task_rows", return_value=[]), \
                patch("builtins.input", side_effect=AssertionError), \
                patch.object(subprocess, "run", side_effect=[
                    subprocess.CompletedProcess([], 0, f"query\n\n{key}\n"),
                    subprocess.CompletedProcess([], 130)]) as pick:
            self.assertIsNone(rex.overview())
        self.assertIn("原 Agent 已离线", " ".join(pick.call_args.args[0]))
        self.assertIn("query", pick.call_args.args[0])

    def test_manual_focus_reads_review_without_acceptance(self):
        key, record = self.finish()
        self.assertEqual(self.rows()[0][1], "待验收·未读")
        pool = Mock()
        pool.submit.return_value = Future()
        self.ui.sync_manual_reads(pool)
        pool.submit.return_value.set_result("block:1")
        self.ui.sync_manual_reads(pool)
        self.assertEqual(self.rows()[0][1], "待验收")
        self.assertEqual(rex.reviews.pending()[key[7:]], record)

    def test_older_review_visit_is_preserved_until_manual_return(self):
        key, _ = self.finish()
        self.state("working")
        self.state("done")
        with patch.object(rex, "rex", self.cli), patch.object(rex, "focus_block"), \
                patch.object(rex, "close_overview"), patch.object(rex, "remember_switch"):
            self.ui.mouse(["tasks", "pick", ["block:1", "picker", "source", key]])
        pool = Mock()
        for bid in ("block:1", "other", "block:1"):
            self.assertIn("block:1", self.ui.unread)
            self.ui.read_after = 0
            pool.submit.return_value = Future()
            self.ui.sync_manual_reads(pool)
            pool.submit.return_value.set_result(bid)
            self.ui.sync_manual_reads(pool)
        self.assertNotIn("block:1", self.ui.unread)

    def test_read_and_accept_are_independent(self):
        key, record = self.finish()
        self.state("idle")
        row, = self.rows()
        self.assertEqual(row[1], "待验收·未读")
        self.assertEqual(row[-1], "private answer")
        with patch.object(rex, "focus_block", return_value=None):
            self.ui.mouse(["tasks", "pick", ["block:1", "source"]])
        self.assertNotIn("block:1", self.ui.unread)
        self.assertEqual(self.rows()[0][1], "待验收")
        path, = rex.reviews.DIRECTORY.glob("*.json")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(rex.reviews.DIRECTORY.stat().st_mode & 0o777, 0o700)
        self.assertEqual(set(json.loads(path.read_text())),
                         {"block", "app", "cwd", "finished", "elapsed", "status_time"})
        self.assertNotIn("private answer", path.read_text())
        self.assertNotIn("private title", path.read_text())
        with patch("builtins.print"), patch("builtins.input", side_effect=["", "y"]):
            rex.reviews.action(key, record, "ctrl-x", self.cli, {})
            self.assertTrue(path.exists())
            rex.reviews.action(key, record, "ctrl-x", self.cli, {})
        self.assertFalse(self.rows())
        self.assertFalse(rex.reviews.pending())
        self.assertIn("block:1", self.ui.agents)

    def test_restart_and_removed_block_keep_old_reviews(self):
        key, record = self.finish()
        self.restart()
        self.state("done", updated_at="2026-12-25T00:00:00Z")
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0][0], key)
        self.ui.remove("block:1")
        row, = self.rows()
        self.assertEqual(row[6], str(self.cwd))
        row[5] = "999:59"
        self.assertEqual(len(rex.overview_items([row], 100)), 1)
        with self.assertRaisesRegex(ValueError, "离线"):
            rex.reviews.action(key, record, "", self.cli, {})

    def test_old_review_never_targets_new_turn(self):
        first, older = self.finish()
        self.state("working")
        self.assertEqual(len(self.rows()), 2)
        second, newer = self.finish()
        self.assertNotEqual(first, second)
        self.assertEqual(len(rex.reviews.pending()), 2)
        live = {row[0]: row for row in self.ui.task_rows()}
        self.assertFalse(rex.reviews.jump_match(first, older, live, self.cli))
        with self.assertRaisesRegex(ValueError, "切换任务"):
            rex.reviews.action(first, dict(older, cwd="/different"), "", self.cli, live)
        self.assertEqual(rex.reviews.action(second, newer, "", self.cli, live), "block:1")
        with patch("builtins.print"), patch("builtins.input", return_value="y"):
            rex.reviews.action(first, older, "ctrl-x", self.cli, live)
        self.assertEqual(set(rex.reviews.pending()), {second.removeprefix("review:")})
        self.assertIn("block:1", self.ui.unread)

    def test_no_review_for_passive_discovery_error_or_owner_change(self):
        self.state("done")
        self.state("working")
        self.state("error")
        self.state("idle")
        self.state("working")
        self.state("done", pid=43)
        self.assertFalse(self.ui.reviews.turns)
        self.assertFalse(rex.reviews.pending())

    def test_tools_and_manual_checks_use_recorded_directory(self):
        key, record = self.finish()
        self.ui.remove("block:1")
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1)) as run:
            for shortcut, tool in (("ctrl-g", "gitu"), ("ctrl-n", "nvim")):
                rex.reviews.action(key, record, shortcut, self.cli, {})
                run.assert_called_with([tool], cwd=str(self.cwd), check=True)
            run.reset_mock()
            with patch.object(rex.reviews.checks, "project", return_value=(str(self.cwd), str(self.cwd))), \
                    patch("builtins.print"), patch("builtins.input", side_effect=[
                    "test", "", "test 'a b' ';'", "y", ""]) as prompt:
                rex.reviews.action(key, record, "ctrl-t", self.cli, {})
                run.assert_not_called()
                rex.reviews.action(key, record, "ctrl-t", self.cli, {})
                run.assert_called_once_with(["test", "a b", ";"], cwd=str(self.cwd))
                self.assertIn("失败", prompt.call_args.args[0])
            self.cwd.rmdir()
            with self.assertRaisesRegex(ValueError, "原工作目录"):
                rex.reviews.action(key, record, "ctrl-g", self.cli, {})
        self.assertTrue(rex.reviews.pending())

    def test_offline_overview_accepts_exact_record_and_keeps_query(self):
        key, record = self.finish()
        self.restart()
        with patch.object(rex, "task_rows", side_effect=ConnectionRefusedError), \
                patch.object(subprocess, "run", side_effect=[
                    subprocess.CompletedProcess([], 0, f"app\nctrl-x\n{key}\n"),
                    subprocess.CompletedProcess([], 130)]) as run, \
                patch("builtins.print"), patch("builtins.input", return_value="y"):
            self.assertIsNone(rex.overview())
        self.assertIn("app", run.call_args.args[0])
        self.assertFalse(rex.reviews.pending())

    def test_pending_filter_batch_accept_and_cancel(self):
        first, second, other = [self.finish()[0] for _ in range(3)]
        live = ["block:2", "运行中", "Codex", "repo", "topic", "00:01", "reply"]
        multi = f"app\nctrl-x\n{first}\n{second}\n"
        with patch.object(rex, "task_rows", return_value=[live]), \
                patch.object(subprocess, "run", side_effect=[
                    subprocess.CompletedProcess([], 0, "app\nctrl-p\n"),
                    subprocess.CompletedProcess([], 0, multi),
                    subprocess.CompletedProcess([], 0, multi),
                    subprocess.CompletedProcess([], 130)]) as run, \
                patch("builtins.print"), patch("builtins.input", side_effect=["", "y"]):
            rex.overview()
        self.assertIn("block:2", run.call_args_list[0].kwargs["input"])
        for call in run.call_args_list[1:]:
            self.assertIn("--multi", call.args[0])
            self.assertIn("app", call.args[0])
            self.assertNotIn("block:2", call.kwargs["input"])
        self.assertIn(first, run.call_args_list[2].kwargs["input"])
        self.assertEqual(list(rex.reviews.pending()), [other[7:]])

    def test_batch_rejects_live_rows_and_changed_verification(self):
        keys = [self.finish()[0] for _ in range(2)]
        records = rex.reviews.pending()
        path = rex.reviews.DIRECTORY / (keys[1][7:] + ".json")
        batch = dict(started=100, cwd=str(self.cwd), items=[dict(name="Test", state="失败", code=1, seconds=1)])

        def finish_check(prompt):
            rex.reviews.checks.update(path, batch, first=True)
            return "y"

        with patch("builtins.print"), patch("builtins.input", side_effect=finish_check) as confirm:
            with self.assertRaises(ValueError):
                rex.reviews.accept_selected(keys + ["block:1"], records)
            confirm.assert_not_called()
            with self.assertRaisesRegex(ValueError, "结果已变化"):
                rex.reviews.accept_selected(keys, records)
            batch.update(pid=os.getpid())
            rex.reviews.checks.update(path, batch)
            with self.assertRaisesRegex(ValueError, "正在验证"):
                rex.reviews.accept_selected(keys, records)
        self.assertEqual(len(rex.reviews.pending()), 2)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.cwd, "-c", "user.name=Test",
                                        "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false",
                                        "-c", "core.hooksPath=/dev/null", *args], text=True).strip()

    def repository(self):
        self.git("init", "-q", "-b", "main")
        for name in ("existing", "clean", "staged", "edited"):
            (self.cwd / name).write_text("start\n")
        (self.cwd / ".gitignore").write_text(".env\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")

    def begin_review(self):
        self.state("working")
        return self.ui.reviews.turns["block:1"].observation.result(timeout=5)[1]

    def end_review(self):
        self.mark()
        self.state("done")
        key = self.ui.reviews.turns["block:1"].completed.result(timeout=5)
        return rex.reviews.pending()[key]

    def test_unchanged_turn_remains_unread_without_review(self):
        self.repository()
        (self.cwd / "existing").write_text("pre-existing change")
        self.begin_review()
        self.state("done")
        self.assertEqual(self.ui.reviews.turns["block:1"].completed.result(timeout=5), "")
        self.assertFalse(rex.reviews.pending())
        self.assertEqual(self.rows()[0][1], "未查看")
        self.begin_review()
        self.git("commit", "--allow-empty", "-qm", "empty")
        self.assertEqual(self.end_review()["git"]["commits"], 1)
        self.begin_review()
        (self.cwd / "clean").write_text("index only")
        self.git("add", "clean")
        (self.cwd / "clean").write_text("start\n")
        self.assertEqual(self.end_review()["git"]["files"], 1)

    def test_commit_staged_unstaged_and_untracked_changes(self):
        self.repository()
        (self.cwd / "existing").write_text("prior\n")
        (self.cwd / "prior untracked").touch()
        (self.cwd / ".env").write_text("hidden\n")
        self.begin_review()
        (self.cwd / "clean").write_text("committed\n")
        self.git("add", "clean")
        self.git("commit", "-qm", "during task")
        (self.cwd / "staged").write_text("start\nnew\n")
        self.git("add", "staged")
        (self.cwd / "edited").unlink()
        (self.cwd / "new file").write_text("private content")
        result = self.end_review()["git"]
        self.assertEqual(result["existing"], 2)
        self.assertEqual(result["commits"], 1)
        self.assertEqual(result["files"], 4)
        self.assertEqual((result["added"], result["removed"]), (2, 2))
        self.assertEqual(set(dict(result["paths"])), {"clean", "staged", "edited", "new file"})
        self.assertNotIn("private content", json.dumps(result))
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "staged")
        self.ui.remove("block:1")
        self.assertIn("+2 -2", " ".join(self.rows()[0]))
        self.assertIn("new file", rex.reviews.changes.details(result))

    def test_existing_edits_mixed_with_task_changes(self):
        self.repository()
        (self.cwd / "existing").write_text("previous changes\n")
        self.git("add", "existing")
        self.begin_review()
        (self.cwd / "existing").write_text("previous changes\nextra\n")
        (self.cwd / "binary").write_bytes(b"binary\x00")
        self.git("add", "binary")
        result = self.end_review()["git"]
        self.assertEqual(result["files"], 2)
        self.assertEqual(result["uncertain"], 1)
        self.assertEqual(result["added"] + result["removed"], 0)
        self.assertEqual(dict(result["paths"])["binary"], "二进制")

    def test_changed_branch_does_not_report_false_counts(self):
        self.repository()
        self.begin_review()
        self.git("switch", "-q", "-c", "other")
        result = self.end_review()["git"]
        self.assertIn("分支", result["warning"])
        self.assertNotIn("files", result)
        self.assertIn("main → other", rex.reviews.changes.details(result))

    def test_mid_turn_scan_late_baseline_and_missing_checkout(self):
        self.repository()
        self.ui.merge({"block:1": dict(session="demo", sid="sid", label="test",
                       records={"": dict(app="Codex", state="working", owner={"pid": 42})})}, True, set())
        start = self.ui.reviews.turns["block:1"].observation.result(timeout=5)[1]
        self.assertIn("warning", rex.reviews.changes.summarize(start, 0))
        result = self.end_review()["git"]
        self.assertTrue(result["partial"])
        self.assertEqual(result["files"], 0)
        self.assertIn("部分时段", rex.reviews.changes.summary(result))
        self.cwd.rename(self.cwd.with_name("moved"))
        self.assertIn("warning", rex.reviews.changes.summarize(start, start["captured"] + 1))
        self.assertIn("未取得", rex.reviews.changes.details(None))

    def test_git_details_after_close_do_not_accept_or_run_git(self):
        self.repository()
        self.begin_review()
        (self.cwd / "name\twith tab").touch()
        record = self.end_review()
        self.ui.remove("block:1")
        with patch("builtins.input", return_value=""), patch("builtins.print") as output, \
                patch.object(subprocess, "check_output", side_effect=AssertionError):
            rex.reviews.action(self.rows()[0][0], record, "ctrl-v", self.cli, {})
            self.assertIn("name with tab", output.call_args.args[0])
        self.assertTrue(rex.reviews.pending())

    def test_history_rewrite_and_worktree_isolation(self):
        self.repository()
        checkout = self.cwd / ".worktrees" / "feature~topic"
        self.git("worktree", "add", "-q", "-b", "feature/topic", str(checkout))
        self.cli.return_value = json.dumps({"foreground": {"cwd": str(checkout)}})
        self.begin_review()
        (self.cwd / "clean").write_text("outside\n")
        (checkout / "staged").write_text("inside\n")
        result = self.end_review()["git"]
        self.assertEqual(result["branch"], "feature/topic")
        self.assertEqual(result["root"], str(checkout))
        self.assertEqual(dict(result["paths"]), {"staged": "+1 -1"})
        self.git("-C", checkout, "commit", "-qam", "first")
        self.begin_review()
        self.git("-C", checkout, "commit", "-q", "--amend", "-m", "replaced")
        result = self.end_review()["git"]
        self.assertIn("历史", result["warning"])
        self.assertNotIn("commits", result)

    def test_project_checks_share_presets_and_target_only_selected_worktree(self):
        self.repository()
        checkout = self.cwd / ".worktrees/feat~verify"
        self.git("worktree", "add", "-q", "-b", "feat/verify", str(checkout))
        nested = checkout / "src"
        nested.mkdir()
        self.cli.return_value = json.dumps({"foreground": {"cwd": str(nested)}})
        self.config.write_text(json.dumps({str(self.cwd): {
            "Lint": [sys.executable, "-c", "raise SystemExit(7)"],
            "Test": [sys.executable, "-c", "open('proof', 'w').write('private data')"],
        }}))
        key, record = self.finish()
        with patch("builtins.print"), patch("builtins.input", side_effect=["", "y", ""]):
            rex.reviews.action(key, record, "ctrl-t", self.cli, {})
        self.assertTrue((checkout / "proof").exists())
        self.assertFalse((self.cwd / "proof").exists())
        self.restart()
        current = rex.reviews.pending()[key[7:]]
        batch = current["checks"]
        self.assertEqual([item["code"] for item in batch["items"]], [7, 0])
        self.assertEqual(batch["cwd"], str(checkout))
        self.assertIn("验证失败 1/2", self.rows()[0][6])
        self.assertIn("退出码 7", rex.reviews.checks.details(batch))
        self.assertNotIn("private data", json.dumps(current))
        with patch("builtins.print"), patch("builtins.input", side_effect=["2", "y", ""]):
            rex.reviews.action(key, current, "ctrl-t", self.cli, {})
        self.assertIn("验证通过 1/1", self.rows()[0][6])
        self.assertEqual(len(rex.reviews.pending()), 1)

    def test_checks_cancel_and_invalid_config(self):
        key, record = self.finish()
        checks = rex.reviews.checks
        self.config.write_text(json.dumps({str(self.cwd): {"Test": ["touch", "should-not-exist"]}}))
        with patch("builtins.print"), patch("builtins.input", side_effect=["q", "1", ""]):
            for _ in range(2):
                rex.reviews.action(key, record, "ctrl-t", self.cli, {})
        self.assertNotIn("checks", rex.reviews.pending()[key[7:]])
        self.assertFalse((self.cwd / "should-not-exist").exists())
        for invalid in ([], {"bad": "pnpm test"}, {"bad": [""]}, {"bad\nname": ["run"]}):
            self.config.write_text(json.dumps({str(self.cwd): invalid}))
            with self.assertRaises(ValueError):
                checks.presets(str(self.cwd))

    def test_verify_race_does_not_restore_accepted_or_overwrite_newer_turn(self):
        key, record = self.finish()
        newer, _ = self.finish()
        path = rex.reviews.DIRECTORY / (key[7:] + ".json")
        checks = rex.reviews.checks
        batch = dict(pid=os.getpid(), started=100, cwd=str(self.cwd), items=[dict(name="Test", state="运行中")])
        checks.update(path, batch, first=True)
        self.assertIn("验证中", checks.summary(batch))
        with self.assertRaisesRegex(ValueError, "正在验证"):
            checks.update(path, batch, first=True)
        with patch("builtins.print"), patch("builtins.input", return_value="y"):
            rex.reviews.action(key, record, "ctrl-x", self.cli, {})
        checks.update(path, batch)
        self.assertEqual(list(rex.reviews.pending()), [newer[7:]])
        self.assertNotIn("checks", rex.reviews.pending()[newer[7:]])
        with self.assertRaisesRegex(ValueError, "已验收"):
            checks.update(path, batch, first=True)

    def test_cancelled_check_is_not_a_pass(self):
        checks = rex.reviews.checks
        with patch("builtins.print"), patch.object(subprocess, "run", side_effect=KeyboardInterrupt):
            batch = checks.run(str(self.cwd), [("Test", ["test"])], None)
        self.assertNotIn("pid", batch)
        self.assertIn("验证中断", checks.summary(batch))

    def test_rex_window_gets_only_local_handoff_address(self):
        checks = rex.reviews.checks
        items = [["Test", ["tool", "private argument"]]]
        with patch.object(checks.socket, "socket") as factory:
            server = factory.return_value.__enter__.return_value
            worker = server.accept.return_value[0].__enter__.return_value
            status = checks.launch(str(self.cwd), items, None, self.cli, "block:origin")
            self.assertIs(status, checks.OPENED)
            args = self.cli.call_args.args
            self.assertEqual(args[:5], ("window", "new", "-s", "block:origin", "Verify"))
            self.assertIn("--shell=none", args)
            self.assertNotIn("private argument", str(args))
            self.assertEqual(args[-1], server.bind.call_args.args[0])
            payload = json.loads(worker.sendall.call_args.args[0])
            self.assertEqual(payload[:3], [str(self.cwd), items, None])

    def test_dotfiles_defaults_and_empty_override(self):
        checks = rex.reviews.checks
        primary = str(Path.home() / ".dotfiles")
        self.assertEqual([name for name, _ in checks.presets(primary)], ["Rex tests", "Nix flake"])
        self.config.write_text(json.dumps({primary: {}}))
        self.assertEqual(checks.presets(primary), [])

    def test_stale_result_reloaded_from_disk_for_details(self):
        key, record = self.finish()
        path = rex.reviews.DIRECTORY / (key[7:] + ".json")
        with patch("builtins.print"), patch("builtins.input", return_value=""):
            rex.reviews.checks.run(str(self.cwd), [("Tests", [sys.executable, "-c", "pass"])], path)
        with patch("builtins.print") as output, patch("builtins.input", return_value=""):
            rex.reviews.action(key, record, "ctrl-v", self.cli, {})
            self.assertIn("Tests  通过", output.call_args_list[0].args[0])

    def test_dead_worker_and_missing_executable(self):
        checks = rex.reviews.checks
        with patch("builtins.print"):
            batch = checks.run(str(self.cwd), [("Lint", [str(self.cwd / "missing")])], None)
        self.assertEqual(batch["items"][0]["code"], 127)
        batch.update(pid=42, items=[dict(name="Test", state="运行中")])
        with patch("os.kill", side_effect=ProcessLookupError):
            self.assertIn("验证中断", checks.summary(batch))
