"""Check the current user's Apple text input service from a macOS LaunchAgent."""
import argparse
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import signal
import subprocess
import time

LABEL = "com.apple.TextInputUI.xpc.CursorUIViewService"
BINARY = ("/System/Library/PrivateFrameworks/TextInputUIMacHelper.framework/"
          "Versions/A/XPCServices/CursorUIViewService.xpc/Contents/MacOS/CursorUIViewService")
LIMIT = 1000
IDLE_SECONDS = 300
LOG = logging.getLogger("cursor-ui")
COUNT_SCRIPT = """
ObjC.import("CoreGraphics");
function run(argv) {
    const pid = Number(argv[0]);
    const windows = ObjC.castRefToObject($.CGWindowListCopyWindowInfo(0, 0));
    if (!windows.count) throw Error("No window list");
    let count = 0;
    for (let i = 0; i < windows.count; i++) {
        const owner = windows.objectAtIndex(i).objectForKey("kCGWindowOwnerPID");
        if (ObjC.unwrap(owner) === pid) count++;
    }
    return String(count);
}
"""


def run(*args):
    return subprocess.check_output(args, text=True, timeout=15).strip()


def service_pid():
    for line in run("/bin/launchctl", "list").splitlines():
        fields = line.split()
        if len(fields) != 3 or fields[2] != LABEL or fields[0] == "-":
            continue
        pid = int(fields[0])
        info = run("/bin/ps", "-p", str(pid), "-o", "uid=,comm=").split(None, 1)
        if pid <= 1 or info != [str(os.getuid()), BINARY]:
            raise RuntimeError("Unexpected service identity")
        return pid
    return None


def window_count(pid):
    return int(run("/usr/bin/osascript", "-l", "JavaScript", "-e", COUNT_SCRIPT, str(pid)))


def idle_seconds():
    info = run("/usr/sbin/ioreg", "-c", "IOHIDSystem", "-r", "-d", "1")
    return min(int(n) for n in re.findall(r'"HIDIdleTime" = (\d+)', info)) // 10**9


def restart(pid):
    # The XPC service can ignore SIGTERM. Recheck before escalating.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if service_pid() != pid:
            if sig == signal.SIGTERM:
                LOG.info("cancelled pid=%s service changed while waiting", pid)
                return
            break
        if idle_seconds() < IDLE_SECONDS or window_count(pid) <= LIMIT:
            LOG.info("cancelled pid=%s conditions changed", pid)
            return
        if service_pid() != pid or idle_seconds() < IDLE_SECONDS:
            LOG.info("cancelled pid=%s identity or idle state changed", pid)
            return
        LOG.info("sending %s pid=%s", sig.name, pid)
        os.kill(pid, sig)
        time.sleep(3)

    current = service_pid()
    if current == pid:
        raise RuntimeError("Old service still running")
    if current is None:
        run("/bin/launchctl", "start", LABEL)
        time.sleep(2)
        current = service_pid()
    if not current or current == pid:
        raise RuntimeError("Replacement service not observed")
    LOG.info("restarted old_pid=%s pid=%s windows=%s", pid, current, window_count(current))


def check(apply=False):
    pid = service_pid()
    if not pid:
        LOG.info("service inactive")
        return
    count = window_count(pid)
    idle = idle_seconds()
    LOG.info("check pid=%s windows=%s idle_seconds=%s apply=%s", pid, count, idle, apply)
    if not apply or count <= LIMIT:
        return
    if idle < IDLE_SECONDS:
        LOG.info("waiting for idle pid=%s", pid)
    # Finish before the next half-hour tick.
    for minute in range(30):
        if idle >= IDLE_SECONDS:
            restart(pid)
            return
        if minute == 29:
            break
        time.sleep(60)
        idle = idle_seconds()
    LOG.info("deferred until next check pid=%s", pid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Allow idle restarts")
    args = parser.parse_args()
    handler = logging.StreamHandler()
    if args.apply:
        os.umask(0o077)
        path = Path.home() / "Library/Logs/cursor-ui-monitor.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=1024 * 1024, backupCount=3)
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        check(args.apply)
    except Exception:
        LOG.exception("check failed")
        raise SystemExit(1)
