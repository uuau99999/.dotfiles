// Use the TUI process, since a shared server cannot identify the Rex pane. Do not send prompts, command text or tool results.
import { spawn } from "node:child_process";
import { existsSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const home = homedir();
const helper = join(home, ".local/bin/rex-activity");
const source = join(dirname(realpathSync(fileURLToPath(import.meta.url))), "..", "rex_activity.py");

function report(sessionID, text) {
  if (!sessionID || !text || !existsSync(join(home, "Library/Caches/sketchybar-rex/events.sock"))) return;
  const args = existsSync(helper) ? [helper, "OpenCode"] : ["python3", source, "OpenCode"];
  const child = spawn("/usr/bin/env", args, { stdio: ["pipe", "ignore", "ignore"], timeout: 1000 });
  child.on("error", () => {});
  child.stdin.on("error", () => {});
  child.stdin.end(JSON.stringify({
    hook_event_name: "PreToolUse", session_id: sessionID, text: text.slice(0, 2048),
  }));
}

export default {
  id: "dotfiles.rex-activity",
  setup(ctx) {
    if (!process.env.REX_BLOCK) return;
    return ctx.data.on("session.text.ended", ({ data }) => {
      const route = ctx.ui.router.current();
      if (data.assistantMessageID && route.type === "session" && route.sessionID === data.sessionID) {
        report(data.sessionID, data.text);
      }
    });
  },
  async tui(api) {
    if (!process.env.REX_BLOCK) return;
    const assistants = new Set();
    const messages = api.event.on("message.updated", ({ properties: { info } }) => {
      if (info.role !== "assistant") return;
      if (assistants.size >= 128) assistants.delete(assistants.values().next().value);
      assistants.add(info.id);
    });
    const parts = api.event.on("message.part.updated", ({ properties: { part } }) => {
      const route = api.route.current;
      if (route?.name === "session" && route.params?.sessionID === part.sessionID &&
          assistants.has(part.messageID) && part.type === "text" && part.time?.end && !part.synthetic) {
        report(part.sessionID, part.text);
      }
    });
    return () => { messages(); parts(); };
  },
};
