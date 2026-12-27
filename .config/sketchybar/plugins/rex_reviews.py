"""Durable, per-turn review metadata and local actions for the Rex overview."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import time
from urllib.parse import unquote, urlsplit

import rex_changes as changes
import rex_checks as checks

DIRECTORY = Path.home() / ".local/state/rex/reviews"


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


def save(block, app, finished, elapsed, status_time, observation):
    # Only these fields may cross the disk boundary. Never serialize a hook or a task row.
    cwd, start = observation.result()
    record = dict(block=block, app=app, finished=finished, elapsed=elapsed, status_time=status_time,
                  cwd=cwd)
    summary = changes.summarize(start, finished)
    if summary:
        if (not summary.get("warning") and summary.get("partial") is False
                and summary.get("files") == 0 and summary.get("commits") == 0):
            # Keep the live completion and unread marker without a durable review.
            return ""
        record["git"] = summary
    try:
        DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=DIRECTORY, delete=False) as stream:
            json.dump(record, stream)
        path = Path(stream.name)
        path.rename(path.with_suffix(".json"))
        return path.name
    except OSError as exc:
        print(f"Cannot save Rex review: {exc}", file=sys.stderr, flush=True)
        return ""


class Recorder:
    """Only the listener touches the per-block map. Workers handle immutable snapshots."""

    def __init__(self, pool, rex):
        self.pool = pool
        self.rex = rex
        self.observations = {}
        self.completed = {}

    def clear(self, block):
        self.observations.pop(block, None)
        self.completed.pop(block, None)

    def start(self, block, partial=False):
        self.clear(block)
        self.observations[block] = self.pool.submit(observe, self.rex, block, partial)

    def finish(self, block, app, elapsed, status_time):
        observation = self.observations.pop(block)
        self.completed[block] = self.pool.submit(save, block, app, time(), elapsed, status_time, observation)

    def key(self, block):
        future = self.completed.get(block)
        return future.result() if future and future.done() else ""


def pending():
    records = {}
    for path in DIRECTORY.glob("*.json"):
        try:
            data = json.loads(path.read_text())
            if (isinstance(data, dict) and all(isinstance(data.get(k), str) for k in ("block", "app", "cwd"))
                    and isinstance(data.get("elapsed"), int) and isinstance(data.get("finished"), (int, float))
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
            live.append(row[:7])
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
        minutes, seconds = divmod(record["elapsed"], 60)
        review_rows.append(["review:" + key, status, record["app"], (row and row[3]) or label,
                            f"{stamp}  {title}", f"{minutes:02}:{seconds:02}", snippet])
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
        if record and bid in live and live[bid][2] == record["app"]:
            marker = live[bid][7] if len(live[bid]) > 7 else None
            if marker not in (key.removeprefix("review:"), record["status_time"]):
                raise ValueError("此终端已切换任务，可用 Ctrl-G 或 Ctrl-N 查看原目录")
        if bid not in live or (record and live[bid][2] != record["app"]):
            raise ValueError("原 Agent 已离线，可用 Ctrl-G 或 Ctrl-N 查看工作目录")
        return bid
    cwd = record["cwd"] if record else working_directory(rex, bid)
    if not cwd or not Path(cwd).is_dir():
        raise ValueError("无法定位原工作目录，未执行操作")
    if shortcut == "ctrl-t":
        return checks.verify(cwd, record, path, rex)
    subprocess.run([{"ctrl-g": "gitu", "ctrl-n": "nvim"}[shortcut]], cwd=cwd, check=True)
