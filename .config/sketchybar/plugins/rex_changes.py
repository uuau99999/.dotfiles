"""Read-only Git observations for a single agent turn. Never save patches or file contents."""
from pathlib import Path
import os
import subprocess
from time import time

MAX_PATHS = 60
GIT_ERRORS = (OSError, subprocess.SubprocessError, ValueError)


def git(cwd, *args):
    data = subprocess.check_output(
        ["git", "--no-optional-locks", "-C", cwd, *args], timeout=3, stderr=subprocess.DEVNULL,
        env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1"))
    return os.fsdecode(data)


def snapshot(root):
    # Index metadata and lstat help distinguish unchanged pre-existing edits. Neither
    # file contents nor a copy of the index is needed, even for untracked files.
    raw = git(root, "status", "--porcelain=v2", "--branch", "--no-ahead-behind",
              "--no-renames", "--untracked-files=all", "-z")
    head = branch = None
    dirty = {}
    for line in raw.split("\0"):
        if line.startswith("# branch.oid "):
            head = line.split(" ", 2)[2]
        elif line.startswith("# branch.head "):
            branch = line.split(" ", 2)[2]
        elif line.startswith(("1 ", "u ", "? ")):
            parts = line.split(" ", {"1": 8, "u": 10, "?": 1}[line[0]])
            path = parts[-1]
            try:
                stat = (Path(root) / path).lstat()
                signature = (stat.st_mode, stat.st_size, stat.st_mtime_ns, stat.st_ino)
            except FileNotFoundError:
                signature = None
            dirty[path] = (parts[:-1], signature)
            if len(dirty) > 5000:
                raise ValueError("Too many paths")
    if not head or not branch or head == "(initial)":
        raise ValueError("No baseline commit")
    return head, branch, dirty


def baseline(cwd, partial=False):
    if not cwd:
        return None
    try:
        root = git(cwd, "rev-parse", "--show-toplevel").removesuffix("\n")
        head, branch, dirty = snapshot(root)
        return dict(root=root, head=head, branch=branch, dirty=dirty, captured=time(), partial=partial)
    except GIT_ERRORS:
        return None


def summarize(start, finished):
    if not start:
        return None
    root, base, before = start["root"], start["head"], start["dirty"]
    result = dict(root=root, base=base, branch=start["branch"], existing=len(before), partial=start["partial"])
    if start["captured"] > finished:
        return dict(result, warning="完成时尚未取得基线")
    try:
        if git(root, "rev-parse", "--show-toplevel").removesuffix("\n") != root:
            return dict(result, warning="工作树已改变")
        head, branch, after = snapshot(root)
        result.update(head=head, end_branch=branch)
        if branch != start["branch"]:
            return dict(result, warning="任务期间切换了分支")
        commits = 0
        if head != base:
            if git(root, "merge-base", base, head).strip() != base:
                return dict(result, warning="提交历史已改变")
            commits = int(git(root, "rev-list", "--count", base + ".." + head))
        raw = git(root, "diff", "--numstat", "--no-renames", "--no-ext-diff",
                  "--no-textconv", "-z", base, "--")
        if git(root, "rev-parse", "HEAD").strip() != head:
            return dict(result, warning="采集时 HEAD 发生变化")
        # Diff against the original HEAD includes new commits plus staged and
        # unstaged changes. Original dirty paths cannot use that baseline.
        paths = {p: "原有改动涉及的文件" for p, state in before.items() if after.get(p) != state}
        uncertain = len(paths)
        added = removed = 0
        for entry in raw.split("\0"):
            if not entry:
                continue
            plus, minus, name = entry.split("\t", 2)
            if name in before:
                continue
            if plus == "-":
                paths[name] = "二进制"
            else:
                added += int(plus)
                removed += int(minus)
                paths[name] = f"+{plus} -{minus}"
        for name, (fields, _) in after.items():
            if name not in before:
                # A staged edit can be undone in the working tree, hiding it from diff HEAD.
                paths.setdefault(name, {"?": "未跟踪", "u": "冲突"}.get(fields[0], "索引或工作区变化"))
        return dict(result, commits=commits, added=added, removed=removed, files=len(paths),
                    uncertain=uncertain, paths=list(paths.items())[:MAX_PATHS])
    except GIT_ERRORS:
        return dict(result, warning="无法读取完整的 Git 变化")


def summary(data):
    if not data:
        return ""
    if data.get("warning"):
        return data["warning"]
    label = "部分时段" if data["partial"] else "工作区"
    stats = f"{label} {data['files']} 文件  +{data['added']} -{data['removed']}  {data['commits']} 提交"
    if data["uncertain"]:
        stats += f"  含 {data['uncertain']} 个原有改动文件"
    return stats


def details(data):
    if not data:
        return "未取得 Git 基线（旧记录、非 Git 目录或采集失败）"
    branch = data["branch"]
    if data.get("end_branch", branch) != branch:
        branch += " → " + data["end_branch"]
    lines = [data["root"], f"分支  {branch}", f"基线  {data['base'][:12]}  ·  已有改动 {data['existing']} 项"]
    if data.get("head"):
        lines.append("结束  " + data["head"][:12])
    lines += ["", summary(data)]
    if not data.get("warning"):
        lines += ["工作区净变化可能包含并行修改，无法确定作者。", "原有改动文件、二进制和未跟踪文件不计入行数。"]
        if data["partial"]:
            lines.append("开始监听时任务已在运行，仅统计观察到的时段。")
        lines.extend(f"{label}  {name}" for name, label in data["paths"])
        if data["files"] > len(data["paths"]):
            lines.append(f"仅列出前 {len(data['paths'])} 项")
    return "\n".join("".join(c if c.isprintable() else " " for c in line) for line in lines)
