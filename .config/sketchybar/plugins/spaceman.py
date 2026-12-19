"""Render a single snapshot of Spaceman's numbered workspaces."""
import fcntl
import json
import os
from pathlib import Path
import subprocess

CACHE = Path.home() / "Library/Caches/sketchybar-spaceman"
WORKSPACE_STATE = Path.home() / "Library/Application Support/Spaceman/workspace-state.json"
ICON_MAP = Path(__file__).with_name("icon_map.sh")
SPACEMAN = "/opt/homebrew/bin/spaceman"
BAR = "/opt/homebrew/bin/sketchybar"


def read(*args):
    return subprocess.check_output(args, text=True, timeout=2, stderr=subprocess.DEVNULL)


def window_key(window):
    app = window["app"]
    return window["window_id"], app["pid"], app["launched_at"]


def saved_windows():
    # Spaceman 0.3.11 omits parked tiles from ctl debug. Slots are indexed
    # by workspace, while floating entries carry their own workspace number.
    try:
        state = json.loads(WORKSPACE_STATE.read_text())
        owners = {}
        for ws, slots in enumerate(state["slots"][:10], start=1):
            for slot in slots:
                binding = slot.get("binding") or {}
                if binding.get("state") == "bound":
                    owners[window_key(binding)] = ws
        for window, ws in state.get("floating", []):
            owners[window_key(window)] = ws
        return owners
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        # The agent may be writing the file or using a different schema.
        return {}


def snapshot():
    data = json.loads(read(SPACEMAN, "ctl", "debug"))
    displays = data["displays"]
    if len(displays) > 1:
        main = next(d["id"] for d in json.loads(read(SPACEMAN, "displays")) if d["is_main"])
        displays = [d for d in displays if d["id"] == main]
    if not displays:
        return None, []
    # Live ownership wins during moves and transitions between tile and float.
    owners = saved_windows()
    for entry in data["tiles"] + data["floating"]:
        owners[window_key(entry["window"])] = entry["workspace"]
    windows = sorted((ws, wid, pid) for (wid, pid, _), ws in owners.items()
                     if isinstance(ws, int) and 1 <= ws <= 10)
    return displays[0]["workspace"], windows


def icons_for(windows):
    pids = {str(pid) for _, _, pid in windows}
    if not pids:
        return {}
    processes = read("/bin/ps", "-p", ",".join(pids), "-o", "pid=,comm=")
    icons = {}
    for line in processes.splitlines():
        pid, executable = line.strip().split(None, 1)
        app = Path(executable.split(".app/")[0]).name
        icons[int(pid)] = read("/bin/bash", str(ICON_MAP), app).strip()
    return icons


def render(active, windows):
    icons = icons_for(windows)
    args = [BAR]
    for ws in range(1, 11):
        labels = [icons.get(pid, ":default:") for owner, _, pid in windows if owner == ws]
        args.extend(["--set", f"spaceman.{ws}"])
        if not labels and ws != active:
            args.append("drawing=off")
            continue
        selected = "on" if ws == active else "off"
        args.extend(["drawing=on", "label=" + (" ".join(labels) or "—"),
                     f"icon.highlight={selected}", f"label.highlight={selected}",
                     f"background.drawing={selected}"])
    subprocess.run(args, check=True, timeout=2)


def refresh():
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    forced = os.getenv("SENDER") == "forced"
    with (CACHE / "state").open("a+") as cache:
        try:
            fcntl.flock(cache, fcntl.LOCK_EX | (0 if forced else fcntl.LOCK_NB))
        except BlockingIOError:
            return
        try:
            active, windows = snapshot()
        except (subprocess.SubprocessError, OSError, ValueError, KeyError, StopIteration):
            active, windows = None, []
        state = json.dumps([active, windows])
        cache.seek(0)
        if cache.read() == state and not forced:
            return
        render(active, windows)
        cache.truncate(0)
        cache.write(state)


if __name__ == "__main__":
    refresh()
