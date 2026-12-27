# Claude Code and Codex

## Claude Code conventions

| File | Role |
|------|------|
| `.claude/CLAUDE_GLOBAL.md` | Global rules deployed to `~/.claude/CLAUDE.md` |
| `.claude/CLAUDE.md` | Project-local entry point importing the root guide |
| `.claude/settings.json` | Reference copy only. Live file is writable `~/.claude/settings.json` and must not be added back to `home.file` |
| `.claude/hooks/` | permission-guard, post-edit-lint-smart |
| `.claude/skills/` | bash-helper, create-skill, git-commit and rex-agent |
| `.claude/skills/rex-agent/SKILL.md` | Home Manager installs the personal `/rex-agent` skill for explicit Claude delegation |

After a deployed `.claude/` change (`CLAUDE_GLOBAL.md`, hooks): user must run `darwin-rebuild switch` (or equivalent). `settings.json` is not deployed.

The Rex skill uses `ai dispatch claude` for an independent process. Pass `--agent NAME` only when the user specifies an available role. Use `--session LABEL` to share files and `--branch NAME` to isolate development. Never mirror a native Agent call into a second execution or forward transcripts. Keep the skill free of permission grants and the writable settings file unchanged.

## Codex

Hook scripts under `.codex/hooks/` are deployed by `codex.nix`. Keep them executable in the nix module. `hooks.json` is a writable file at `~/.codex/hooks.json` and must not be added back to `home.file`. The in-repo `.codex/hooks.json` is a reference copy only.

The shared Rex rule also describes explicit development handoffs via `ai dispatch`. Codex, Grok and OpenCode receive the marked section in existing configuration directories. Claude imports the rule and Cursor receives hook context. Keep writable files and user instructions intact.

For multi-client activity hooks see [SketchyBar](sketchybar.md). For title rules shared with Cursor and Grok see [Rex](../../.config/rex/AGENTS.md).
