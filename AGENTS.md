# Dotfiles agent guide

Always respond to the user in Chinese. Write code comments, commits and documentation in English unless the user requests otherwise.

This repository manages macOS dotfiles with nix-darwin and Home Manager. Linux/WSL uses the shared Home Manager modules. GNU Stow is optional.

## Critical rules

- Never run `darwin-rebuild` or `home-manager switch` unless the user requests it. Keep `--impure` in Nix commands. See [deployment and module map](nix/AGENTS.md).
- Edit repository sources. Never hand-edit live Home Manager symlinks. Keep `~/.zshrc`, `~/.claude/settings.json` and `~/.codex/hooks.json` writable. Never commit `.claude/settings.local.json`.
- Set `executable = true` for deployed hooks. Never auto-trust hooks.
- After changes under `.claude/`, `.codex/`, `nix/` or managed `.config/`, remind the user to rebuild for deployed changes. Identify documentation-only edits that need no rebuild.
- Keep the user's existing changes intact. Follow the documentation and verification rules below before finishing or committing.

## Find the relevant instructions

Codex, Cursor, Claude and Grok should read only the linked guides relevant to the change, including tests. Follow the same links when your client does not load nested instructions automatically. For cross-module changes, read each affected guide. Paths below are relative to the repository root.

| Task or path | Guide |
|---|---|
| Install, rebuild, packages, defaults, platform split, `nix/**` | [Nix](nix/AGENTS.md) and the affected app below |
| Rex keys, titles, worktrees, agent launcher, `docs/rex.md`, `tests/test_rex_worktree.py`, `tests/test_rex_launch.py` | [Rex](.config/rex/AGENTS.md) |
| Shared subagent policy, `title-rule.md`, Claude `rex-agent` skill | [Rex](.config/rex/AGENTS.md) and [Clients](docs/agents/clients.md) |
| Dispatch tracking and cleanup, `ai status/wait/result/report/keep/cleanup`, `rex_dispatch.py`, `tests/test_rex_dispatch.py` | [Rex](.config/rex/AGENTS.md) and [SketchyBar](docs/agents/sketchybar.md) |
| Shared `.local/bin/sessionizer`, `tests/test_rex_sessions.py`, tmux and its helpers | [tmux](.config/tmux/AGENTS.md) and [Rex](.config/rex/AGENTS.md) for shared pickers |
| Status bar, media, workspace indicators, agent hooks, `tests/test_rex_agents.py` | [SketchyBar](docs/agents/sketchybar.md) and [Rex](.config/rex/AGENTS.md) for navigation |
| Hammerspoon, Spaceman, window routing | [Desktop](docs/agents/desktop.md) |
| Shell startup and aliases | [Zsh](.config/zsh/AGENTS.md) |
| herdr plugins and popups | [herdr](.config/herdr/AGENTS.md) |
| Editors and file openers | [Neovim](.config/nvim/AGENTS.md) or [Yazi](.config/yazi/AGENTS.md) |
| Terminal configs and fonts | [Terminals](docs/agents/terminals.md) |
| `.claude/`, `.codex/`, client settings and hook deployment | [Clients](docs/agents/clients.md) |

## Documentation sync (mandatory)

Review the diff against [README.md](README.md), this index and affected guides on every change. Update them in the same change.

- For layout, modules and installation, update the README and the [Nix architecture and commands](nix/AGENTS.md). Update this index when routing changes.
- For packages, keybindings, aliases, workspace routing, troubleshooting or deployment changes, update the affected guide and user-facing README sections. Keep breaking deployment constraints visible here.
- Document new hooks, skills and internal behavior in the relevant guide. Include manual steps in the README. Keep the [Rex user guide](docs/rex.md) in sync with changes to shortcuts, dispatch and reviews. Keep [.claude/CLAUDE.md](.claude/CLAUDE.md) project-local and [.claude/CLAUDE_GLOBAL.md](.claude/CLAUDE_GLOBAL.md) global.
- For purely cosmetic edits, lockfiles, assets, comments or planning notes with no workflow impact, explicitly explain any skipped documentation update in the reply. When unsure, update the docs.

## Verification

Use the affected guide's checks. Run `nix flake check ~/.dotfiles/nix --impure` for Nix configuration changes. Check shell syntax, nested Nix quoting and deployed hook paths against local settings when relevant. Run `python3 -B -m unittest discover -s tests` for Rex changes. Report any unverified live behavior.
