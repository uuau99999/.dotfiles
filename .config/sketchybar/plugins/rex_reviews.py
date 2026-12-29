"""Durable, per-turn review metadata and local actions for the Rex overview."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
from threading import Lock
from time import time
from urllib.parse import unquote, urlsplit

import rex_changes as changes
import rex_checks as checks
import rex_dispatch as dispatch

DIRECTORY = dispatch.ROOT.parent / "reviews"


def working_directory(rex, bid):
    """Resolve a local terminal directory without reading its contents."""
    for method in ("process", "pwd"):
        try:
            data = json.loads(rex("block", "call", method, "-s", bid, "-b", bid))
            path = (data.get("foreground") or {}).get("cwd") if method == "process" else data.get("pwd")
            if not isinstance(path, str) or not path:
                continue
            if path.startswith("file://"):
                path = unquote(urlsplit(path).path)
            if os.path.isabs(path) and Path(path).is_dir():
                return str(Path(path).resolve())
        except (AttributeError, ValueError, OSError, subprocess.SubprocessError):
            continue
    return ""


def observe(rex, block, partial):
    cwd = working_directory(rex, block)
    return cwd, changes.baseline(cwd, partial)


class Turn:
    """Keep one local snapshot per live pane. Never carry a request across turns."""

    def __init__(self, observation=None):
        self.token = os.urandom(16).hex()
        self.observation = observation
        self.completed = None
        self.lock = Lock()
        self.requested = False
        self.record = None
        self.key = ""

    def publish(self):
        # Serialize a late manual request with the worker finishing the same turn.
        if self.requested and self.record and not self.key:
            self.key = dispatch.save_review(DIRECTORY, self.record)
            if not self.key:
                self.requested = False
        return self.key

    def finish(self, rex, block, app, elapsed, status_time, finished, automatic):
        if self.observation:
            cwd, start = self.observation.result()
            summary = changes.summarize(start, finished)
            self.observation = None
        else:
            # An idle pane discovered on startup has no trustworthy Git baseline.
            cwd, summary = working_directory(rex, block), None
        record = dict(block=block, app=app, finished=finished, elapsed=elapsed,
                      status_time=status_time, cwd=cwd)
        if summary:
            record["git"] = summary
        with self.lock:
            self.record = record
            self.requested |= automatic
            key = self.publish()
        if automatic:
            dispatch.complete(block, status_time, key, summary)
        return key


class Recorder:
    """Only the listener replaces entries. Workers retain their original turn."""

    def __init__(self, pool, rex):
        self.pool = pool
        self.rex = rex
        self.turns = {}

    def clear(self, block):
        self.turns.pop(block, None)

    def start(self, block, partial=False):
        self.turns[block] = Turn(self.pool.submit(observe, self.rex, block, partial))

    def finish(self, block, app, elapsed, status_time, automatic):
        turn = self.turns[block]
        turn.completed = self.pool.submit(turn.finish, self.rex, block, app, elapsed, status_time,
                                          time(), automatic)

    def restore(self, block, key):
        # An offline report or a query may have recorded this turn before the UI.
        if block not in self.turns:
            self.turns[block] = Turn()
        self.turns[block].key = key

    def marker(self, block, status_time):
        if block not in self.turns and status_time is not None:
            self.turns[block] = Turn()
        turn = self.turns.get(block)
        if not turn:
            return []
        # Native timestamps are a fallback only for panes rediscovered after restart.
        # Two observed turns can share a coarse hook timestamp.
        marker = turn.key or ("" if turn.completed else status_time)
        return [marker, turn.token, turn.requested]

    def request(self, block, token, current):
        turn = self.turns.get(block)
        if not turn or token != turn.token or not current:
            raise ValueError("当前轮次已变化，请刷新后重新选择")
        with turn.lock:
            if turn.key:
                return turn.key
            turn.requested = True
            if turn.record:
                if not turn.publish():
                    raise ValueError("无法保存待验收记录")
            elif not turn.completed and not turn.observation:
                stamp = current["since"]
                turn.completed = self.pool.submit(turn.finish, self.rex, block, current["app"],
                                                  None, stamp, stamp, False)
            return turn.key


def pending():
    records = {}
    for path in DIRECTORY.glob("*.json"):
        try:
            data = json.loads(path.read_text())
            if (isinstance(data, dict) and all(isinstance(data.get(k), str) for k in ("block", "app", "cwd"))
                    and "elapsed" in data and isinstance(data["elapsed"], (int, type(None)))
                    and isinstance(data.get("finished"), (int, float))
                    and 0 < data["finished"] < 1e11 and isinstance(data.get("status_time"), (int, float))):
                records[path.stem] = data
        except (ValueError, OSError):
            continue
    return records


def combine(rows, records):
    """Join only an exact completion to its live excerpt, never a later turn on that block."""
    live, linked, review_rows = [], {}, []
    # On listener restart a native status timestamp can still identify the exact turn.
    restored = {(r["block"], r["app"], r["status_time"]): k for k, r in records.items()}
    for row in rows:
        key = row[7] if len(row) > 7 else ""
        if isinstance(key, (int, float)):
            key = restored.get((row[0], row[2], key), "")
        if not key:
            item = row[:7]
            if len(row) > 9 and row[9]:
                item[6] = ("正在加入验收" if row[7] is not None else "本轮完成后加入验收") + "  ·  " + item[6]
            live.append(item)
        elif key in records and records[key]["block"] == row[0]:
            linked[key] = row
        # A saved key absent from the queue has been manually accepted.
    for key, record in sorted(records.items(), key=lambda item: -item[1]["finished"]):
        row = linked.get(key)
        label = Path(record["cwd"]).name or "目录未知"
        status = "待验收·未读" if row and row[1] == "未查看" else "待验收"
        stamp = datetime.fromtimestamp(record["finished"]).strftime("%m-%d %H:%M:%S")
        title = row[4] if row else "已完成"
        reply = row[6] if row else ""
        stats = changes.summary(record.get("git"))
        snippet = reply or record["cwd"] or "目录未知"
        if stats:
            snippet = f"{stats}  ·  {snippet}"
        verification = checks.summary(record.get("checks"))
        if verification:
            snippet = f"{verification}  ·  {snippet}"
            if verification.startswith(("验证失败", "验证中断")):
                status += "·" + verification[:4]
        duration = "—"
        if record["elapsed"] is not None:
            minutes, seconds = divmod(record["elapsed"], 60)
            duration = f"{minutes:02}:{seconds:02}"
        review_rows.append(["review:" + key, status, record["app"], (row and row[3]) or label,
                            f"{stamp}  {title}", duration, snippet])
    active = [row for row in live if row[1] not in ("完成", "空闲", "未查看")]
    resting = [row for row in live if row[1] in ("完成", "空闲", "未查看")]
    return active + review_rows + resting


def accept_selected(keys, records, rows=None):
    """Confirm the displayed turns once, never an entire block, query or repository."""
    selected = {}
    for key in keys:
        name = key.removeprefix("review:")
        if not key.startswith("review:") or name not in records:
            raise ValueError("仅可确认待验收的任务，请用 Ctrl-P 筛选")
        path = DIRECTORY / (name + ".json")
        if not path.is_file():
            raise ValueError("此任务已验收，请刷新")
        record = json.loads(path.read_text())
        if len(keys) > 1 and checks.running(record.get("checks", {})):
            raise ValueError("批量验收包含正在验证的任务，请等验证结束或取消勾选")
        selected[path] = record
        heading = rows[key][2:5] if rows else [record["app"]]
        line = "  ".join([*heading, record["cwd"] or "目录未知", key])
        print("".join(c if c.isprintable() else " " for c in line))
        print(changes.summary(record.get("git")) or "Git 变化未知")
        print(checks.details(record.get("checks")))
    if input(f"确认验收 {len(selected)} 项任务？输入 y 确认，回车取消 > ").strip().lower() == "y":
        checks.accept(selected)


def jump_match(key, record, live, rex):
    """Validate the destination and distinguish a turn jump from a pane-only visit."""
    bid = record["block"] if record else key
    row = live.get(bid)
    if not row or (record and row[2] != record["app"]):
        raise ValueError("原 Agent 已离线，可用 Ctrl-G 或 Ctrl-N 查看工作目录")
    if not record or (len(row) > 7 and row[7] in (key[7:], record["status_time"])):
        return True
    if record["cwd"] and working_directory(rex, bid) == record["cwd"]:
        return False
    raise ValueError("此终端已切换任务且目录不匹配，可用 Ctrl-G 或 Ctrl-N 查看原目录")


def action(key, record, shortcut, rex, live):
    bid = record["block"] if record else key
    path = DIRECTORY / (key.removeprefix("review:") + ".json") if record else None
    if shortcut == "ctrl-x":
        if not record:
            raise ValueError("仅可确认待验收的任务")
        return accept_selected([key], {key.removeprefix("review:"): record})
    if record and shortcut in ("ctrl-t", "ctrl-v"):
        # A worker can finish or another picker can accept while fzf is open.
        if not path.is_file():
            raise ValueError("此任务已验收，请刷新")
        record = json.loads(path.read_text())
    if shortcut == "ctrl-v":
        if not record:
            raise ValueError("请选择待验收的任务")
        print(checks.details(record.get("checks")))
        print(changes.details(record.get("git")))
        input("按 Enter 返回概览…")
        return
    if not shortcut:
        jump_match(key, record, live, rex)
        return bid
    cwd = record["cwd"] if record else working_directory(rex, bid)
    if not cwd or not Path(cwd).is_dir():
        raise ValueError("无法定位原工作目录，未执行操作")
    if shortcut == "ctrl-t":
        return checks.verify(cwd, record, path, rex)
    subprocess.run([{"ctrl-g": "gitu", "ctrl-n": "nvim"}[shortcut]], cwd=cwd, check=True)
