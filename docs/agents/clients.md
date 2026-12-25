# Claude Code and Codex

## Claude Code conventions

| File | Role |
|------|------|
| `.claude/CLAUDE_GLOBAL.md` | Global rules deployed to `~/.claude/CLAUDE.md` |
| `.claude/CLAUDE.md` | Project-local entry point importing the root guide |
| `.claude/settings.json` | Reference copy only. Live file is writable `~/.claude/settings.json` and must not be added back to `home.file` |
| `.claude/hooks/` | permission-guard, post-edit-lint-smart |
| `.claude/skills/` | bash-helper, create-skill, git-commit |

After a deployed `.claude/` change (`CLAUDE_GLOBAL.md`, hooks): user must run `darwin-rebuild switch` (or equivalent). `settings.json` is not deployed.

## Codex

Hook scripts under `.codex/hooks/` are deployed by `codex.nix`. Keep them executable in the nix module. `hooks.json` is a writable file at `~/.codex/hooks.json` and must not be added back to `home.file`. The in-repo `.codex/hooks.json` is a reference copy only.

For multi-client activity hooks see [SketchyBar](sketchybar.md). For title rules shared with Cursor and Grok see [Rex](../../.config/rex/AGENTS.md).
