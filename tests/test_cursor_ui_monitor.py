import importlib.util
from pathlib import Path
import signal
import unittest
from unittest.mock import call, patch


path = Path(__file__).resolve().parents[1] / ".config/spaceman/cursor_ui_monitor.py"
spec = importlib.util.spec_from_file_location("cursor_ui_monitor", path)
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.pid = self.enterContext(patch.object(monitor, "service_pid", return_value=42))
        self.count = self.enterContext(patch.object(monitor, "window_count", return_value=1001))
        self.idle = self.enterContext(patch.object(monitor, "idle_seconds", return_value=300))
        self.run = self.enterContext(patch.object(monitor, "run"))
        self.kill = self.enterContext(patch.object(monitor.os, "kill"))
        self.sleep = self.enterContext(patch.object(monitor.time, "sleep"))

    def test_diagnostic_and_threshold(self):
        monitor.check()
        self.count.return_value = 1000
        monitor.check(True)
        self.kill.assert_not_called()
        self.sleep.assert_not_called()

    def test_busy_defers(self):
        self.idle.return_value = 299
        monitor.check(True)
        self.kill.assert_not_called()
        self.assertEqual(self.sleep.call_count, 29)

    def test_new_pid_while_waiting(self):
        self.idle.side_effect = [0, 300]
        self.pid.side_effect = [42, 43]
        monitor.check(True)
        self.kill.assert_not_called()
        self.run.assert_not_called()

    def test_recovered_count(self):
        self.count.side_effect = [1001, 1000]
        monitor.check(True)
        self.kill.assert_not_called()

    def test_activity_before_signal(self):
        self.idle.side_effect = [301, 301, 0]
        monitor.check(True)
        self.kill.assert_not_called()

    def test_activity_blocks_escalation(self):
        self.idle.side_effect = [300, 300, 300, 0]
        monitor.check(True)
        self.kill.assert_called_once_with(42, signal.SIGTERM)

    def test_automatic_replacement(self):
        self.pid.side_effect = [42, 42, 42, 43, 43]
        monitor.check(True)
        self.kill.assert_called_once_with(42, signal.SIGTERM)
        self.run.assert_not_called()
        self.count.assert_called_with(43)

    def test_idle_fallback_and_start(self):
        self.idle.side_effect = [250, 310, 310, 310, 313, 313]
        self.pid.side_effect = [42, 42, 42, 42, 42, None, 43]
        monitor.check(True)
        self.assertEqual(self.kill.call_args_list,
                         [call(42, signal.SIGTERM), call(42, signal.SIGKILL)])
        self.run.assert_called_once_with("/bin/launchctl", "start", monitor.LABEL)
        self.count.assert_called_with(43)
