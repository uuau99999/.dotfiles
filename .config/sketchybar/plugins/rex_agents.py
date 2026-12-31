"""Bridge Rex status events to SketchyBar without reading terminal contents."""
import json
import os
import socket
import sys
from pathlib import Path

ROOT = Path.home() / "Library/Caches/sketchybar-rex"
SOCK = str(ROOT / "events.sock")


def send_task(mode, arg):
    if mode == "last-session":
        with (ROOT / "lock").open() as lock:
            if "mac-history" not in lock.read().split():
                raise ValueError("Restart the SketchyBar Rex listener")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
        client.settimeout(1)
        client.sendto(json.dumps(["tasks", mode, arg]).encode(), SOCK)


# Rex waits for this command to exit. Skip the dashboard and review imports.
if __name__ == "__main__" and sys.argv[1:3] == ["tasks", "last-session"]:
    try:
        send_task("last-session", sys.argv[3] if len(sys.argv) > 3 else "")
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
    sys.exit(0)


from concurrent.futures import ThreadPoolExecutor
import fcntl
import re
import selectors
import shlex
import subprocess
from unicodedata import east_asian_width
from collections import Counter
from datetime import datetime
from time import monotonic, time

import rex_reviews as reviews
import rex_dispatch as dispatch

TASKS = str(ROOT / "tasks.sock")
REX = "/Applications/Rex.app/Contents/Helpers/Rex Server.rex/Contents/MacOS/rex"
BAR = "/opt/homebrew/bin/sketchybar"
APPS = {"codex": "Codex", "claude": "Claude", "claude-code": "Claude",
        "gemini": "Gemini", "opencode": "OpenCode", "grok": "Grok",
        "cursor": "Cursor", "cursor-agent": "Cursor", "grok-build": "Grok",
        "copilot": "Copilot", "pi": "Pi"}
LOGOS = {"Codex": ":codex:", "Claude": ":claude:", "Gemini": ":gemini:",
         "Cursor": ":cursor:", "Copilot": ":copilot:",
         "Grok": ":grok:", "OpenCode": ":opencode:", "Pi": ":pi:"}
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
ORDER = ["blocked", "error", "working", "done", "idle"]
# Keep bright logo accents on the dark popup and idle bracket.
ACCENTS = {
    "Codex": "0xffffffff",
    "Claude": "0xffe88b63",
    "Gemini": "0xff8ab4ff",
    "Cursor": "0xffb8c5d6",
    "Copilot": "0xffbd9aff",
    "OpenCode": "0xff7edcca",
    "Grok": "0xff93d8f5",
    "Pi": "0xfff3a6cb",
}
COLORS = {"error": "0xffed8796", "done": "0xffa6da95", "idle": "0xff939ab7"}
KINDS = {"permission": "待授权", "question": "待回答", "auth": "待登录"}
SYMBOL = {"blocked": "!", "error": "×", "working": "◉", "done": "✓", "idle": "·"}
ROWS = 7
ROTATION_SECONDS = 3
ACTIVE_WIDTH = 420  # Points, including logo and horizontal padding.
LABEL_WIDTH = ACTIVE_WIDTH - 54  # Logo, padding and widest spinner ink bounds.
CELL_WIDTH = 7.8  # OpenMono Nerd at 13pt
DONE_SECONDS = 3
OVERVIEW_IDLE_MINUTES = 30
ACTIVE = ("working", "blocked")


def idle_groups(agents):
    counts = Counter(r["app"] for r in agents.values() if r["state"] != "error")
    # SketchyBar lays out right items from right to left.
    return [(app, counts[app]) for app in reversed(ACCENTS) if counts[app]]


def display_record(record, now):
    # Rex can retain the last done report indefinitely. Keep the original
    # status for reconciliation so repeated scans cannot restart the toast.
    if record["state"] == "done" and now - record["since"] >= DONE_SECONDS:
        return dict(record, state="idle")
    return record


def accent(record):
    return COLORS.get(record["state"], ACCENTS.get(record["app"], "0xff8aadf4"))


def foreground(background):
    # Relative luminance of SketchyBar's AARRGGBB color (idle uses the bracket RGB).
    def linear(channel):
        c = int(channel, 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    red, green, blue = map(linear, (background[4:6], background[6:8], background[8:10]))
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    black = (luminance + 0.05) / 0.05
    white = 1.05 / (luminance + 0.05)
    return "0xffffffff" if white > black else "0xff000000"


def rex(*args):
    return subprocess.check_output([REX, "--autostart=false", "--timeout", "2s", *args],
                                   timeout=4, stderr=subprocess.DEVNULL, text=True)


def click_script(bid):
    # Bind the actual block when the row is drawn, before mouse events queue.
    return "click_script=" + (shlex.join([sys.executable, __file__, "focus", bid]) if bid else ":")


# Rex exposes host-qualified session IDs through its Mac scripting dictionary.
# Pass IDs as arguments, never as AppleScript source or session names.
MAC_SESSION_SCRIPT = """
on run argv
  if not (application "Rex" is running) then return ""
  tell application "Rex"
    if not frontmost then return ""
    set originID to id of current session
    if (count argv) = 0 then return originID
    set sourceID to item 1 of argv
    if sourceID is not "" and originID is not sourceID and originID does not end with ("/" & sourceID) then return ""
    repeat with i from 2 to count argv
      set candidateID to item i of argv
      if candidateID is not originID then
        try
          show (session id candidateID)
        on error
          -- Only resolve the full list if the cached object is unavailable.
          set liveIDs to id of every session
          repeat with j from i to count argv
            set candidateID to item j of argv
            if candidateID is not originID and liveIDs contains candidateID then
              set destination to first session whose id is candidateID
              if not frontmost or (id of current session) is not originID then return ""
              show destination
              exit repeat
            end if
          end repeat
        end try
        if (id of current session) is candidateID then return originID & linefeed & candidateID
        exit repeat
      end if
    end repeat
    return originID
  end tell
end run
"""


def mac_sessions(*args):
    try:
        output = subprocess.check_output(
            ["/usr/bin/osascript", "-e", MAC_SESSION_SCRIPT, *args],
            text=True, timeout=2, stderr=subprocess.DEVNULL)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    return [sid for sid in output.splitlines() if sid.split("/")[-1].startswith("session:")]


class MacSessionHistory:
    """Keep the foreground Mac's last distinct sessions independent of pane history."""

    def __init__(self, pool):
        self.pool = pool
        self.recent = []
        self.probe = None
        self.future = None
        self.next_poll = 0

    def _record(self, visits):
        for sid in visits:
            self.recent = [sid, *(old for old in self.recent if old != sid)][:64]

    def _jump(self, source):
        visits = mac_sessions(source, *self.recent)
        self._record(visits)

    def jump(self, source):
        # Consume a ready sample, but never wait for one or replay it after a jump.
        if self.probe is not None:
            if self.probe.done():
                self._record(self.probe.result())
            self.probe = None
        self.future = self.pool.submit(self._jump, source)
        self.next_poll = monotonic() + 0.5

    def tick(self, probe_pool):
        # Only the serial jump worker can update recent while a jump is pending.
        if self.future is not None:
            if not self.future.done():
                return
            self.future.result()
            self.future = None
        if self.probe is not None:
            if not self.probe.done():
                return
            visits = self.probe.result()
            self.probe = None
            if not visits:
                self.next_poll = monotonic() + 2
            self._record(visits)
        if monotonic() >= self.next_poll:
            self.probe = probe_pool.submit(mac_sessions)
            self.next_poll = monotonic() + 0.5


def focused_block(*, foreground_only=False):
    # Rex's scripting dictionary identifies the last visible GUI session.
    # whoami identifies the calling terminal instead.
    try:
        # The last visible session is useful for dashboard highlighting even
        # while another app is active. Reading a completion requires foreground.
        query = "if frontmost then return id of current session" if foreground_only else "return id of current session"
        script = f'if application "Rex" is running then\n tell application "Rex"\n {query}\n end tell\nend if'
        sid = subprocess.check_output(["/usr/bin/osascript", "-e", script],
                                      text=True, timeout=1, stderr=subprocess.DEVNULL).strip().split("/")[-1]
        if not sid.startswith("session:"):
            return None
        view = json.loads(rex("session", "inspect", sid, "--json"))
        return next((w.get("focused_block_id") for w in view["windows"]
                     if w["window_id"] == view["active_window_id"]), None)
    except (subprocess.SubprocessError, KeyError, TypeError, ValueError, OSError):
        return None


def focus_block(bid, *, activate=True, expected_session=None):
    # One live view resolves moved tabs, the selected pane and attached clients.
    view = json.loads(rex("session", "inspect", bid, "--json"))
    sid = view["session_id"]
    if expected_session and sid != expected_session:
        raise ValueError("目标终端已移动，请刷新")
    window = next((w for w in view["windows"] for layer in w["layers"]
                   for block in layer.get("blocks", []) if block["block_id"] == bid), None)
    if not window:
        raise ValueError("Rex block no longer present")
    app = next((c for c in view["clients"] if c.get("info", {}).get("kind") == "app"
                and c["info"].get("platform") == "macos"), None)
    if not app:
        raise ValueError("No connected Rex app client")
    if activate:
        subprocess.run(["/usr/bin/open", "-a", "Rex"], check=True, timeout=3)
    wid = window["window_id"]
    # session.select can keep the previous active tab even with window_id set.
    # Each inactive tab also remembers its own focused block.
    if view.get("active_window_id") != wid:
        rex("window", "focus", wid, "-s", sid)
    rex("-C", app["client_id"], "do", "session.select",
        "session_id=" + sid, "window_id=" + wid, "--json")
    if window.get("focused_block_id") != bid:
        rex("block", "focus", "-s", sid, bid)
    return sid


def close_overview(source, picker):
    # The picker shell usually exits before this packet arrives. Only close a
    # remaining single-pane overview, never the underlying window or another picker.
    if not source or not picker:
        return
    try:
        view = json.loads(rex("session", "inspect", source, "--json"))
        if view["session_id"] != source:
            return
        for window in view["windows"]:
            for layer in window["layers"]:
                blocks = layer.get("blocks", [])
                if (layer.get("kind") == "floating" and len(blocks) == 1
                        and blocks[0].get("block_id") == picker
                        and blocks[0].get("label") == "agent-overview"):
                    rex("block", "close", "-s", source, "-w", window["window_id"], picker)
                    return
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        # The floating layer can disappear between inspection and close.
        return


def remember_switch(source, target):
    if not source or source == target:
        return
    import tempfile
    pair = Path.home() / ".config/rex/picker-pair"
    try:
        history = pair.read_text().splitlines() if pair.exists() else []
        with tempfile.NamedTemporaryFile(mode="w", dir=pair.parent, delete=False) as out:
            for sid in dict.fromkeys([target, source, *history]):
                print(sid, file=out)
        os.replace(out.name, pair)
    except OSError:
        pass


def clean(value):
    return " ".join((value or "").replace("\x00", "").split())


def text_width(text, narrow=1, wide=2):
    return sum(wide if east_asian_width(c) in "WF" else narrow for c in text)


def shorten(text, limit, narrow=1, wide=2):
    suffix = "..."[:int(limit // narrow)]
    units = end = 0
    for i, char in enumerate(text):
        units += wide if east_asian_width(char) in "WF" else narrow
        if units <= limit - len(suffix) * narrow:
            end = i + 1
        if units > limit:
            return text[:end].rstrip(" .") + suffix
    return text


def conversation(title, session, record, fallback="暂无对话标题"):
    # Codex rotates a braille prefix and appends the project to its OSC title.
    title = re.sub(r"^[\u2800-\u28ff]\s*", "", clean(title))
    if session and title.endswith(" | " + session):
        title = title[:-(len(session) + 3)].rstrip()
    if title.casefold() in ("", session.casefold(), record["app"].casefold()):
        title = clean(record.get("title"))
    return title or fallback


def capsule_label(title, status, activity=""):
    # Strip conversational lead-ins only when enough context remains.
    brief = re.sub(r"^(?:接下来我会|接下来我将|接下来|我会先|我先|让我看看|我会|我将)[，,：: ]*", "", activity)
    if len(brief) >= 5:
        activity = brief
    if activity.startswith(title) and title:
        activity = activity[len(title):].lstrip(" ，。·：:-")
    if activity and activity in title:
        activity = ""
    elif len(title) >= 5 and title in activity and len(title) >= len(activity) * 0.7:
        title, activity = activity, ""
    # Keep the title and message together, with the timer anchored on the right.
    available = LABEL_WIDTH - text_width(status, CELL_WIDTH, 13)
    budget = available - CELL_WIDTH
    if activity and activity != title:
        separator = " · "
        room = budget - text_width(separator, CELL_WIDTH, 13)
        reserve = min(room * 0.35, text_width(title, CELL_WIDTH, 13))
        message = shorten(activity, room - reserve, CELL_WIDTH, 13)
        fitted = shorten(title, room - text_width(message, CELL_WIDTH, 13), CELL_WIDTH, 13)
        fitted += separator + message
    else:
        fitted = shorten(title, budget, CELL_WIDTH, 13)
    spare = available - text_width(fitted, CELL_WIDTH, 13)
    return fitted + " " * max(1, int(spare / CELL_WIDTH)) + status


def stamp(record):
    try:
        return datetime.fromisoformat(record["updated_at"].replace("Z", "+00:00")).timestamp()
    except (ValueError, KeyError):
        return time()


def agent(records):
    # One indicator per pane, even if it reports several subtasks.
    choices = []
    for r in records:
        app = APPS.get((r.get("effective_app") or r.get("app") or "").lower())
        if app:
            state = r.get("state")
            choices.append(dict(r, app=app, state=state if state in ORDER else "idle"))
    # Claude keeps named background jobs (e.g. dev servers) alive across turns.
    finished = {r["owner"]["pid"] for r in choices
                if r["app"] == "Claude" and not r.get("id")
                and r.get("state") in ("done", "idle")
                and isinstance(r.get("owner"), dict) and r["owner"].get("pid")}
    if finished:
        choices = [r for r in choices if not (
            r["app"] == "Claude" and r.get("id") and r["state"] == "working"
            and isinstance(r.get("owner"), dict) and r["owner"].get("pid") in finished)]
    if choices:
        return min(choices, key=lambda r: (ORDER.index(r["state"]), stamp(r)))


def cursor_store_owner(pid, session):
    """Return None if ownership is unknown. Never open the chat database."""
    if not isinstance(session, str) or not re.fullmatch(r"[\w-]{8,100}", session):
        return None
    try:
        paths = list((Path.home() / ".cursor/chats").glob(f"*/{session}/store.db"))
        if len(paths) == 1:
            owners = subprocess.check_output(
                ["/usr/sbin/lsof", "-nP", "-t", str(paths[0])],
                timeout=0.5, text=True, stderr=subprocess.DEVNULL).split()
            if owners:
                return str(pid) in owners
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def cursor_turn_ended(session, since):
    """Recover a missed Stop only from a fresh terminal record in the main chat."""
    if not isinstance(session, str) or not re.fullmatch(r"[\w-]{8,100}", session):
        return False
    root = Path.home() / ".cursor/projects"
    try:
        paths = list(root.glob(f"*/agent-transcripts/{session}/{session}.jsonl"))
        if len(paths) != 1 or not paths[0].resolve().is_relative_to(root.resolve()):
            return False
        with paths[0].open("rb") as stream:
            stat = os.fstat(stream.fileno())
            if stat.st_mtime < since:
                return False
            stream.seek(max(0, stat.st_size - 4096))
            last = json.loads(stream.read(4096).splitlines()[-1])
        return isinstance(last, dict) and last.get("type") == "turn_ended"
    except (OSError, ValueError, IndexError, RuntimeError):
        return False


def process_agent(data):
    # Cursor's "agent" launcher runs a private Node binary. Never match bare agent/node.
    for proc in [data.get("foreground"), *(data.get("ancestors") or [])]:
        if not proc or not proc.get("pid"):
            continue
        names = {Path(proc.get(k) or "").name for k in ("name", "invoked_path", "argv0")}
        path = proc.get("path") or ""
        if "cursor-agent" in names or "/cursor-agent/versions/" in path:
            return "Cursor", proc["pid"]
        if names & {"grok", "grok-build"} or "/.grok/downloads/grok-" in path:
            return "Grok", proc["pid"]


def describe(r, now):
    seconds = max(0, int(now - r["since"]))
    elapsed = f"{seconds // 60:02}:{seconds % 60:02}"
    status = {"blocked": KINDS.get(r.get("kind"), "待处理"), "error": "出错",
              "done": "完成", "idle": "空闲", "working": elapsed}[r["state"]]
    percent = r.get("progress")
    if r["state"] in ("working", "blocked") and isinstance(percent, int) and 0 <= percent <= 100:
        if r["state"] == "working":
            filled = percent // 20
            status = "▪" * filled + "▫" * (5 - filled) + f" {percent}%"
        else:
            status += f" {percent}%"
    return status


def read_pane(item):
    sid, session, block = item
    bid = block["block_id"]
    data = dict(sid=sid, session=session, label=block.get("label"))

    def call(name):
        return json.loads(rex("block", "call", name, "-s", bid, "-b", bid))

    try:
        rows = call("program_status")["records"]
        data["records"] = {r.get("id", ""): r for r in rows}
        if not agent(rows):
            data["process"] = call("process")
            if not process_agent(data["process"]):
                return bid, data
        data["title"] = call("title").get("title")
    except subprocess.CalledProcessError:
        pass  # The terminal can exit during enumeration.
    return bid, data


def scan_panes(targets=None):
    # Workers produce snapshots only. The listener owns all mutable state.
    def blocks(session):
        sid = session["session_id"]
        label = clean(session.get("label")) or sid[-8:]
        return [(sid, label, b) for b in json.loads(
            rex("block", "ls", "-s", sid, "--json"))["blocks"]]

    def inspect(bid):
        info = json.loads(rex("block", "inspect", bid, "-s", bid, "--json"))
        sid = info["session_id"]
        session = json.loads(rex("session", "inspect", sid, "--json"))
        return sid, clean(session.get("label")) or sid[-8:], info["block"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        if targets is None:
            groups = pool.map(blocks, json.loads(rex("ls", "--json"))["sessions"])
            items = [item for group in groups for item in group]
        else:
            items = list(pool.map(inspect, targets))
        return dict(pool.map(read_pane, (item for item in items if "terminal" in item[2]["flavor"])))


class Reconciler:
    def __init__(self):
        self.future = None
        self.deadline = 0
        self.pending = set()
        self.changed = set()
        self.renamed = set()
        self.early = {}

    def touch(self, bid):
        if self.future and bid:
            self.changed.add(bid)

    def hook(self, ui, packet):
        bid = packet["block"]
        if bid not in ui.agents:
            # A submit can beat the initial process lookup.
            self.pending.add(bid)
            queue = self.early.setdefault(bid, [])
            queue.append(packet)
            del queue[:-16]
        else:
            if bid in ui.fallback:
                self.touch(bid)
            self.replay(ui, bid)
            ui.activity(packet)

    def replay(self, ui, bid):
        for packet in self.early.pop(bid, []):
            ui.activity(packet)

    def tick(self, ui, pool):
        now = monotonic()
        if self.future:
            if not self.future.done():
                return
            try:
                snapshot = self.future.result()
                ui.merge(snapshot, self.full, self.changed, self.renamed)
                for bid in snapshot.keys() - self.changed:
                    self.replay(ui, bid)
                self.pending.update(b for b in self.changed if b in ui.records and b not in ui.panes)
                if self.full:
                    self.early = {b: q for b, q in self.early.items() if b in self.pending}
            except (subprocess.SubprocessError, OSError, ValueError, KeyError):
                self.deadline = min(self.deadline, now + 5)
            self.future = None
        if now >= self.deadline or self.pending:
            self.full = now >= self.deadline
            if self.full:
                self.deadline = now + 60
            self.changed.clear()
            self.renamed.clear()
            self.future = pool.submit(scan_panes, None if self.full else self.pending.copy())
            self.pending.clear()


class Island:
    def __init__(self, cache=None, recorder=None):
        self.reviews = recorder
        self.cache = cache
        self.running = {}
        if cache:
            try:
                saved = json.loads(cache.read_text())
                if isinstance(saved, dict):
                    self.running = saved
            except (ValueError, OSError):
                pass
        self.panes = {}
        self.session_ids = {}
        self.titles = {}
        self.labels = {}
        self.pending_titles = {}
        self.title_worker = None
        self.activities = {}
        self.last_messages = {}
        self.public_updates = {}
        self.records = {}
        self.fallback = {}
        self.agents = {}
        self.progress = {}
        self.last = {}
        self.phase = None
        self.hover = None
        self.close_at = 0
        self.offset = 0
        self.order = []
        self.focus = None
        self.focus_at = 0
        self.rotation = []
        self.current = None
        self.rotate_at = 0
        self.manual_until = 0
        self.waiting = set()
        self.dashboard = False
        self.expanded = False
        self.cycle_order = []
        self.cycle_focus = None
        self.unread = {}
        self.read_probe = None
        self.read_after = 0
        self.preserved_visit = None
        self.recent = []
        self.finished_at = {}
        self.connected = False
        self.completion_until = 0

    def sync_manual_reads(self, pool):
        # Session changes in the macOS app do not always emit a block focus event.
        # Keep slow AppleScript/Rex calls off the socket and status event loop.
        if self.read_probe:
            future, snapshot = self.read_probe
            if not future.done():
                return
            self.read_probe = None
            bid = future.result()
            if bid:
                if self.preserved_visit and self.preserved_visit[0] != bid:
                    self.preserved_visit = None
                if (bid in snapshot and self.unread.get(bid) == snapshot[bid]
                        and self.preserved_visit != (bid, snapshot[bid])):
                    self.unread.pop(bid)
        if self.unread and monotonic() >= self.read_after:
            self.read_after = monotonic() + 0.6
            self.read_probe = pool.submit(focused_block, foreground_only=True), self.unread.copy()

    def checkpoint(self):
        # Persist lifecycle metadata only, never titles, replies or tool arguments.
        if not self.cache or not self.connected:
            return
        running = {bid: [r["owner"][1], r["session"], self.agents[bid]["since"]]
                   for bid, r in self.fallback.items()
                   if r["app"] == "Cursor" and r["state"] == "working" and bid in self.agents}
        if running == self.running:
            return
        try:
            import tempfile
            with tempfile.NamedTemporaryFile(mode="w", dir=self.cache.parent, delete=False) as out:
                json.dump(running, out)
            os.replace(out.name, self.cache)
            self.running = running
        except OSError:
            pass

    def process(self, block, data):
        match = process_agent(data)
        if not match:
            self.fallback.pop(block, None)
        elif self.fallback.get(block, {}).get("owner") != match:
            record = dict(app=match[0], owner=match, id=match, state="idle")
            saved = self.running.get(block)
            if (match[0] == "Cursor" and isinstance(saved, list) and len(saved) == 3
                    and saved[0] == match[1] and isinstance(saved[1], str)
                    and isinstance(saved[2], (float, int)) and 0 < saved[2] <= time()
                    and cursor_store_owner(match[1], saved[1]) is not False):
                record.update(state="working", session=saved[1], since=saved[2])
            self.fallback[block] = record

    def refresh(self, block, from_scan=False):
        r = agent(self.records.get(block, {}).values())
        if r:
            self.fallback.pop(block, None)
        elif block in self.fallback:
            r = self.fallback[block].copy()
        old = self.agents.get(block, {})
        changed = not r or old.get("app") != r["app"] or old.get("owner") != r.get("owner")
        if self.reviews:
            if r and r["state"] in ACTIVE and (changed or old.get("state") not in ACTIVE):
                self.reviews.start(block, partial=from_scan)
            elif changed or r["state"] == "error":
                self.reviews.clear(block)
        # Keep the last public excerpt across completion, never across turns.
        if (not r or old.get("app") != r["app"] or old.get("owner") != r.get("owner")
                or (r["state"] in ACTIVE and old.get("state") not in ACTIVE)):
            self.public_updates.pop(block, None)
        if not r or r["state"] not in ACTIVE or old.get("app") != r["app"] or old.get("owner") != r.get("owner"):
            self.activities.pop(block, None)
            self.last_messages.pop(block, None)
        if (r and r["state"] == "working" and block not in self.activities
                and clean(r.get("msg")) and r.get("msg") != old.get("msg")):
            self.last_messages[block] = clean(r["msg"])
        # A new turn or owner invalidates the previous completion permanently.
        if (not r or r["state"] not in ("done", "idle") or old.get("app") != r["app"]
                or old.get("owner") != r.get("owner")):
            self.recent = [entry for entry in self.recent if entry[0] != block]
            self.unread.pop(block, None)
            self.finished_at.pop(block, None)
            if not self.finished_at:
                self.completion_until = 0
        if not r:
            if self.reviews and old:
                dispatch.transition(block, {})
            self.agents.pop(block, None)
            self.titles.pop(block, None)
            self.labels.pop(block, None)
            self.progress.pop(block, None)
            return
        same = all(old.get(k) == r.get(k) for k in ("state", "kind", "app", "id"))
        r["since"] = old["since"] if same else (r.get("since") if block in self.fallback and "since" in r else stamp(r))
        if not same:
            self.progress.pop(block, None)
        if r.get("progress") is None:
            r["progress"] = self.progress.get(block)
        r["started"] = (old["started"] if old.get("state") in ACTIVE and old["app"] == r["app"]
                        and old.get("owner") == r.get("owner") else r["since"])
        self.agents[block] = r
        completed = not changed and old.get("state") in ACTIVE and r["state"] in ("done", "idle")
        automatic = False
        if self.reviews and (changed or not same or r.get("progress") != old.get("progress")):
            outcome = dispatch.transition(block, r, r["since"] if completed else None)
            automatic = outcome is True
            if isinstance(outcome, str) and outcome:
                self.reviews.restore(block, outcome)
        if r["state"] in ACTIVE:
            self.completion_until = 0
        elif completed:
            session = self.panes.get(block, "")
            title = conversation(self.labels.get(block) or self.titles.get(block), session, old, session or old["app"])
            elapsed = max(0, int(time() - old["started"]))
            tick = monotonic()
            self.finished_at = {bid: t for bid, t in self.finished_at.items() if tick - t < DONE_SECONDS}
            if self.reviews:
                self.reviews.finish(block, old["app"], elapsed, r["since"], automatic)
            self.unread[block] = tick
            self.finished_at[block] = tick
            self.recent.insert(0, (block, old["app"], title, f"{elapsed // 60:02}:{elapsed % 60:02}"))
            del self.recent[3:]
            if not any(a["state"] in ACTIVE for a in self.agents.values()):
                self.completion_until = tick + DONE_SECONDS

    def update_label(self, bid, label):
        if not label or label in ("shell", "Block " + bid[-8:]):
            self.labels.pop(bid, None)
        else:
            self.labels[bid] = clean(label)

    def queue_cursor_title(self, bid):
        if self.fallback.get(bid, {}).get("app") == "Cursor":
            self.pending_titles[bid] = monotonic() + 0.5

    def sync_cursor_titles(self):
        # Coalesce title events and keep Rex CLI calls off the animation loop.
        if self.title_worker and self.title_worker.poll() is None:
            return
        for bid, due in list(self.pending_titles.items()):
            if due > monotonic():
                continue
            del self.pending_titles[bid]
            record = self.fallback.get(bid, {})
            if record.get("app") != "Cursor":
                continue
            helper = Path.home() / ".local/bin/rex-title"
            try:
                self.title_worker = subprocess.Popen(
                    [str(helper), "--cursor-pid", str(record["owner"][1])],
                    env=dict(os.environ, REX_BLOCK=bid), stdin=subprocess.DEVNULL)
            except OSError:
                pass  # Optional on Stow installs.
            break

    def remove(self, bid):
        for mapping in (self.panes, self.session_ids, self.records, self.fallback, self.pending_titles):
            mapping.pop(bid, None)
        self.refresh(bid)

    def merge(self, snapshot, full, changed, renamed=()):
        if full:
            for bid in (self.records.keys() | self.panes.keys()) - snapshot.keys() - changed:
                self.remove(bid)
        for bid, data in snapshot.items():
            if bid in changed:
                continue
            self.panes[bid] = data["session"]
            self.session_ids[bid] = data["sid"]
            if "records" not in data:
                continue
            self.records[bid] = data["records"]
            if "process" in data:
                self.process(bid, data["process"])
            self.refresh(bid, from_scan=True)
            record = self.fallback.get(bid, {})
            if (record.get("app") == "Cursor" and record["state"] == "working"
                    and cursor_turn_ended(record["session"], self.agents[bid]["since"])):
                self.activity(dict(block=bid, app="Cursor", session=record["session"], event="Stop"))
            if bid in self.agents and bid not in renamed:
                self.update_label(bid, data["label"])
                if "title" in data:
                    self.titles[bid] = data["title"]
                    self.queue_cursor_title(bid)
        if full:
            self.connected = True

    def event(self, message):
        event = message.get("payload", {}).get("event", {})
        payload = event.get("payload") or {}
        name, bid = payload.get("name"), payload.get("block_id")
        if name == "title_changed" and bid in self.agents:
            self.titles[bid] = payload["payload"].get("title")
            self.queue_cursor_title(bid)
            return
        if not bid or name not in ("program_status_changed", "program_status_removed", "progress_report", "process_changed"):
            return
        data = payload["payload"]
        was_agent = bid in self.agents
        records = self.records.setdefault(bid, {})
        if name == "process_changed":
            self.process(bid, data)
        elif name == "program_status_changed":
            key = data.get("id") or data["record"].get("id") or ""
            records[key] = dict(data["record"], id=key) if key else data["record"]
        elif name == "program_status_removed":
            for key in data["ids"]:
                records.pop(key, None)
        elif bid in self.agents:
            self.progress[bid] = data.get("progress") if data["state"] == "set" else None
        self.refresh(bid)
        return bid not in self.panes or (not was_agent and bid in self.agents)

    def activity(self, msg):
        bid = msg["block"]
        fallback = self.fallback.get(bid)
        if fallback and fallback["app"] == msg["app"]:
            event, session = msg["event"], msg["session"]
            if msg["app"] == "Cursor":
                # A detached CLI may inherit REX_BLOCK from a completely different chat.
                pid = fallback["owner"][1]
                sender = msg.get("cursor_pid")
                if sender is not None and sender != pid:
                    return
                if (event == "Stop" and sender == pid and fallback["state"] == "idle"
                        and not fallback.get("session") and dispatch.cursor_stop_matches(bid, pid)):
                    fallback["session"] = session
                if sender is None and event != "Stop" and fallback.get("session") != session:
                    if cursor_store_owner(pid, session) is not True:
                        return
            if (event == "CursorTool" and fallback["state"] == "working"
                    and fallback.get("session") != session):
                return
            if (event in ("UserPromptSubmit", "CursorTool")
                    or (event == "PreToolUse" and msg["app"] == "Grok")
                    or (event == "PreToolUse" and fallback["state"] == "idle")):
                if event == "UserPromptSubmit" or fallback["state"] != "working":
                    self.activities.pop(bid, None)
                    self.last_messages.pop(bid, None)
                    self.public_updates.pop(bid, None)
                    fallback.pop("since", None)
                    fallback.pop("reply", None)
                    fallback.update(state="working", session=session)
                    self.refresh(bid)
            elif event == "Stop" and fallback.get("session") == session:
                fallback.pop("since", None)
                fallback.update(state="done", session=session if msg["app"] == "Cursor" else None)
                self.refresh(bid)
            if fallback.get("session") != session:
                return
            # Cursor can deliver its public reply and stop between two draws.
            if msg["app"] == "Cursor" and clean(msg.get("activity")):
                fallback["reply"] = clean(msg["activity"])
                self.refresh(bid)
        agent = self.agents.get(bid)
        if not agent or agent["app"] != msg["app"]:
            return
        previous = self.activities.get(bid)
        if msg["event"] == "Stop":
            update = self.public_updates.get(bid)
            if update and update[0] != msg["session"]:
                return
            if clean(msg.get("activity")):
                self.public_updates[bid] = (msg["session"], clean(msg["activity"]))
            self.activities.pop(bid, None)
            return
        if agent["state"] not in ACTIVE:
            return
        if msg["event"] == "PostToolUse" and previous and (
                previous["session"] != msg["session"] or previous["call"] != msg["call"]):
            return
        # Keep the last public update between tool calls until Rex ends this task.
        if clean(msg.get("activity")):
            self.last_messages[bid] = clean(msg["activity"])
            self.public_updates[bid] = (msg["session"], self.last_messages[bid])
            self.activities[bid] = msg

    def activity_text(self, bid, record):
        if record["state"] not in ACTIVE:
            return record.get("reply", "")
        return self.last_messages.get(bid, "")

    def priority(self, bid):
        r = self.agents[bid]
        if r["state"] == "blocked":
            return 0 if r.get("kind") == "permission" else 1
        if r["state"] == "error":
            return 2
        if bid in self.unread:
            return 3
        return 4 if r["state"] == "working" else 5

    def tasks(self):
        return sorted(self.agents, key=lambda b: (
            self.priority(b), -self.unread[b] if b in self.unread else self.agents[b]["since"], b))

    def target(self, mode, current):
        if mode == "unread":
            return next((b for b in reversed(self.unread) if b != current), None)
        # Keep consecutive jumps stable even when focus clears an unread flag.
        if current != self.cycle_focus or set(self.cycle_order) != self.agents.keys():
            self.cycle_order = self.tasks()
        choices = self.cycle_order
        if not choices:
            return None
        step = -1 if mode == "previous" else 1
        if current in choices:
            if len(choices) == 1:
                return None
            return choices[(choices.index(current) + step) % len(choices)]
        return choices[0 if step == 1 else -1]

    def task_rows(self):
        now = time()
        for bid in self.tasks():
            r = self.agents[bid]
            session = self.panes.get(bid, "")
            title = conversation(self.labels.get(bid) or self.titles.get(bid), session, r)
            status = "未查看" if bid in self.unread else describe(display_record(r, now), now)
            if r["state"] == "working":
                status = "运行中"
            seconds = max(0, int(now - r["since"]))
            update = self.public_updates.get(bid)
            reply = update[1] if update else self.activity_text(bid, r)
            row = [bid, status, r["app"], session, title, f"{seconds // 60:02}:{seconds % 60:02}",
                   reply[:800]]
            if self.reviews:
                # Keep the first seven columns and the dispatch completion marker stable.
                stamp = r["since"] if r["state"] in ("done", "idle") else None
                marker = self.reviews.marker(bid, stamp)
                if marker:
                    row.extend([*marker, dispatch.owner_pid(r)])
            yield row

    def mouse(self, msg):
        sender, name, delta = msg
        source = None
        acknowledge = True
        from_rex = sender == "tasks"
        cycling = from_rex and name in ("next", "previous")
        if from_rex:
            if name == "pick":
                bid, current = delta[:2]
                if len(delta) == 4:
                    source, key = delta[2:]
                    if key.startswith("review:"):
                        record = reviews.pending().get(key[7:])
                        if not record or record["block"] != bid:
                            return
                        live = {row[0]: row for row in self.task_rows() if row[0] == bid}
                        acknowledge = reviews.jump_match(key, record, live, rex)
                    if bid in self.agents and current != bid:
                        close_overview(source, current)
            else:
                current = delta
                bid = self.target(name, current)
            if not bid or bid not in self.agents:
                return
            source = source or self.session_ids.get(current)
            sender, name = "mouse.clicked", bid
        if sender == "rex.title" and name in self.agents:
            block = json.loads(rex("block", "inspect", name, "-s", name, "--json"))["block"]
            self.update_label(name, block.get("label"))
        elif sender == "mouse.entered":
            if not self.hover:
                self.focus_at = 0
            self.hover = name
            self.close_at = 0
        elif sender == "mouse.exited" and self.hover == name:
            self.close_at = monotonic() + 0.35
        elif sender == "mouse.scrolled" and self.agents:
            if not int(delta or 0):
                return
            step = 1 if int(delta) < 0 else -1
            if name == "rex.agents" and self.current in self.rotation:
                self.current = self.rotation[(self.rotation.index(self.current) + step) % len(self.rotation)]
                self.manual_until = monotonic() + 10
            elif len(self.order) > ROWS:
                self.offset = (self.offset + step) % len(self.order)
        elif sender == "mouse.clicked" and name == "toggle-idle":
            self.expanded = not self.expanded
            self.offset = 0
        elif sender == "mouse.clicked":
            self.hover = None
            self.offset = self.close_at = 0
            self.expanded = False
            if name in self.agents:
                target = focus_block(name, activate=not from_rex)
                self.cycle_focus = name if cycling else None
                # A probe started before the jump can still report the old pane.
                self.read_probe = None
                self.preserved_visit = None
                if acknowledge:
                    self.unread.pop(name, None)
                elif name in self.unread:
                    self.preserved_visit = (name, self.unread[name])
                remember_switch(source, target)
        elif sender == "forced":
            self.last.clear()
            self.hover = None
            self.offset = self.close_at = 0
            self.expanded = False

    def rotate(self, eligible, tick):
        # Keep round-robin order independent of popup sorting and scrolling.
        self.rotation = [b for b in self.rotation if b in eligible]
        self.rotation.extend(b for b in eligible if b not in self.rotation)
        waiting = [b for b in self.rotation if self.agents[b]["state"] == "blocked"]
        new_wait = next((b for b in waiting if b not in self.waiting), None)
        self.waiting = set(waiting)
        pool = waiting or self.rotation
        if new_wait or self.current not in self.rotation:
            if new_wait and not self.hover:
                self.offset = 0
            self.current = new_wait or (pool[0] if pool else None)
            self.manual_until = 0
            self.rotate_at = tick + ROTATION_SECONDS
        elif tick < self.manual_until:
            return self.current
        elif self.current not in pool:
            self.current = pool[0]
            self.rotate_at = tick + ROTATION_SECONDS
        elif self.hover or len(pool) == 1:
            self.rotate_at = tick + ROTATION_SECONDS
        elif tick >= self.rotate_at:
            self.current = pool[(pool.index(self.current) + 1) % len(pool)]
            self.rotate_at = tick + ROTATION_SECONDS
        return self.current

    def draw(self):
        now, tick = time(), monotonic()
        if self.close_at and tick >= self.close_at:
            self.hover = None
            self.close_at = self.offset = 0
            self.expanded = False
        if self.hover and tick >= self.focus_at:
            self.focus = focused_block()
            self.focus_at = tick + 0.75
        agents = {bid: display_record(r, now) for bid, r in self.agents.items()}
        ids = sorted(agents, key=lambda b: (ORDER.index(agents[b]["state"]), agents[b]["since"], b))
        eligible = [b for b in ids if agents[b]["state"] in ACTIVE]
        current = self.rotate(eligible, tick)
        counts = Counter(r["state"] for r in agents.values())
        idle = [b for b in ids if agents[b]["state"] in ("idle", "done")]
        visible = ids if self.expanded else [b for b in ids if b not in idle]
        # Freeze visible click targets while the pointer crosses popup rows.
        if self.hover and self.hover.startswith(("rex.row.", "rex.title.", "rex.message.", "rex.rest.")):
            visible = ([b for b in self.order if b in visible] +
                       [b for b in visible if b not in self.order])
        self.order = visible
        self.offset = self.offset % len(visible) if len(visible) > ROWS else 0
        rows = visible[self.offset:] + visible[:self.offset]
        recent = [entry for entry in self.recent if entry[0] in idle
                  and agents[entry[0]]["app"] == entry[1]]
        fields = {}
        color, icon, label = COLORS["idle"], ":rex:", "Rex" if self.connected else "离线"
        phase = "empty" if self.connected else "offline"
        completing = bool(recent) and current is None and tick < self.completion_until
        groups = idle_groups(agents) if ids and current is None and not completing else []
        elapsed = ""
        if completing:
            phase, color, icon = "done", "0x00363b52", "✓"
            bid, app, title, duration = recent[0]
            reply = agents.get(bid, {}).get("reply") if app == "Cursor" else None
            if len(self.finished_at) > 1:
                label = f"{len(self.finished_at)} 个任务已完成"
            else:
                subject = title if title == app else f"{app} · {title}"
                if reply and reply != title:
                    subject = f"{shorten(subject, 17)} · {shorten(reply, 16)}"
                label = shorten(subject, 36)
                elapsed = duration
        elif groups:
            phase, label, color = "resting", "idle", "0x00363b52"
        elif ids and current is None:
            phase, label, color = "error", "出错", COLORS["error"]
        for index in range(len(ACCENTS)):
            name = f"rex.idle.{index}"
            if index >= len(groups):
                # Seed the next reveal at zero width so the bracket never
                # jumps by the full width of the idle groups in one frame.
                fields[name] = ("drawing=off", "width=0", "icon.color=0x00363b52",
                                "label.color=0x00363b52")
                continue
            app, count = groups[index]
            logo = LOGOS.get(app)
            face = "Dotfiles Icons:Regular:15.0" if logo else "SF Pro:Bold:11.0"
            glyph = logo or app
            width = 9 + (17 if logo else 8 * len(glyph)) + 4 + 8 * len(str(count))
            width += 12 if index == 0 else 3
            fields[name] = ("drawing=on", f"width={width}", "icon.font=" + face,
                            "label.color=0xffcad3f5",
                            "label.padding_right=" + ("12" if index == 0 else "3"),
                            "icon=" + glyph,
                            "icon.color=" + ACCENTS[app], f"label={count}")
        # Anchor the popup to the full capsule bracket so it centers over
        # idle groups and the completion timer as well as the active pill.
        fields["rex.summary"] = ("background.drawing=" + ("on" if groups or completing else "off"),
                                 "popup.drawing=" + ("on" if self.hover and ids else "off"))
        if current:
            r = agents[current]
            state = r["state"]
            phase = state
            color = accent(r)
            icon = LOGOS.get(r["app"], ":rex:")
            # Keep the logo stationary. Every frame and digit shares one
            # advance width in the OpenMono Nerd label.
            marker = SYMBOL[state]
            if state == "working":
                marker = SPINNER[int(now * 4) % len(SPINNER)]
            elif state == "blocked" and int(now) % 2:
                # Keep the same foreground throughout the amber pulse.
                color = "0xffa86412" if foreground(color) == "0xffffffff" else "0xffeed49f"
            label = describe(r, now) if state == "working" else marker + " " + describe(r, now)
            if len(self.rotation) > 1:
                position = self.rotation.index(current) + 1
                total = len(self.rotation)
                indicator = f"{position}/{total}"
                if total <= 5:
                    indicator = "".join("●" if b == current else "◆" if b in self.waiting else "○"
                                        for b in self.rotation)
                label += "  " + indicator
            if state == "working":
                # SketchyBar measures ink bounds, even with a monospaced font.
                # Anchor the text first and reserve the widest spinner frame.
                label += " " + marker
            session = self.panes.get(current, "")
            title = conversation(self.labels.get(current) or self.titles.get(current), session, r, session or r["app"])
            label = capsule_label(title, label, self.activity_text(current, r))
        if self.dashboard:
            sessions = {self.session_ids.get(b, b) for b in ids}
            running = [agents[b]["started"] for b in eligible if agents[b]["state"] == "working"]
            longest = max(0, int(now - min(running))) if running else 0
            summary = (f"最长运行  {longest // 60:02}:{longest % 60:02}" if running
                       else "有任务等待处理" if counts["blocked"] else "暂无运行任务")
            fields["rex.overview"] = ("drawing=on", "icon.color=0xffcad3f5",
                                      f"icon=Agents  {len(ids)}   ·   {len(sessions)} 个会话", "label=" + summary)
            fields["rex.history"] = (("drawing=on", "icon.color=" + COLORS["done"],
                                      f"icon=最近完成   {len(recent)}  ·  未查看 {len(self.unread)}", "label=耗时")
                                     if recent else ("drawing=off",))
        stats = ("" if self.dashboard else "Agents    ") + (
            f"●  运行 {counts['working']}     等待 {counts['blocked']}     空闲 {len(idle)}     出错 {counts['error']}")
        if len(rows) > ROWS:
            stats += f"    ↕ {self.offset + 1}/{len(rows)}"
        tint = COLORS["error"] if counts["error"] else "0xffeed49f" if counts["blocked"] else "0xffcad3f5"
        fields["rex.stats"] = ("drawing=on", "label.color=" + tint, "label=" + stats)
        idle_counts = Counter(agents[b]["app"] for b in idle)
        summary = "   ".join(f"{app} {count}" for app, count in idle_counts.items())
        fields["rex.fold"] = (("drawing=on", click_script("toggle-idle"),
                               "label=" + f"{'▾' if self.expanded else '▸'}  空闲 {len(idle)}    {shorten(summary, 37)}")
                              if idle else ("drawing=off",))
        for i in range(3):
            name = f"rex.recent.{i}"
            if i >= len(recent):
                fields[name] = ("drawing=off",)
                continue
            bid, app, title, duration = recent[i]
            reply = agents[bid].get("reply")
            if (reply and (not self.dashboard or self.hover == name)
                    and agents[bid]["state"] not in ACTIVE and agents[bid]["app"] == app):
                title = f"{shorten(title, 12)} · {reply}"
            if self.dashboard:
                project = self.panes.get(bid, "")
                source = app if not project or project == title or self.hover == name else f"{app} · {shorten(project, 14)}"
                text = shorten(f"{source}   {title}", 39)
                fields[name] = ("drawing=on", click_script(bid), "icon=✓  " + text,
                                "icon.color=0xffcad3f5", "label=" + duration,
                                "label.color=" + COLORS["done"], "background.drawing=on",
                                "background.color=0xff363b52" if self.hover == name else "background.color=0x001e1e2e")
            else:
                fields[name] = ("drawing=on", click_script(bid), "label.color=" + COLORS["done"],
                                f"label=✓  {app} · {shorten(title, 32)}  {duration}")
        for i in range(ROWS):
            name, detail, message = f"rex.row.{i}", f"rex.title.{i}", f"rex.message.{i}"
            if self.dashboard:
                fields[f"rex.rest.{i}"] = ("drawing=off", click_script(None))
            if i >= len(rows):
                fields[name] = fields[detail] = fields[message] = ("drawing=off", click_script(None))
                continue
            bid = rows[i]
            r = agents[bid]
            session = self.panes.get(bid, "…")
            title = conversation(self.labels.get(bid) or self.titles.get(bid), session, r)
            activity = self.activity_text(bid, r)
            focused = bid == self.focus
            prefix = "当前   " if focused else ""
            status = describe(r, now)
            if r["state"] == "working":
                status = "运行中  " + status
            header = f"{prefix}{shorten(session, 24)}   ·   {status}"
            logo = LOGOS.get(r["app"])
            face = "Dotfiles Icons:Regular:16.0" if logo else "SF Pro:Bold:12.0"
            common = ("drawing=on", click_script(bid), "background.drawing=on",
                      "background.color=0xff363b52" if focused else "background.color=0x001e1e2e")
            if self.dashboard and bid in idle:
                fields[name] = fields[detail] = fields[message] = ("drawing=off", click_script(None))
                caption = prefix + shorten(session, 18)
                if title not in (session, "暂无对话标题"):
                    caption += "   ·   " + title
                fields[f"rex.rest.{i}"] = (*common, "icon.font=" + face, "icon=" + (logo or r["app"]),
                                          "icon.color=" + ACCENTS[r["app"]], "label.color=0xffb8c0e0",
                                          "label=" + shorten(caption, 43 if logo else 35))
                continue
            fields[name] = (*common, "icon.font=" + face, "icon=" + (logo or r["app"]),
                            "icon.color=" + ACCENTS.get(r["app"], accent(r)),
                            "label.color=" + ("0xffeed49f" if r["state"] == "blocked" else accent(r)),
                            "label=" + header)
            fields[detail] = (*common, "label.color=0xffcad3f5", "label=" + shorten(title, 48))
            fields[message] = ((*common, "label=" + shorten(activity, 54))
                               if activity and activity != title else ("drawing=off", click_script(None)))
        font = "OpenMono Nerd:Bold:13.0" if current else "SF Pro:Semibold:12.0"
        width = str(ACTIVE_WIDTH) if current else "39" if groups else str(22 + 7 * text_width(label))
        if completing:
            width = str(44 + text_width(label, 7, 12))
        ink = foreground(color)
        fields["rex.duration"] = (
            ("drawing=on", f"width={16 + 8 * len(elapsed)}", "label=" + elapsed,
             click_script(recent[0][0]))
            if elapsed else ("drawing=off", "width=0", click_script(None)))
        fields["rex.agents"] = (
            click_script(recent[0][0] if completing else current), "padding_left=" + ("0" if groups or completing else "6"),
            "padding_right=" + ("0" if elapsed else "10"),
            "icon.drawing=" + ("on" if current or completing else "off"),
            "icon.font=" + ("SF Pro:Bold:14.0" if completing else "Dotfiles Icons:Regular:16.0"),
            "label.padding_left=" + ("6" if groups else "2" if current or completing else "11"),
            "width=" + width, "align=left", "label.font=" + font,
            "icon=" + icon, "label=" + label, "background.color=" + color,
            "icon.color=" + (COLORS["done"] if completing else ink), "label.color=" + ink)
        self.apply(fields, phase, ink)

    def apply(self, fields, phase, ink):
        # Do not resubmit animated properties on timer, hover or spinner ticks.
        immediate, transition, pulse = [], [], []
        for name, values in fields.items():
            old = dict(v.split("=", 1) for v in self.last.get(name, ()))
            # Swap contrasting palettes atomically to avoid gray-on-gray frames.
            swap = name == "rex.agents" and old.get("label.color") != ink
            for value in values:
                key, target = value.split("=", 1)
                if old.get(key) == target:
                    continue
                batch = immediate
                if key in old and (key == "width" or (not swap and key in ("background.color", "icon.color"))):
                    batch = transition
                    if name == "rex.agents" and key == "background.color" and self.phase == phase == "blocked":
                        batch = pulse
                if name.startswith("rex.idle."):
                    # Hide immediately on new work. Reveal in sync with the
                    # shrinking main item, including the count and logo fade.
                    batch = (transition if old and "drawing=on" in values
                             and key in ("width", "icon.color", "label.color") else immediate)
                batch.extend(["--set", name, value])
        args = [BAR, *immediate]
        if transition:
            frames = "22" if self.phase == "done" and phase == "resting" else "14"
            args.extend(["--animate", "sin", frames, *transition])
        if pulse:
            args.extend(["--animate", "sin", "50", *pulse])
        if len(args) > 1:
            subprocess.run(args, timeout=2, check=True)
            self.last = fields
            self.phase = phase


def task_rows():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(2)
        client.connect(TASKS)
        with client.makefile("r", encoding="utf-8") as stream:
            return json.load(stream)


def printable(value):
    return "".join(c if c.isprintable() else " " for c in value)


def preview_options():
    return ["--with-shell=/bin/sh -c", "--preview-window=right:42%:wrap",
            "--bind=ctrl-/:toggle-preview", "--preview",
            "exec " + shlex.join([sys.executable, "-B", __file__, "tasks", "preview"]) + " {1}"]


def preview(bid):
    try:
        rows = task_rows()
    except (OSError, ValueError):
        rows = []
    if bid.startswith("review:"):
        key = bid[7:]
        record = reviews.pending().get(key)
        if not record:
            print("验收记录已移除，请按 Ctrl-R 刷新")
            return
        # Join by exact completion so a reused pane cannot supply a later reply.
        metadata = dict(record, git=None, checks=None)
        row = next(r for r in reviews.combine(rows, {key: metadata}) if r[0] == bid)
        _, status, app, session, title, duration, snippet = map(printable, row)
        print(f"{app}  ·  {session}\n{title}\n{status}  ·  {duration}\n\n{snippet}")
        if not record.get("git") and snippet != printable(record["cwd"]):
            print("\n" + printable(record["cwd"]))
        if record.get("checks"):
            for line in reviews.checks.details(record["checks"]).splitlines():
                print(printable(line))
        if record.get("git"):
            print("\n" + reviews.changes.details(record["git"]))
        return
    row = next((r for r in rows if r[0] == bid), None)
    if not row:
        print("任务已结束或监听器离线")
        return
    _, status, app, session, title, duration, reply = map(printable, row[:7])
    print(f"{app}  ·  {session}\n{title}\n{status}  ·  {duration}\n\n{reply or '暂无公开消息'}", flush=True)
    path = reviews.working_directory(rex, bid)
    if not path:
        return
    print("\n" + printable(path), flush=True)
    try:
        lines = subprocess.check_output(
            ["git", "--no-optional-locks", "-C", path, "status", "--porcelain=v1", "--branch",
             "--untracked-files=normal"], stderr=subprocess.DEVNULL, timeout=1).decode(errors="replace").splitlines()
        print(f"\n{printable(lines[0][3:])}  ·  {len(lines)-1} 项变更")
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        pass


def overview_items(rows, width):
    # Keep the task socket compatible with the full picker. Durations are mm:ss
    # (minutes can exceed 59). A retained done record also ages into idle.
    visible = []
    for row in rows:
        bid, status, app, session, title, duration, reply = map(printable, row[:7])
        minutes, seconds = (0, 0) if duration == "—" else map(int, duration.split(":"))
        resting = status in ("空闲", "完成", "未查看")
        if resting and minutes >= OVERVIEW_IDLE_MINUTES:
            continue
        if status == "未查看":
            status = "完成·未读"
        color = {"运行中": 75, "空闲": 245, "完成": 78, "完成·未读": 78, "出错": 203}.get(status, 221)
        if status.endswith(("验证失败", "验证中断")):
            color = 203
        age = f"{minutes // 60}h{minutes % 60:02}m" if minutes >= 60 else duration
        heading = f"{status}  {app}  ·  {session or '—'}  ·  {title}"
        heading = shorten(heading, width - len(age) - 2)
        line = f"\033[38;5;{color}m{heading}\033[0m  {age}"
        snippet = shorten(reply or "暂无公开消息", width - 2)
        item = f"{bid}\t{line}\n  {snippet}"
        # Preserve the listener's priority order, showing newest idle panes first.
        visible.append((minutes * 60 + seconds if status == "空闲" else -1, item))
    return [item for _, item in sorted(visible, key=lambda pair: pair[0])]


def request_review(row):
    import tempfile
    if not row or len(row) < 9:
        raise ValueError("请选择运行中或近期完成的普通会话")
    # Keep the private reply address short enough for macOS Unix sockets.
    with tempfile.TemporaryDirectory(dir="/tmp") as directory, socket.socket(
            socket.AF_UNIX, socket.SOCK_DGRAM) as client:
        client.bind(directory + "/reply")
        client.settimeout(2)
        client.sendto(json.dumps(["tasks", "review", [row[0], row[8]]]).encode(), SOCK)
        result = json.loads(client.recv(4096))
        if "error" in result:
            raise ValueError(result["error"])
        return "review:" + result["key"] if result["key"] else row[0]


def handle_review(ui, control, address, args):
    block, token = args
    try:
        result = {"key": ui.reviews.request(block, token, ui.agents.get(block))}
    except ValueError as exc:
        result = {"error": str(exc)}
    control.sendto(json.dumps(result).encode(), address)


def remove_worktree(key, record):
    import runpy
    bid = record["block"] if record else key
    cwd = record["cwd"] if record else reviews.working_directory(rex, bid)
    if not cwd or not os.path.isabs(cwd) or (not record and not Path(cwd).is_dir()):
        raise ValueError("无法定位原工作目录，未执行操作")
    if record and reviews.checks.running(record.get("checks", {})):
        raise ValueError("请等待验证完成")
    helper = runpy.run_path(str(Path.home() / ".local/bin/rex-worktree"))
    try:
        return helper["remove_from_overview"](cwd, bid, (record or {}).get("git") or {}, task_rows,
                                              live_pane=record is None)
    except (KeyError, TypeError) as exc:
        raise ValueError("无法确认工作树或 Rex 状态，请刷新") from exc


def visit_review_checkout(record):
    """An offline review may navigate to an existing checkout, never create or acknowledge one."""
    import runpy
    helper = runpy.run_path(str(Path.home() / ".local/bin/rex-worktree"))
    destination = helper["review_destination"](record["cwd"], record.get("git") or {})
    if not destination:
        return False
    sid, _, bid = destination
    target = focus_block(bid, activate=False, expected_session=sid)
    remember_switch(os.getenv("REX_LAUNCH_SOURCE"), target)
    return True


def overview():
    import shutil
    query = ""
    selected = None
    pending_only = False
    notice = ""
    while True:
        warning = ""
        try:
            live_rows = task_rows()
        except (OSError, ValueError):
            live_rows = []
            warning = "  ·  监听器离线"
        live = {row[0]: row for row in live_rows}
        records = reviews.pending()
        rows = reviews.combine(live_rows, records)
        if pending_only:
            rows = [row for row in rows if row[0].startswith("review:")]
        width = max(32, shutil.get_terminal_size().columns - 7)
        items = overview_items(rows, width)
        if selected:
            # Keep the inspected task under the cursor when returning from a tool.
            items.sort(key=lambda item: item.partition("\t")[0] != selected)
        mode = "仅待验收" if pending_only else "Agent 概览"
        header = (f"{mode}  {len(items)}/{len(rows)}  ·  待验收 {len(records)}{warning}{notice}"
                  "\nEnter 跳转  Ctrl-G Gitu  Ctrl-N Neovim  Ctrl-R 刷新"
                  "\nCtrl-P 待验收  Ctrl-B 加入验收  Tab 多选  Ctrl-X 验收"
                  "\nCtrl-D 移除工作树  Ctrl-K 保留  Ctrl-T 验证  Ctrl-V 详情")
        result = subprocess.run([
            "fzf", "--read0", "--ansi", "--layout=reverse", "--no-sort", "--highlight-line",
            "--delimiter=\t", "--with-nth=2..", "--accept-nth=1", "--gap=1",
            *preview_options(), "--header", header, "--prompt=搜索任务或消息 › ", "--query", query,
            "--print-query", "--expect=ctrl-r,ctrl-p,ctrl-g,ctrl-n,ctrl-t,ctrl-v,ctrl-x,ctrl-b,ctrl-k,ctrl-d", "--multi",
        ], input="\0".join(items), text=True, stdout=subprocess.PIPE)
        if result.returncode == 130:
            return None
        if result.returncode not in (0, 1):
            result.check_returncode()
        output = result.stdout.splitlines()
        if len(output) < 2:
            return None
        notice = ""
        query, shortcut = output[:2]
        if shortcut in ("ctrl-r", "ctrl-p"):
            if shortcut == "ctrl-p":
                pending_only = not pending_only
            selected = None
            continue
        keys = list(dict.fromkeys(output[2:]))
        indexed = {row[0]: row for row in rows}
        if not keys or any(key not in indexed for key in keys):
            return None
        selected = key = keys[0]
        record = records.get(key.removeprefix("review:")) if key.startswith("review:") else None
        try:
            if shortcut == "ctrl-x":
                reviews.accept_selected(keys, records, indexed)
                continue
            if len(keys) != 1:
                raise ValueError("多选仅支持 Ctrl-X 验收")
            if shortcut == "ctrl-d":
                if remove_worktree(key, record):
                    notice = "  ·  已移除工作树，分支已保留"
                continue
            if shortcut == "ctrl-k":
                block = record["block"] if record else key
                if not dispatch.path_for(block).is_file():
                    raise ValueError("普通终端默认保留")
                dispatch.keep(block, key[7:] if record else None)
                notice = "  ·  已保留派发终端"
                continue
            if shortcut == "ctrl-b":
                if record:
                    raise ValueError("此任务已在待验收队列中")
                selected = request_review(live[key])
                continue
            if record and not shortcut and not warning:
                # A new turn can start while the picker is open.
                live = {row[0]: row for row in task_rows()}
            if record and not shortcut and record["block"] not in live:
                if visit_review_checkout(record):
                    return None
            target = reviews.action(key, record, shortcut, rex, live)
            if target is reviews.checks.OPENED:
                return None
            if target:
                return target, key
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            if not shortcut:
                notice = "  ·  " + printable(str(exc))
                continue
            print(printable(str(exc)))
            input("按 Enter 返回概览…")
        except KeyboardInterrupt:
            continue
        except EOFError:
            return None


def overview_pick(bid, key):
    # The listener can outlive a picker upgrade. Legacy listeners unpack exactly two fields.
    payload = [bid, os.getenv("REX_BLOCK", "")]
    try:
        capabilities = (ROOT / "lock").read_text().split()
    except OSError:
        capabilities = []
    if "overview-v2" in capabilities:
        payload.extend([os.getenv("REX_LAUNCH_SOURCE", ""), key])
    return payload


def task_command(mode, arg):
    if mode == "preview":
        preview(arg)
        return
    if mode == "overview":
        selection = overview()
        if not selection:
            return
        bid, key = selection
        mode, arg = "pick", overview_pick(bid, key)
    elif mode == "pick":
        rows = task_rows()
        if not rows:
            print("暂无 Agent 任务", file=sys.stderr)
            return
        lines = ["\t".join(map(printable, row[:6])) for row in rows]
        result = subprocess.run([
            "fzf", "--layout=reverse", "--delimiter=\t", "--with-nth=2..", "--prompt=AI 任务 > ",
            "--header=状态    Agent    项目    任务    状态时长", *preview_options(),
        ], input="\n".join(lines), text=True, stdout=subprocess.PIPE)
        if result.returncode in (1, 130):
            return
        result.check_returncode()
        arg = result.stdout.split("\t", 1)[0]
        if not any(row[0] == arg for row in rows):
            return
        arg = [arg, os.getenv("REX_BLOCK", "")]
    send_task(mode, arg)


def serve(pool, review_pool, history_pool):
    lock = (ROOT / "lock").open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    # Only the lock owner may advertise the running listener's capabilities.
    lock.truncate(0)
    lock.write("overview-v2 mac-history\n")
    lock.flush()
    Path(SOCK).unlink(missing_ok=True)
    control = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    control.bind(SOCK)
    Path(TASKS).unlink(missing_ok=True)
    tasks = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    tasks.bind(TASKS)
    os.chmod(TASKS, 0o600)
    tasks.listen(4)
    sel = selectors.DefaultSelector()
    sel.register(tasks, selectors.EVENT_READ)
    sel.register(control, selectors.EVENT_READ)
    ui = Island(ROOT / "cursor-running.json", reviews.Recorder(review_pool, rex))
    stream = None
    scans = Reconciler()
    history = MacSessionHistory(history_pool)
    retry = check_at = cleanup_at = 0
    cleanup_job = None
    bar_ready = False
    try:
        while True:
            now = monotonic()
            if now >= cleanup_at and (not cleanup_job or cleanup_job.done()):
                if cleanup_job and cleanup_job.exception():
                    print(f"Dispatch cleanup failed: {cleanup_job.exception()}", file=sys.stderr)
                cleanup_at = now + 30
                cleanup_job = review_pool.submit(dispatch.cleanup, automatic=True)
            if now >= check_at:
                # Reload temporarily removes items. Keep processing Rex events
                # and redraw from scratch once the popup is registered again.
                try:
                    item = json.loads(subprocess.check_output([BAR, "--query", "rex.agents"], timeout=3))
                    summary = json.loads(subprocess.check_output([BAR, "--query", "rex.summary"], timeout=3))
                    script = item["scripting"]["script"]
                    items = summary["popup"]["items"]
                    if __file__ not in script:
                        return
                    bar_ready = "rex.recent.2" in items
                except (subprocess.SubprocessError, ValueError, KeyError, TypeError):
                    bar_ready = False
                if bar_ready:
                    dashboard = "rex.history" in items
                    if ui.dashboard != dashboard:
                        ui.last.clear()
                    ui.dashboard = dashboard
                else:
                    ui.last.clear()
                check_at = now + (10 if bar_ready else 1)
            if stream is None and now >= retry and Path(REX).exists():
                stream = subprocess.Popen([REX, "--autostart=false", "events", "--all", "--json"],
                                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                sel.register(stream.stdout, selectors.EVENT_READ)
                buf = b""
                scans = Reconciler()
            history.tick(pool)
            if stream:
                scans.tick(ui, pool)
                ui.sync_manual_reads(pool)
            for key, _ in sel.select(0.25):
                if key.fileobj is tasks:
                    # Apply a completed probe before handing a new picker its first snapshot.
                    ui.sync_manual_reads(pool)
                    try:
                        with tasks.accept()[0] as client:
                            client.settimeout(0.03)
                            client.sendall(json.dumps(list(ui.task_rows()), ensure_ascii=False).encode())
                    except OSError:
                        pass
                    continue
                if key.fileobj is control:
                    try:
                        payload, address = control.recvfrom(4096)
                        packet = json.loads(payload)
                        if isinstance(packet, dict):
                            scans.hook(ui, packet)
                        elif packet[:2] == ["tasks", "last-session"] and isinstance(packet[2], str):
                            history.jump(packet[2])
                        elif packet[:2] == ["tasks", "review"] and address:
                            handle_review(ui, control, address, packet[2])
                        else:
                            if packet[0] == "rex.title" and scans.future:
                                scans.renamed.add(packet[1])
                            ui.mouse(packet)
                    except (subprocess.SubprocessError, OSError, ValueError, TypeError, IndexError, KeyError) as exc:
                        print(f"Rex selection failed: {exc}", file=sys.stderr, flush=True)
                        scans.deadline = 0
                    continue
                chunk = os.read(stream.stdout.fileno(), 65536)
                if not chunk:
                    sel.unregister(stream.stdout)
                    stream.wait(timeout=2)
                    stream = None
                    last, phase = ui.last, ui.phase
                    ui = Island(ROOT / "cursor-running.json", reviews.Recorder(review_pool, rex))
                    ui.last, ui.phase = last, phase
                    check_at = 0
                    retry = monotonic() + 5
                    continue
                lines = (buf + chunk).split(b"\n")
                buf = lines.pop()
                for line in lines:
                    msg = json.loads(line)
                    if msg.get("type") not in ("session_event", "session_created", "session_removed"):
                        continue
                    event = msg.get("payload", {}).get("event", {})
                    kind = event.get("type")
                    payload = event.get("payload") or {}
                    bid = payload.get("block_id")
                    if not bid and isinstance(payload.get("block"), dict):
                        bid = payload["block"].get("block_id")
                    if kind == "block_event":
                        if payload.get("name") in ("program_status_changed", "program_status_removed",
                                                   "process_changed"):
                            scans.touch(bid)
                        if scans.future and payload.get("name") == "title_changed" and bid in ui.agents:
                            scans.renamed.add(bid)
                        if ui.event(msg):
                            scans.pending.add(bid)
                        if bid in ui.agents and bid in scans.early:
                            scans.replay(ui, bid)
                    elif bid and kind in ("block_created", "block_removed"):
                        scans.touch(bid)
                        if kind == "block_created":
                            scans.pending.add(bid)
                        else:
                            scans.pending.discard(bid)
                            scans.early.pop(bid, None)
                            ui.remove(bid)
                    elif msg.get("type") in ("session_created", "session_removed") or kind in (
                            "block_created", "block_removed", "window_removed", "session_renamed"):
                        scans.deadline = min(scans.deadline, monotonic() + 0.5)
            ui.checkpoint()
            ui.sync_cursor_titles()
            if bar_ready:
                try:
                    ui.draw()
                except subprocess.SubprocessError:
                    bar_ready = False
                    ui.last.clear()
                    check_at = monotonic() + 1
    finally:
        if stream:
            stream.terminate()
            stream.wait(timeout=2)
        tasks.close()
        Path(TASKS).unlink(missing_ok=True)
        control.close()
        Path(SOCK).unlink(missing_ok=True)


def main():
    if sys.argv[1:2] == ["tasks"]:
        try:
            task_command(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")
        except (OSError, ValueError, subprocess.SubprocessError):
            sys.exit("无法读取 AI 任务，请检查 Rex 和 SketchyBar 监听器。")
        return
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if sys.argv[1:] == ["listen"]:
        with ThreadPoolExecutor(max_workers=2) as pool, ThreadPoolExecutor(max_workers=3) as review_pool:
            with ThreadPoolExecutor(max_workers=1) as history_pool:
                serve(pool, review_pool, history_pool)
        return
    sender = os.getenv("SENDER", "forced")
    msg = [sender, os.getenv("NAME"), os.getenv("SCROLL_DELTA")]
    if len(sys.argv) == 3 and sys.argv[1] == "focus":
        msg = ["mouse.clicked", sys.argv[2], None]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
        try:
            client.sendto(json.dumps(msg).encode(), SOCK)
            return
        except (FileNotFoundError, ConnectionRefusedError):
            pass
    with (ROOT / "listener.log").open("w") as log:
        subprocess.Popen([sys.executable, __file__, "listen"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log)


if __name__ == "__main__":
    main()
