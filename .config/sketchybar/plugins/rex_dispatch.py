"""First-turn tracking shared by ai and the Rex listener. Never capture terminal text."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import fcntl
import json
import math
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from time import monotonic, sleep, time

ROOT = Path.home() / ".local/state/rex/dispatch"
SOCKET = Path.home() / "Library/Caches/sketchybar-rex/tasks.sock"
FINAL = {"completed", "failed", "interrupted"}


def path_for(task):
    if not re.fullmatch(r"block:[a-zA-Z0-9_-]+", task):
        raise ValueError("需要派发回执中的完整 task_id")
    return ROOT / (task + ".json")


@contextmanager
def edit(path, *, create=False):
    # One short lock across listener transitions, child reports and verification updates.
    with (ROOT / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if create and path.exists():
            raise ValueError("派发 ID 已存在")
        data = {} if create else json.loads(path.read_text())
        before = data.copy()
        yield data
        if data != before:
            data["updated_at"] = time()
            with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False) as out:
                json.dump(data, out)
            os.replace(out.name, path)


def register(receipt, worker_pid):
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    task = receipt["block_id"]
    with edit(path_for(task), create=True) as data:
        fields = ("client", "agent", "session_id", "window_id", "block_id", "label", "cwd",
                  "worktree", "branch", "commit", "placement", "task_name", "keep")
        data.update({key: receipt[key] for key in fields if key in receipt})
        app = "OpenCode" if data["client"] == "opencode" else data["client"].capitalize()
        data.update(task_id=task, parent_block_id=os.getenv("REX_BLOCK") or None, worker_pid=worker_pid,
                    origin=str(Path.cwd()), app=app, state="launched", launched_at=time())
    receipt["task_id"] = task


def tracked(update):
    def apply(block, *args):
        # Never let missing or malformed dispatch state interrupt the listener.
        if not block.startswith("block:"):
            return
        try:
            path = path_for(block)
            if path.is_file():
                with edit(path) as data:
                    if data["task_id"] == block:
                        return update(data, *args)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f"Cannot update dispatch {block}: {exc}", file=sys.stderr)
    return apply


@tracked
def launch_failed(data):
    if data["state"] == "launched":
        data.update(state="failed", finished_at=time())


@tracked
def cursor_stop_matches(data, pid):
    # Cursor can finish before the listener receives its first prompt hook.
    return (data["client"] == "cursor" and pid == data["worker_pid"]
            and (data["state"] in ("launched", "running", "blocked") or data.get("reason") == "reported"))


@tracked
def transition(data, current, finished=None):
    """Bind a fresh block to its first observed owner and freeze the first outcome."""
    if data["state"] in FINAL or data["state"] == "collecting":
        if (data.get("reason") == "reported" and current.get("state") == "done"
                and owner_pid(current) == data["worker_pid"]
                and data["reported_at"] <= current.get("since", 0) <= data["reported_at"] + 60):
            data.setdefault("terminal_at", current["since"])
        if current.get("state") in ("working", "blocked") and data.get("placement"):
            data.update(keep=True, keep_reason="follow_up")
        if (current.get("state") == "done" and current.get("app") == data["app"]
                and owner_pid(current) == data["worker_pid"]
                and current.get("since") == data.get("terminal_at", data.get("status_time"))):
            return data.get("review_key")
        return
    return update_state(data, current, finished)


def owner_pid(current):
    owner = current.get("owner")
    if isinstance(owner, tuple) and len(owner) == 2:
        return owner[1]
    return owner.get("pid") if isinstance(owner, dict) else None


def update_state(data, current, finished=None):
    active = data["state"] in ("running", "blocked")
    state = current.get("state")
    pid = owner_pid(current)
    if data.get("placement") and pid is not None and pid != data["worker_pid"]:
        data.update(keep=True, keep_reason="owner_changed", state="interrupted", finished_at=time())
        return
    if not current or current.get("app") != data["app"] or (active and data.get("pid") != pid):
        if not active:
            return
        data["state"] = "interrupted"
    elif state == "error":
        data["state"] = "failed"
    elif state in ("working", "blocked"):
        data.update(state="running" if state == "working" else "blocked", pid=pid)
        progress = current.get("progress")
        data["progress"] = progress if type(progress) is int and 0 <= progress <= 100 else None
        kind = current.get("kind")
        data["needs"] = kind if state == "blocked" and kind in ("auth", "permission", "question") else None
        data.setdefault("started_at", time())
        return
    elif active and finished is not None:
        data.update(state="collecting", status_time=finished)
    elif state == "done" and pid == data["worker_pid"] and data["launched_at"] <= current.get("since", 0) <= time() + 1:
        finish_snapshot(data, current["since"], "recovered")
        return data["review_key"]
    else:
        return
    data["finished_at"] = time()
    return data["state"] == "collecting"


@tracked
def complete(data, status_time, review_key, git):
    if data["state"] != "collecting" or data.get("status_time") != status_time:
        return
    data.update(state="failed" if data.get("report_failed") else "completed",
                review_key=review_key, git=git)


@tracked
def verification(data, record, key):
    if data.get("review_key") == key and record["status_time"] == data.get("status_time"):
        batch = record["checks"]
        data["checks"] = dict(started=batch["started"], items=batch["items"], pid=batch.get("pid"))


def save_review(directory, record):
    """Both the standalone child reporter and the listener can publish a review."""
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as stream:
            json.dump(record, stream)
        path = Path(stream.name)
        path.rename(path.with_suffix(".json"))
        return path.name
    except OSError as exc:
        print(f"Cannot save Rex review: {exc}", file=sys.stderr, flush=True)
        return ""


def report(failed):
    task = os.environ.get("REX_BLOCK", "")
    if not task or task != os.environ.get("REX_DISPATCH_ID"):
        raise ValueError("仅派发的子任务可以提交总结")
    if sys.stdin.isatty():
        raise ValueError("请通过标准输入提供任务总结")
    raw = sys.stdin.buffer.read(16385)
    summary = raw.decode("utf-8").strip()
    if not summary or len(raw) > 16384 or "\0" in summary:
        raise ValueError("总结不能为空、包含 NUL 或超过 16 KiB")
    listener = live_rows() is not None
    with edit(path_for(task)) as data:
        if data["state"] in FINAL or data["state"] == "collecting" or "summary" in data:
            raise ValueError("该派发已结束或已提交总结")
        data.update(summary=summary, report_failed=failed, reported_at=time())
        # A child can explicitly finish even without the macOS listener.
        if data["state"] == "launched" or not listener:
            finish_snapshot(data, data["reported_at"], "reported")
    return {"ok": True, "task_id": task}


def rex(*args):
    binary = shutil.which("rex") or "/Applications/Rex.app/Contents/Helpers/Rex Server.rex/Contents/MacOS/rex"
    return subprocess.check_output([binary, "--autostart=false", "--timeout", "2s", *args],
                                   text=True, stderr=subprocess.DEVNULL, timeout=4)


def native(data):
    """Read lifecycle metadata only, without relying on the listener or the focused tab."""
    sid, bid = data["session_id"], data["block_id"]

    def call(method):
        return json.loads(rex("block", "call", method, "-s", sid, "-b", bid))

    proc = call("process")
    pid = data["worker_pid"]
    if any((proc.get(key) or {}).get("pid") != pid for key in ("child", "foreground")):
        raise ValueError("worker_changed")
    rows = call("program_status")["records"]
    if not rows and data["state"] in FINAL and data.get("review_key"):
        # A hook-only client must still have a matching, live completion.
        live = (live_rows() or {}).get(bid)
        if (live and len(live) > 10 and live[2] == data["app"] and live[10] == pid
                and live[1] in ("未查看", "完成", "空闲") and live[7] == data.get("review_key")):
            return {"state": "done"}, data["status_time"], False
    aliases = {"claude-code": "claude", "cursor-agent": "cursor", "grok-build": "grok"}
    matches = []
    for row in rows:
        app = (row.get("effective_app") or row.get("app") or "").lower()
        if not row.get("id") and owner_pid(row) == pid and aliases.get(app, app) == data["client"]:
            matches.append(row)
    if len(matches) != 1:
        raise ValueError("unknown_owner")
    row = matches[0]
    stamp = datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00")).timestamp()
    if not data["launched_at"] <= stamp <= time() + 1:
        raise ValueError("stale_status")
    busy = any(r is not row and r.get("state") not in ("done", "idle") for r in rows)
    return row, stamp, busy


def finish_snapshot(data, stamp, reason):
    # A missed start gives no trustworthy Git baseline. Keep a single review.
    record = dict(block=data["task_id"], app=data["app"], cwd=data.get("cwd", ""), finished=stamp,
                  elapsed=max(0, int(stamp - data["launched_at"])), status_time=stamp)
    key = save_review(ROOT.parent / "reviews", record)
    data.update(state="failed" if data.get("report_failed") else "completed", finished_at=stamp,
                review_key=key, status_time=stamp, reason=reason)


def reconcile(data):
    """Recover missed events without racing a live transition or replacing a final result."""
    if data["state"] in FINAL or time() - data["updated_at"] < 2:
        return data
    try:
        row, stamp, _ = native(data)
        state = row["state"]
        if state == "done" and time() - stamp < 1 and data["state"] != "launched":
            return data  # Give the listener a chance to save its Git observation.
        with edit(path_for(data["task_id"])) as current:
            if current["updated_at"] != data["updated_at"]:
                return current
            if current.get("pid", current["worker_pid"]) != current["worker_pid"]:
                return data
            if current["state"] == "collecting":
                if time() - current["updated_at"] < 120 or current.get("status_time") != stamp:
                    return data
            if state == "done":
                finish_snapshot(current, stamp, "recovered")
            elif state in ("blocked", "working", "error"):
                update_state(current, dict(row, app=current["app"]))
            return current
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return data


@tracked
def accepted(data, key):
    if key and data.get("review_key") == key:
        data["accepted_at"] = time()


@tracked
def collected(data):
    if data["state"] in FINAL and data.get("parent_block_id") == (os.getenv("REX_BLOCK") or None):
        if data.get("parent_block_id") or data.get("origin") == str(Path.cwd()):
            data.setdefault("collected_at", time())


def keep(task, key=None):
    with edit(path_for(task)) as data:
        if data["task_id"] != task or (key and key != data.get("review_key")):
            raise ValueError("请选择原派发任务")
        if data.get("closed_at"):
            raise ValueError("派发终端已关闭")
        data["keep"] = True
    return dict(task_id=task, keep=True)


def live_rows():
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(0.4)
            client.connect(str(SOCKET))
            with client.makefile("r", encoding="utf-8") as stream:
                return {row[0]: row for row in json.load(stream) if len(row) >= 7}
    except (OSError, ValueError, TypeError):
        return None


def read_task(task):
    path = path_for(task)
    if not path.is_file():
        raise ValueError(f"没有找到派发记录 {task}")
    data = json.loads(path.read_text())
    if data["task_id"] != task:
        raise ValueError("派发记录与任务 ID 不匹配")
    # A launcher can exit before the listener observes any activity. Never infer
    # success from process exit or from a missing socket. Allow queued events to settle.
    if data["state"] in ("launched", "running", "blocked"):
        try:
            os.kill(data["worker_pid"], 0)
        except ProcessLookupError:
            if time() - data["updated_at"] > 1:
                data.update(state="interrupted", reason="client_exited")
        except PermissionError:
            pass
    return data


def children():
    parent = os.getenv("REX_BLOCK") or None
    matches = []
    for path in ROOT.glob("block:*.json"):
        try:
            data = read_task(path.stem)
            if data["parent_block_id"] == parent and (parent or data["origin"] == str(Path.cwd())):
                matches.append((data["launched_at"], path.stem))
        except (OSError, KeyError, ValueError):
            continue
    return [key for _, key in sorted(matches, reverse=True)]


def verification_result(batch):
    if not batch:
        return None
    items = batch["items"]
    if any("code" not in item for item in items):
        state = "interrupted"
        if batch.get("pid"):
            try:
                os.kill(batch["pid"], 0)
                state = "running"
            except OSError:
                pass
    else:
        state = "passed" if items and all(item["code"] == 0 for item in items) else "failed"
    return dict(started=batch["started"], state=state, items=items)


def view(data, live, detailed):
    state = data["state"]
    row = (live or {}).get(data["task_id"])
    fields = ("task_id", "client", "agent", "session_id", "window_id", "block_id", "label",
              "cwd", "branch", "worktree", "commit", "state", "launched_at", "started_at",
              "finished_at", "updated_at", "reported_at", "reason", "placement", "task_name",
              "keep", "keep_reason", "accepted_at", "collected_at", "closed_at")
    output = {key: data[key] for key in fields if key in data}
    output["elapsed_seconds"] = max(0, int(data.get("finished_at", time()) - data["launched_at"]))
    output["has_report"] = "summary" in data
    if state in ("running", "blocked"):
        output.update(progress=data.get("progress"), needs=data.get("needs"))
    if row and row[2] == data["app"]:
        marker = row[7] if len(row) > 7 else None
        if ((state in ("running", "blocked") and marker is None)
                or (state == "completed" and marker and marker in (data.get("review_key"), data.get("status_time")))):
            output["activity"] = row[6]
            output["display_state"] = row[1]
    if detailed:
        output["checks"] = verification_result(data.get("checks"))
        for key in ("summary", "git", "review_key"):
            output[key] = data.get(key)
    return output


def query(command, ids, timeout):
    deadline = monotonic() + timeout
    ids = list(dict.fromkeys(ids)) or children()
    next_poll = 0
    while True:
        tasks = [read_task(key) for key in ids]
        if monotonic() >= next_poll:
            tasks = [reconcile(task) for task in tasks]
            next_poll = monotonic() + 2
        states = {row["state"] for row in tasks}
        done = states <= FINAL
        if command != "wait" or done or "blocked" in states or monotonic() >= deadline:
            break
        sleep(min(0.5, max(0, deadline - monotonic())))
    if command == "result":
        for task in tasks:
            if task["state"] in FINAL:
                collected(task["task_id"])
    live = live_rows() if tasks else None
    code = 0
    if command != "status":
        if "blocked" in states:
            code = 3
        elif not done:
            code = 124 if command == "wait" else 4
        elif states & {"failed", "interrupted"}:
            code = 1
    return code, dict(ok=code == 0, timed_out=code == 124, listener_available=live is not None,
                      tasks=[view(row, live, command == "result") for row in tasks])


def eligibility(data, now, legacy=False):
    if data.get("closed_at"):
        return "closed"
    if data.get("keep"):
        return data.get("keep_reason", "kept")
    if data.get("placement") not in ("session", "tab") and not legacy:
        return "legacy"
    if data["state"] not in ("completed", "failed"):
        return data["state"]
    if data.get("checks") and verification_result(data["checks"])["state"] == "running":
        return "verifying"
    if data.get("accepted_at"):
        return None
    if not data.get("summary") or not data.get("review_key"):
        return "missing_result"
    if data["state"] == "failed":
        if not data.get("report_failed"):
            return "unconfirmed_failure"
        due = data["finished_at"] + 7200
    elif data.get("collected_at"):
        due = data["collected_at"] + 60
    else:
        due = data["finished_at"] + 1800
    return "grace_period" if now < due else None


def visible(view, wid):
    # An attached GUI may list many sessions. Its selected session is independent
    # of the terminal which invoked ai. Refuse ambiguous client configurations.
    if view["active_window_id"] != wid:
        return False
    clients = [c for c in view["clients"] if c["info"]["kind"] != "cli"]
    if not clients:
        return False
    if len(clients) != 1 or clients[0]["info"].get("platform") != "macos":
        return True
    sid = subprocess.check_output([
        "/usr/bin/osascript", "-e", 'if application "Rex" is running then tell application "Rex" to get id of current session'
    ], text=True, timeout=1, stderr=subprocess.DEVNULL).strip().split("/")[-1]
    return not sid.startswith("session:") or sid == view["session_id"]


def background_jobs(pid):
    # Only inspect process and terminal identifiers, never command lines.
    rows = subprocess.check_output(["/bin/ps", "-axo", "pid=,pgid=,tty="], text=True, timeout=2)
    groups = {int(p): (group, tty) for p, group, tty in (line.split() for line in rows.splitlines())}
    group, tty = groups[pid]
    return tty in ("?", "??", "-") or any(t == tty and g != group for g, t in groups.values())


def inspect_session(sid):
    view = json.loads(rex("session", "inspect", sid, "--json"))
    if view["session_id"] != sid:
        raise ValueError("session_changed")
    return view


def check_target(data, owned):
    sid, wid, bid = (data[key] for key in ("session_id", "window_id", "block_id"))
    if bid != data["task_id"] or bid in (os.getenv("REX_BLOCK"), data.get("parent_block_id")):
        return "protected"
    row, stamp, busy = native(data)
    if busy or row["state"] not in ("idle", "done"):
        return "busy"
    if stamp != data.get("terminal_at", data.get("status_time")):
        if not (data.get("reported_at") == data.get("status_time") and not data.get("terminal_at")
                and data["reported_at"] <= stamp <= data["reported_at"] + 60):
            return "turn_changed"
    if background_jobs(data["worker_pid"]):
        return "background_jobs"
    view = inspect_session(sid)
    if view["label"] != data["label"]:
        return "renamed"
    windows = view["windows"]
    window = next((w for w in windows if w["window_id"] == wid), None)
    if not window or [b["block_id"] for layer in window["layers"] for b in layer["blocks"]] != [bid]:
        return "layout_changed"
    if data.get("task_name") and window.get("label") and window["label"] != data["task_name"]:
        return "renamed"
    if len(windows) == 1 and not owned:
        return "last_user_tab"
    if visible(view, wid):
        return "visible"
    return None


def close_worker(data, owned):
    # Target the exact pane, never an entire populated session or a label.
    sid, wid, bid = (data[key] for key in ("session_id", "window_id", "block_id"))
    with edit(path_for(bid)) as current:
        if current != data:
            return "changed"
        rex("block", "close", "-s", sid, "-w", wid, bid)
        current["closed_at"] = time()
    if owned:
        try:
            # session inspect omits the windows field when the last tab closes.
            view = json.loads(rex("window", "ls", "-s", sid, "--json"))
            if view["session_id"] == sid and view["windows"] == [] and view["label"] == data["label"]:
                rex("session", "kill", sid)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            # The server can also remove an empty session itself.
            pass
    return "closed"


def cleanup(ids=(), *, preview=False, legacy=False, automatic=False):
    if legacy and not ids:
        raise ValueError("--legacy 需要逐一指定已预览的历史 task_id")
    paths = [path_for(key) for key in dict.fromkeys(ids)] or sorted(ROOT.glob("block:*.json"))
    tasks = []
    records = []
    owned = set()
    for path in paths:
        try:
            data = read_task(path.stem)
            if not preview and data["state"] not in FINAL:
                data = reconcile(data)
            if data.get("placement") == "session":
                owned.add(data["session_id"])
            records.append(data)
        except (ValueError, OSError, TypeError, KeyError):
            if ids:
                raise ValueError(f"无法读取派发记录 {path.stem}")
    for data in records:
        if automatic and data.get("closed_at"):
            continue
        sid = data.get("session_id")
        managed = sid in owned or (legacy and "placement" not in data)
        entry = {key: data.get(key) for key in ("task_id", "session_id", "window_id", "label", "state")}
        try:
            reason = eligibility(data, time(), legacy)
            if not reason and preview:
                reason = check_target(data, managed)
                if not reason:
                    entry["action"] = "would_close"
            elif not reason:
                with (ROOT / ".placement.lock").open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    reason = check_target(data, managed)
                    if not reason:
                        entry["action"] = close_worker(data, managed)
            if reason:
                entry.update(action="skip", reason=reason)
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            entry.update(action="skip", reason="unverified")
        tasks.append(entry)
    return dict(ok=True, dry_run=preview, tasks=tasks)


def cli(command, argv):
    parser = argparse.ArgumentParser(prog="ai " + command)
    if command == "cleanup":
        parser.add_argument("task_ids", nargs="*")
        parser.add_argument("--dry-run", action="store_true", help="List eligible and protected workers without closing")
        parser.add_argument("--legacy", action="store_true", help="Explicitly include the listed pre-upgrade workers")
    elif command == "keep":
        parser.add_argument("task_id")
    elif command == "report":
        parser.add_argument("--failed", action="store_true", help="Mark the handoff as failed")
    else:
        parser.add_argument("task_ids", nargs="*" if command == "status" else "+",
                            help="Full task_id from ai dispatch")
        if command == "wait":
            parser.add_argument("--timeout", type=float, default=300, help="Maximum seconds to wait")
    args = parser.parse_args(argv)
    try:
        timeout = getattr(args, "timeout", 0)
        if not math.isfinite(timeout) or timeout < 0:
            raise ValueError("超时秒数必须为非负有限值")
        if command == "cleanup":
            if args.legacy and not args.dry_run:
                plan = cleanup(args.task_ids, preview=True, legacy=True)
                candidates = [item["task_id"] for item in plan["tasks"] if item["action"] == "would_close"]
                if candidates:
                    print("将关闭以下历史派发终端", *candidates, file=sys.stderr)
                    print("输入 y 确认，回车取消 > ", end="", flush=True, file=sys.stderr)
                    if not sys.stdin.isatty() or sys.stdin.readline().strip().lower() != "y":
                        raise ValueError("已取消历史终端清理")
                    args.task_ids = candidates
                else:
                    args.dry_run = True
            code, result = 0, cleanup(args.task_ids, preview=args.dry_run, legacy=args.legacy)
        elif command == "keep":
            code, result = 0, dict(ok=True, **keep(args.task_id))
        elif command == "report":
            code, result = 0, report(args.failed)
        else:
            code, result = query(command, args.task_ids, timeout)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        code, result = 2, dict(ok=False, error=str(exc))
    print(json.dumps(result, ensure_ascii=False))
    if code:
        raise SystemExit(code)
