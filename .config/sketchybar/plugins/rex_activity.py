#!/usr/bin/env python3
"""Send a short, local assistant progress update to the existing SketchyBar Rex listener."""
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys

SOCK = str(Path.home() / "Library/Caches/sketchybar-rex/events.sock")
EVENTS = ("PreToolUse", "PostToolUse", "Stop")


# Never register permission or private thought hooks.
CURSOR = {"sessionStart": "SessionStart", "beforeSubmitPrompt": "UserPromptSubmit", "afterAgentResponse": "PreToolUse",
          "preToolUse": "CursorTool", "postToolUse": "CursorTool", "stop": "Stop"}
GROK = (*EVENTS, "UserPromptSubmit")
CLIENTS = {"Codex": ".codex/hooks.json", "Claude": ".claude/settings.json",
           "Grok": ".grok/hooks/rex-activity.json", "Cursor": ".cursor/hooks.json"}


def excerpt(text):
    """Return one short public sentence, never a code block or a tool payload."""
    if not isinstance(text, str):
        return ""
    text = text[:2048].split("```", 1)[0]
    for line in text.splitlines():
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        line = " ".join(line.replace("**", "").replace("`", "").split()).strip("# -*")
        if len(line) < 5 or line.startswith(("$ ", "{", "<", "~~~")):
            continue
        if re.search(r"(?i)https?://|password|secret|token[=: ]|api[_-]?key|密钥|密码|sk-[\w-]{10,}", line):
            continue
        sentence = re.split(r"[。！？]|(?<=\.)\s+", line, maxsplit=1)[0]
        if len(sentence) >= 5:
            return sentence[:120]
    return ""


def transcript(app, session, data):
    """Only open a matching transcript in the client's own session directory."""
    if not isinstance(session, str) or not re.fullmatch(r"[\w-]{8,100}", session):
        return ""
    home = Path.home()
    path = data.get("transcript_path") or data.get("transcriptPath")
    if app == "Codex":
        root = Path(os.getenv("CODEX_HOME") or home / ".codex") / "sessions"
        path = Path(path) if path else next(root.glob(f"*/*/*/*-{session}.jsonl"), None)
        if not path or not path.name.endswith(f"-{session}.jsonl"):
            return ""
    elif app == "Claude" and path:
        root = Path(os.getenv("CLAUDE_CONFIG_DIR") or home / ".claude") / "projects"
        path = Path(path)
        if path.name != session + ".jsonl":
            return ""
    elif app == "Cursor" and path:
        root = (home / ".cursor/projects").resolve()
        path = Path(path).resolve()
        if (not path.is_relative_to(root) or len(path.relative_to(root).parts) != 4
                or path.parent.parent.name != "agent-transcripts"
                or path.parent.name != session or path.name != session + ".jsonl"):
            return ""
    elif app == "Grok":
        root = home / ".grok/sessions"
        path = next(root.glob(f"*/{session}/chat_history.jsonl"), None)
    else:
        return ""
    if not path or not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
        return ""
    # Hook calls must stay cheap even for very large conversations.
    with path.open("rb") as stream:
        offset = max(0, os.fstat(stream.fileno()).st_size - 262144)
        stream.seek(offset)
        lines = stream.read(262144).splitlines()
    for raw in reversed(lines[1:] if offset else lines):
        try:
            row = json.loads(raw)
        except (ValueError, UnicodeError):
            continue
        if app == "Codex":
            payload = row.get("payload") or {}
            if row.get("type") == "event_msg" and payload.get("type") in ("task_started", "task_complete", "user_message"):
                break
            if row.get("type") != "response_item" or payload.get("type") != "message":
                continue
            if payload.get("role") == "user":
                break
            if payload.get("role") != "assistant" or payload.get("phase") != "commentary":
                continue
            content = payload.get("content", [])
            kind = "output_text"
        elif app == "Cursor":
            if not isinstance(row, dict) or row.get("role") == "user":
                break
            if row.get("role") != "assistant":
                continue
            message = row.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, list):
                continue
            for item in reversed(content):
                if isinstance(item, dict) and item.get("type") == "text":
                    preview = excerpt(item.get("text"))
                    if preview:
                        return preview
            continue
        elif app == "Claude":
            message = row.get("message") or {}
            content = message.get("content", [])
            if row.get("type") == "user" and (isinstance(content, str) or any(
                    item.get("type") == "text" for item in content)):
                break
            if row.get("type") != "assistant" or message.get("role") != "assistant" or row.get("isSidechain"):
                continue
            kind = "text"
        else:
            if row.get("type") == "user" and not row.get("synthetic_reason"):
                break
            if row.get("type") != "assistant":
                continue
            content = row.get("content")
            kind = "text"
        if isinstance(content, list):
            content = " ".join(item.get("text", "") for item in content if item.get("type") == kind)
        preview = excerpt(content)
        if preview:
            return preview
    return ""


def cursor_pid():
    """Find the nearest CLI, skipping hook shells without reading command arguments."""
    pid = os.getppid()
    try:
        for _ in range(5):
            if pid <= 1:
                break
            row = subprocess.check_output(
                ["/bin/ps", "-p", str(pid), "-o", "ppid=,comm="],
                text=True, timeout=0.2, stderr=subprocess.DEVNULL)
            parent, path = row.strip().split(None, 1)
            if Path(path).name in ("agent", "cursor-agent") or "/cursor-agent/versions/" in path:
                return pid
            pid = int(parent)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def cursor_title_context(data):
    if data.get("is_background_agent") or data.get("agent_id") or data.get("parent_session_id"):
        return
    try:
        rule = (Path.home() / ".config/rex/title-rule.md").read_text().strip()
    except (OSError, UnicodeError):
        return
    if rule:
        prefix = "Rex terminal: REX_BLOCK is set. " if os.getenv("REX_BLOCK") else ""
        return {"additional_context": prefix + "The current host client is `cursor`.\n\n" + rule}


def report(app):
    block = os.getenv("REX_BLOCK")
    if app != "Cursor" and (not block or not os.path.exists(SOCK)):
        return
    data = json.load(sys.stdin)
    # Grok also discovers Claude and Cursor hooks. Only its own entry reports.
    if os.getenv("GROK_HOOK_EVENT") and app != "Grok":
        return
    event = data.get("hook_event_name") or data.get("hookEventName")
    session = data.get("session_id") or data.get("sessionId") or data.get("conversation_id")
    if app == "Cursor":
        if not block and event not in ("sessionStart", "beforeSubmitPrompt"):
            return
        # A child may inherit REX_BLOCK but has its own conversation and
        # cannot own the parent's timer. Some CLI hooks omit transcript_path.
        path = data.get("transcript_path") or data.get("transcriptPath")
        conversation = data.get("conversation_id") or session
        if (data.get("subagent_id") or data.get("parent_conversation_id")
                or (path and "subagents" in Path(path).parts)):
            return
        if (not path and isinstance(conversation, str) and re.fullmatch(r"[\w-]{8,100}", conversation)
                and next((Path.home() / ".cursor/projects").glob(
                    f"*/agent-transcripts/*/subagents/{conversation}.jsonl"), None)):
            return
        if event not in CURSOR:
            return
        # Outside Rex only supply the shared CLI instructions. Never report activity.
        if event == "sessionStart" or not block:
            return cursor_title_context(data)
        event = CURSOR[event]
    if app == "Grok":
        session = session or os.getenv("GROK_SESSION_ID")
        event = event or os.getenv("GROK_HOOK_EVENT")
        event = {e.lower(): e for e in GROK}.get(event.replace("_", "").lower(), event)
    allowed = CURSOR.values() if app == "Cursor" else GROK if app == "Grok" else EVENTS
    if event not in allowed or not session or data.get("agent_id") or data.get("parent_session_id"):
        return
    msg = dict(block=block, app=app, session=session, event=event,
               call=data.get("tool_use_id") or data.get("toolUseId", ""))
    if app == "Cursor":
        msg["cursor_pid"] = cursor_pid()
    if event == "Stop":
        # A final public reply may arrive after Rex has already reported done.
        preview = excerpt(data.get("last_assistant_message"))
        if preview:
            msg["activity"] = preview
    elif event == "CursorTool":
        # Keep the lifecycle event even when the transcript is missing or unreadable.
        try:
            preview = transcript(app, data.get("conversation_id") or session, data)
        except (OSError, RuntimeError, TypeError, ValueError):
            preview = ""
        if preview:
            msg["activity"] = preview
    elif event not in ("Stop", "UserPromptSubmit"):
        if app in ("Cursor", "OpenCode"):
            preview = excerpt(data.get("text"))
        else:
            preview = transcript(app, session, data)
        if preview:
            msg["activity"] = preview
        elif app != "Grok":
            return
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
            client.setblocking(False)
            client.sendto(json.dumps(msg, ensure_ascii=False).encode(), SOCK)
    except OSError:
        pass  # Title instructions also work while SketchyBar is offline.
    # Resumed Cursor conversations skip sessionStart. Keep submit non-blocking
    # and leave any other hook's permission decision untouched.
    if app == "Cursor" and event == "UserPromptSubmit":
        return cursor_title_context(data)


def plugin_dir():
    deployed = Path.home() / ".config/sketchybar/plugins"
    return deployed if (deployed / "rex_opencode/tui.js").is_file() else Path(__file__).resolve().parent


def register_plugin(settings, path):
    source = plugin_dir() / "rex_opencode/tui.js"
    if not source.is_file():
        raise ValueError("Deploy the OpenCode adapter first")
    # V2 resolves a package directory. V1 imports the TUI entry file.
    v2 = path.name == "cli.json"
    entry = os.path.relpath(source.parent if v2 else source, path.parent)
    plugins = settings.setdefault("plugins" if v2 else "plugin", [])
    suffixes = ("/sketchybar/plugins/rex_opencode", "/sketchybar/plugins/rex_opencode/tui.js",
                "/sketchybar/plugins/rex_opencode.js")
    for i, plugin in enumerate(plugins):
        if isinstance(plugin, str) and plugin.endswith(suffixes):
            plugins[i] = entry
            return
    plugins.append(entry)


def register_hooks(settings, app):
    import shlex

    hooks = settings.setdefault("hooks", {})
    command = f'"$HOME/.local/bin/rex-activity" {app}'
    if not (Path.home() / ".local/bin/rex-activity").is_file():
        source = plugin_dir() / "rex_activity.py"
        if not source.is_file():
            raise ValueError("Deploy the SketchyBar plugin before installing hooks")
        command = f'/usr/bin/env python3 {shlex.quote(str(source))} {app}'

    def owned(hook):
        if hook.get("type", "command") != "command":
            return False
        try:
            words = shlex.split(hook.get("command", ""))
        except ValueError:
            return False
        return (words == ["$HOME/.local/bin/rex-activity", app] or
                (len(words) == 4 and words[:2] == ["/usr/bin/env", "python3"]
                 and words[2].endswith("/.config/sketchybar/plugins/rex_activity.py")
                 and words[3] == app))

    if app == "Cursor":
        settings.setdefault("version", 1)
        for key in ("afterShellExecution", "afterFileEdit", "afterMCPExecution"):
            if key in hooks:
                hooks[key] = [h for h in hooks[key] if not owned(h)]
                if not hooks[key]:
                    del hooks[key]
    for event in {"Cursor": CURSOR, "Grok": GROK}.get(app, EVENTS):
        groups = hooks.setdefault(event, [])
        entries = groups if app == "Cursor" else [h for group in groups for h in group["hooks"]]
        existing = [h for h in entries if owned(h)]
        if existing:
            for hook in existing:
                if hook["command"] != command:
                    hook["command"] = command
        elif app == "Cursor":
            groups.append({"command": command})
        else:
            groups.append({"hooks": [{"type": "command", "command": command, "timeout": 2}]})


def install(app, path):
    """Merge into user-owned settings without replacing unrelated hooks."""
    import stat
    import tempfile

    if path.is_symlink():
        raise ValueError(f"Refusing to replace symlink: {path}")
    original = path.read_bytes() if path.exists() else b"{}"
    settings = json.loads(original)
    if app == "OpenCode":
        register_plugin(settings, path)
    else:
        register_hooks(settings, app)
    if settings == json.loads(original):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write((json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode())
    staged = Path(tmp.name)
    try:
        if path.exists():
            if path.read_bytes() != original:
                raise ValueError(f"Settings changed during install: {path}")
            staged.chmod(stat.S_IMODE(path.stat().st_mode))
        staged.replace(path)
        print(f"Updated {path}")
    finally:
        staged.unlink(missing_ok=True)


if __name__ == "__main__" and sys.argv[1:] == ["--install"]:
    tui = ".config/opencode/tui.jsonc"
    if not (Path.home() / tui).exists() and (Path.home() / ".config/opencode/tui.json").exists():
        tui = ".config/opencode/tui.json"
    clients = list(CLIENTS.items())
    cli = ".config/opencode/cli.json"
    if (Path.home() / tui).exists():
        clients.append(("OpenCode", tui))
    # Leave first-run V1 migration to OpenCode when only legacy settings exist.
    if (Path.home() / cli).exists() or not (Path.home() / tui).exists():
        clients.append(("OpenCode", cli))
    for app, rel in clients:
        try:
            install(app, Path.home() / rel)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            print(f"Skipping {app} activity hooks: {exc}", file=sys.stderr)
elif __name__ == "__main__" and len(sys.argv) == 2 and sys.argv[1] in (*CLIENTS, "OpenCode"):
    response = None
    try:
        response = report(sys.argv[1])
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # A missing bar or unexpected payload must never block the tool.
    if sys.argv[1] == "Cursor":
        print(json.dumps(response or {}))
