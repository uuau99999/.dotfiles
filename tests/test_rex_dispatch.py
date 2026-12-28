"""Offline dispatch lifecycle checks. No test may contact a user's Rex server."""
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".config/sketchybar/plugins"))
import rex_dispatch as dispatch


class Lifecycle(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.home = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(dispatch, "ROOT", self.home / "dispatch"))
        stack.enter_context(patch.dict(os.environ, REX_BLOCK="block:parent"))
        self.now = 10000
        stack.enter_context(patch.object(dispatch, "time", side_effect=lambda: self.now))
        stack.enter_context(patch.object(dispatch, "live_rows", return_value=None))
        self.jobs = stack.enter_context(patch.object(dispatch, "background_jobs", return_value=False))
        self.rex = stack.enter_context(patch.object(dispatch, "rex", side_effect=self.command))
        self.task = "block:worker"
        self.path = dispatch.path_for(self.task)
        self.sid = "session:project"
        self.wid = "window:review"
        self.pid = os.getpid()
        receipt = dict(client="codex", cwd=str(self.home), label="project", placement="tab",
                       session_id=self.sid, window_id=self.wid, block_id=self.task, task_name="review")
        dispatch.register(receipt, self.pid)
        self.row = dict(app="codex", owner=dict(pid=self.pid), state="done",
                        updated_at=datetime.fromtimestamp(self.now + 1, timezone.utc).isoformat())
        self.records = [self.row]
        self.window = dict(window_id=self.wid, layers=[dict(blocks=[dict(block_id=self.task)])])
        self.view = dict(session_id=self.sid, label="project", clients=[], active_window_id="window:parent",
                         windows=[dict(window_id="window:parent"), self.window])
        self.closed = []
        self.now += 5

    def command(self, *args):
        if args[:3] == ("block", "call", "process"):
            return json.dumps(dict(child=dict(pid=self.pid), foreground=dict(pid=self.pid)))
        if args[:3] == ("block", "call", "program_status"):
            return json.dumps(dict(records=self.records))
        if args[:2] in (("session", "inspect"), ("window", "ls")):
            return json.dumps(self.view)
        if args[:2] == ("block", "close"):
            self.view["windows"].remove(self.window)
        else:
            self.assertEqual(args, ("session", "kill", self.sid))
        self.closed.append(args)
        return ""

    def update(self, **fields):
        with dispatch.edit(self.path) as data:
            data.update(fields)

    def finish(self, **fields):
        self.update(state="completed", status_time=10001, finished_at=10001,
                    summary="done", review_key="first", **fields)
        self.now += 1900

    def decision(self, **flags):
        return dispatch.cleanup(**flags)["tasks"][0]

    def test_recover_missed_start_exactly_once(self):
        for cmd in ("status", "wait", "result"):
            code, result = dispatch.query(cmd, [self.task], 0)
            self.assertEqual(code, 0)
            self.assertEqual(result["tasks"][0]["state"], "completed")
        self.assertEqual(len(list((self.home / "reviews").glob("*.json"))), 1)
        self.assertIsNone(result["tasks"][0]["git"])
        self.assertEqual(self.decision()["reason"], "missing_result")
        dispatch.accepted(self.task, "unrelated")
        self.assertEqual(self.decision()["reason"], "missing_result")
        dispatch.accepted(self.task, result["tasks"][0]["review_key"])
        self.assertEqual(self.decision(preview=True)["action"], "would_close")

    def test_recovery_rejects_unrelated_or_stale_status(self):
        for changes in (dict(app="claude"), dict(owner=dict(pid=1)), dict(state="idle"),
                        dict(updated_at="1970-01-01T00:00:01Z")):
            self.records = [dict(self.row, **changes)]
            self.assertEqual(dispatch.query("wait", [self.task], 0)[0], 124)
        self.records = [dict(self.row, state="blocked", kind="permission")]
        self.assertEqual(dispatch.query("wait", [self.task], 0)[0], 3)
        self.assertEqual(self.decision()["reason"], "blocked")
        self.assertFalse(self.closed)

    def test_first_result_read_by_parent_starts_grace_period(self):
        self.finish()
        self.now = 10012
        with patch.dict(os.environ, REX_BLOCK="block:other"):
            dispatch.query("result", [self.task], 0)
        self.assertNotIn("collected_at", dispatch.read_task(self.task))
        dispatch.query("result", [self.task], 0)
        self.now += 59
        dispatch.query("result", [self.task], 0)
        self.assertEqual(self.decision()["reason"], "grace_period")
        self.now += 1
        before = self.path.read_bytes()
        self.assertEqual(self.decision(preview=True)["action"], "would_close")
        self.assertEqual(before, self.path.read_bytes())
        self.assertFalse(self.closed)
        self.assertEqual(self.decision(automatic=True)["action"], "closed")
        self.assertEqual(self.closed, [("block", "close", "-s", self.sid, "-w", self.wid, self.task)])
        self.assertEqual(dispatch.query("result", [self.task], 0)[1]["tasks"][0]["summary"], "done")
        self.assertEqual(dispatch.cleanup(automatic=True)["tasks"], [])

    def test_grace_periods_and_keep(self):
        self.finish()
        self.now = 11800
        self.assertEqual(self.decision()["reason"], "grace_period")
        self.now += 1
        self.assertEqual(self.decision(preview=True)["action"], "would_close")
        self.update(state="failed", report_failed=True)
        self.now = 17200
        self.assertEqual(self.decision()["reason"], "grace_period")
        self.now += 1
        self.assertEqual(self.decision(preview=True)["action"], "would_close")
        dispatch.keep(self.task)
        self.assertEqual(self.decision()["reason"], "kept")
        self.assertFalse(self.closed)

    def test_follow_up_survives_acceptance(self):
        self.finish()
        dispatch.transition(self.task, dict(app="Codex", state="working"))
        dispatch.accepted(self.task, "first")
        self.assertEqual(self.decision()["reason"], "follow_up")
        self.assertEqual(dispatch.read_task(self.task)["state"], "completed")

    def test_protect_changed_layout_owner_focus_jobs_and_checks(self):
        self.finish()
        self.view["label"] = "renamed"
        self.assertEqual(self.decision()["reason"], "renamed")
        self.view["label"] = "project"
        self.window["layers"][0]["blocks"].append(dict(block_id="block:split"))
        self.assertEqual(self.decision()["reason"], "layout_changed")
        self.window["layers"][0]["blocks"].pop()
        self.view["active_window_id"] = self.wid
        self.view["clients"] = [dict(info=dict(kind="app", platform="macos"))]
        with patch("subprocess.check_output", return_value=self.sid):
            self.assertEqual(self.decision()["reason"], "visible")
        self.view["clients"] = []
        self.jobs.return_value = True
        self.assertEqual(self.decision()["reason"], "background_jobs")
        self.jobs.return_value = False
        self.records.append(dict(state="working", id="server"))
        self.assertEqual(self.decision()["reason"], "busy")
        self.records.pop()
        self.row["updated_at"] = datetime.fromtimestamp(10002, timezone.utc).isoformat()
        self.assertEqual(self.decision()["reason"], "turn_changed")
        self.pid += 1
        self.assertEqual(self.decision()["reason"], "unverified")
        self.update(checks=dict(pid=os.getpid(), started=10000, items=[dict(name="tests")]))
        self.assertEqual(self.decision()["reason"], "verifying")
        self.assertFalse(self.closed)

    def test_only_owned_session_can_lose_last_tab(self):
        self.finish()
        self.view["windows"] = [self.window]
        self.view["active_window_id"] = self.wid
        self.assertEqual(self.decision()["reason"], "last_user_tab")
        self.update(placement="session")
        self.assertEqual(self.decision()["action"], "closed")
        self.assertEqual(self.closed[-1], ("session", "kill", self.sid))

    def test_legacy_requires_explicit_id_and_flag(self):
        self.finish()
        with dispatch.edit(self.path) as data:
            del data["placement"]
        self.assertEqual(self.decision(automatic=True)["reason"], "legacy")
        self.assertEqual(self.decision(ids=[self.task])["reason"], "legacy")
        with self.assertRaises(ValueError):
            dispatch.cleanup(legacy=True)
        self.assertEqual(self.decision(ids=[self.task], legacy=True, preview=True)["action"], "would_close")
        self.assertFalse(self.closed)

    def test_changed_receipt_cancels_close(self):
        self.finish()
        old = dispatch.read_task(self.task)
        dispatch.keep(self.task)
        self.assertEqual(dispatch.close_worker(old, False), "changed")
        self.assertFalse(self.closed)
