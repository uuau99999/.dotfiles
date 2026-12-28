"""First-turn tracking shared by ai and the Rex listener. Never capture terminal text."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import math
import os
from pathlib import Path
import re
import socket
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
                  "worktree", "branch", "commit")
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
def transition(data, current, finished=None):
    """Bind a fresh block to its first observed owner and freeze the first outcome."""
    if data["state"] in FINAL or data["state"] == "collecting":
        return
    active = data["state"] in ("running", "blocked")
    state = current.get("state")
    owner = current.get("owner")
    pid = owner.get("pid") if isinstance(owner, dict) else None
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
    elif active and state in ("idle", "done"):
        # The listener restarted between observations. There is no reliable end-of-turn event.
        data["state"] = "interrupted"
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
            finished = data["reported_at"]
            record = dict(block=task, app=data["app"], cwd=data.get("cwd", ""), finished=finished,
                          elapsed=max(0, int(finished - data["launched_at"])), status_time=finished)
            key = save_review(ROOT.parent / "reviews", record)
            data.update(state="failed" if failed else "completed", finished_at=finished,
                        review_key=key, status_time=finished)
    return {"ok": True, "task_id": task}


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
              "finished_at", "updated_at", "reported_at", "reason")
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
    while True:
        tasks = [read_task(key) for key in ids]
        states = {row["state"] for row in tasks}
        done = states <= FINAL
        if command != "wait" or done or "blocked" in states or monotonic() >= deadline:
            break
        sleep(min(0.5, max(0, deadline - monotonic())))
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


def cli(command, argv):
    parser = argparse.ArgumentParser(prog="ai " + command)
    if command == "report":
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
        if command == "report":
            code, result = 0, report(args.failed)
        else:
            code, result = query(command, args.task_ids, timeout)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        code, result = 2, dict(ok=False, error=str(exc))
    print(json.dumps(result, ensure_ascii=False))
    if code:
        raise SystemExit(code)
