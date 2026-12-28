"""User-confirmed project checks for the Rex review overview."""
from contextlib import contextmanager
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
import tempfile
from time import monotonic, time

import rex_changes as changes
import rex_dispatch as dispatch

CONFIG = Path.home() / ".config/rex/worktree-checks.json"
OPENED = object()
DOTFILES = {
    "Rex tests": ["python3", "-B", "-m", "unittest", "discover", "-s", "tests"],
    "Nix flake": ["nix", "flake", "check", "./nix", "--impure", "--no-write-lock-file"],
}


def project(cwd):
    """Share presets across checkouts, but never execute in a sibling checkout."""
    try:
        root = changes.git(cwd, "rev-parse", "--show-toplevel").removesuffix("\n")
    except changes.GIT_ERRORS:
        return cwd, cwd
    worktrees = changes.git(root, "worktree", "list", "--porcelain", "-z")
    primary = worktrees.split("\0", 1)[0].removeprefix("worktree ")
    return root, primary


def valid(value):
    return isinstance(value, str) and bool(value.strip()) and value.isprintable()


def presets(primary):
    settings = json.loads(CONFIG.read_text()) if CONFIG.is_file() else {}
    if not isinstance(settings, dict):
        raise ValueError("worktree-checks.json 应为按项目路径配置的对象")
    default = DOTFILES if primary == str(Path.home() / ".dotfiles") else {}
    items = settings.get(primary, default)
    if not isinstance(items, dict) or not all(
            valid(name) and isinstance(argv, list) and argv and all(map(valid, argv))
            for name, argv in items.items()):
        raise ValueError("验证预设应为检查名称到非空命令参数数组的映射")
    return list(items.items())


def choose(cwd, record):
    root, primary = project(cwd)
    if not valid(root) or not valid(cwd):
        raise ValueError("验证目录包含控制字符")
    saved = (record or {}).get("git") or {}
    if saved.get("root") and saved["root"] != root:
        raise ValueError("原工作树已变化，无法验证")
    items = presets(primary)
    if not record:
        print("当前任务尚未进入验收队列，仅在终端显示验证结果。")
    if items:
        print(f"项目验证  {root}")
        for index, (name, argv) in enumerate(items, 1):
            print(f"  {index}  {name}  ·  {shlex.join(argv)}")
        choice = input("回车全部  ·  数字单项  ·  m 自定义  ·  q 返回 > ").strip().lower()
        if choice == "q":
            return
        if choice == "m":
            items = []
        elif choice:
            if not choice.isdecimal() or not 1 <= int(choice) <= len(items):
                raise ValueError("请选择有效的验证项")
            items = [items[int(choice) - 1]]
    if not items:
        root = cwd
        print("自定义验证目录  " + cwd)
        argv = shlex.split(input("验证命令（不经 shell，留空取消）> "))
        if not argv:
            return
        if not all(map(valid, argv)):
            raise ValueError("验证命令含空参数或控制字符")
        items = [("自定义", argv)]
    print("验证当前目录内容  " + root)
    for name, argv in items:
        print(f"  {name}  ·  {shlex.join(argv)}")
    if input("输入 y 确认运行，回车取消 > ").strip().lower() == "y":
        return root, items


@contextmanager
def locked(path):
    # Serialize only metadata updates and acceptance, never a subprocess.
    with (path.parent / ".checks.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def accept(selected):
    with locked(next(iter(selected))):
        for path, expected in selected.items():
            if not path.is_file() or json.loads(path.read_text()) != expected:
                raise ValueError("任务或验证结果已变化，请刷新后重新确认")
        for path, record in selected.items():
            path.unlink()
            dispatch.accepted(record["block"], path.stem)


def running(batch):
    pid = batch.get("pid")
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def update(path, batch, first=False):
    if not path:
        return
    with locked(path):
        if not path.exists():
            if first:
                raise ValueError("此任务已验收，取消验证")
            return
        data = json.loads(path.read_text())
        previous = data.get("checks", {})
        if first and running(previous):
            raise ValueError("此任务正在验证中")
        if not first and previous.get("started") != batch["started"]:
            return
        data["checks"] = batch
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
            json.dump(data, out)
        os.replace(out.name, path)
        dispatch.verification(data["block"], data, path.stem)


def summary(batch):
    if not batch:
        return ""
    items = batch["items"]
    total = len(items)
    passed = sum(item.get("code") == 0 for item in items)
    if running(batch):
        done = sum("code" in item for item in items)
        return f"验证中 {done}/{total}"
    if any("code" not in item for item in items):
        return f"验证中断 {passed}/{total} 通过"
    status = f"验证通过 {total}/{total}" if passed == total else f"验证失败 {passed}/{total} 通过"
    return f"{status} · {items[0]['name']}" if total == 1 else status


def details(batch):
    if not batch:
        return "暂无验证结果"
    stamp = datetime.fromtimestamp(batch["started"]).strftime("%m-%d %H:%M:%S")
    lines = [f"{summary(batch)}  ·  {stamp}  ·  {batch['cwd']}"]
    for item in batch["items"]:
        result = item["state"]
        if "code" in item:
            result += f"  ·  退出码 {item['code']}  ·  {item['seconds']}s"
        elif not running(batch):
            result = "未完成"
        lines.append(f"  {item['name']}  {result}")
    return "\n".join(lines)


def run(cwd, items, path):
    batch = dict(pid=os.getpid(), started=time(), cwd=cwd,
                 items=[dict(name=name, state="排队中") for name, _ in items])
    update(path, batch, first=True)
    print("验证目录  " + cwd, flush=True)
    try:
        for item, (name, argv) in zip(batch["items"], items):
            item["state"] = "运行中"
            update(path, batch)
            print(f"\n▶ {name}", flush=True)
            start = monotonic()
            try:
                code = subprocess.run(argv, cwd=cwd).returncode
            except OSError as exc:
                print(exc, file=sys.stderr)
                code = 127
            if code < 0:
                break
            item.update(state="通过" if code == 0 else "失败", code=code,
                        seconds=round(monotonic() - start, 2))
    except KeyboardInterrupt:
        pass
    finally:
        batch.pop("pid")
        update(path, batch)
    print("\n" + details(batch), flush=True)
    return batch


def launch(cwd, items, path, rex, origin):
    # The private handoff keeps argv out of Rex's saved window command and review files.
    with tempfile.TemporaryDirectory(dir="/tmp") as temp, socket.socket(socket.AF_UNIX) as server:
        address = temp + "/checks.sock"
        server.bind(address)
        server.listen(1)
        server.settimeout(6)
        rex("window", "new", "-s", origin, "Verify", "--cwd", cwd, "--keep-open", "--shell=none",
            "--json", "--", sys.executable, "-B", str(Path(__file__).resolve()), address)
        with server.accept()[0] as worker:
            worker.settimeout(3)
            worker.sendall(json.dumps([cwd, items, str(path) if path else None, os.environ["PATH"]]).encode())
    return OPENED


def verify(cwd, record, path, rex):
    if record and running(record.get("checks", {})):
        raise ValueError("此任务正在验证中")
    selection = choose(cwd, record)
    if not selection:
        return
    root, items = selection
    origin = os.getenv("REX_BLOCK")
    if origin:
        return launch(root, items, path, rex, origin)
    batch = run(root, items, path)
    input(summary(batch) + "，按 Enter 返回…")


if __name__ == "__main__":
    # A saved Rex window may be restored long after the handoff disappeared.
    if not Path(sys.argv[1]).is_socket():
        sys.exit("验证请求已过期，请从任务概览重新发起。")
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(6)
        client.connect(sys.argv[1])
        with client.makefile("r", encoding="utf-8") as stream:
            cwd, items, filename, search = json.load(stream)
    os.environ["PATH"] = search
    try:
        result = run(cwd, items, Path(filename) if filename else None)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
    sys.exit(0 if all(row.get("code") == 0 for row in result["items"]) else 1)
