# Nix and deployment

Use the [root index](../AGENTS.md) for the affected application as well. Paths in the module table are relative to the repository root.

## Install / rebuild commands

Run switches only when the user asks for deployment. For evaluation use `nix flake check ~/.dotfiles/nix --impure`.

```bash
# Clone
git clone git@github.com:uuau99999/.dotfiles.git ~/.dotfiles

# macOS (first time or full system switch)
sudo nix run --extra-experimental-features 'nix-command flakes' \
  nix-darwin -- switch --flake ~/.dotfiles/nix/#dev --impure

# macOS (after first install)
darwin-rebuild switch --flake ~/.dotfiles/nix/#dev --impure

# Linux / WSL
nix run home-manager -- switch --flake ~/.dotfiles/nix/#dev --impure
# or, once home-manager is on PATH:
home-manager switch --flake ~/.dotfiles/nix/#dev --impure

# Optional symlink-only (no packages)
cd ~/.dotfiles && stow .
```

`--impure` is **required**: `env.nix` reads environment variables and `builtins.currentSystem`.

## Repository architecture

```
.dotfiles/
├── nix/
│   ├── flake.nix              # homeConfigurations.dev + darwinConfigurations.dev
│   ├── env.nix                # user / home / platform auto-detect
│   ├── darwin.nix             # system defaults, Homebrew, nix caches
│   ├── home.nix               # shared packages + imports
│   ├── home-darwin.nix        # macOS-only app modules
│   ├── apps/                  # zsh, nvim, tmux, git, claude-code, codex,
│   │                          # herdr, sesh, hammerspoon, spaceman,
│   │                          # sketchybar, fonts, uv/pipx-packages, ...
│   ├── programs/              # custom package wrappers (sketchybar font, OpenMono Nerd, …)
│   ├── assets/app-icons/      # Local SketchyBar base, SVG overrides, compiler and generated TTF
│   └── assets/fonts/          # private fonts (Ioskeley Mono); OpenMono Nerd is fetched, not vendored
├── .local/bin/sessionizer     # Shared Rex and tmux picker
├── .config/                   # Source of truth for app configs
│   ├── nvim/                  # LazyVim
│   ├── tmux/
│   ├── herdr/
│   ├── rex/
│   ├── sesh/
│   ├── sketchybar/
│   ├── spaceman/              # Spaceman template and text input service monitor
│   ├── ghostty/ kitty/ wezterm/ alacritty/
│   ├── yazi/
│   ├── zsh/                   # writable ~/.zshrc template (sources HM file)
│   └── starship.toml
├── .claude/                   # CLAUDE.md, rex-agent skill and hooks via claude-code.nix
│                              # settings.json is a local writable file, not home.file
│   ├── CLAUDE_GLOBAL.md       # → ~/.claude/CLAUDE.md (global agent rules)
│   ├── CLAUDE.md              # Project-local rules for this repo only
│   ├── settings.json          # reference copy; not deployed
│   ├── hooks/
│   └── skills/
├── .codex/                    # Hook scripts deployed via codex.nix;
│                              # hooks.json is a local writable file, not home.file
├── .hammerspoon/
├── docs/                     # rex.md is the user guide, agents/ holds shared application guidance
├── tests/                     # Offline Rex agent regressions
├── AGENTS.md
└── README.md
```

## Nix configuration flow

1. **`env.nix`**
   - User: `SUDO_USER` if set, else `USER`
   - Home: `/Users/<user>` on Darwin, `/home/<user>` on WSL, `/root` otherwise
   - Platform: `builtins.currentSystem`
2. **`flake.nix`**
   - `homeConfigurations.dev` → Linux/WSL
   - `darwinConfigurations.dev` → macOS (darwin.nix + home-manager user modules)
   - Extra flake inputs: `gitu` (`github:altsem/gitu`) → exposed as `gituPackage` in specialArgs
3. **`darwin.nix`** — dock/finder, hide menu bar, Touch ID for sudo, Homebrew casks/brews, substituters (incl. gitu.cachix.org)
4. **`home.nix`** — CLI packages (`eza`, `bat`, `fd`, `ripgrep`, `fnm`, `go`, `uv`, `pipx`, `television`, `gitu`, …) and shared `home.file`
5. **`home-darwin.nix`** — SketchyBar, Hammerspoon, Spaceman, fonts; yabai module present; skhd commented out

### Where configs are managed

| Concern | Module / path |
|---------|----------------|
| Shell | `nix/apps/zsh.nix` → `~/.zshrc.home-manager`; writable `~/.zshrc` sources it (template `.config/zsh/zshrc`) |
| Neovim package + files | `nix/apps/nvim.nix` → `.config/nvim/` |
| Shared session picker | `nix/home.nix` → `~/.local/bin/sessionizer` (executable on both platforms) |
| tmux + helper scripts | `nix/apps/tmux.nix` → `.config/tmux/` |
| Git + delta | `nix/apps/git.nix` (`git lg` graph log alias) |
| gitu (TUI git) | flake input `gitu` → `home.packages` via `gituPackage` |
| Claude Code | `nix/apps/claude-code.nix` → `~/.claude/CLAUDE.md`, `~/.claude/skills/rex-agent/SKILL.md` and hooks. `settings.json` is not a `home.file` |
| Codex hook scripts | `nix/apps/codex.nix` → `~/.codex/hooks/*.py`; `hooks.json` is not a `home.file` |
| herdr | `nix/apps/herdr.nix` → `.config/herdr/` (GitHub plugins stay in `~/.config/herdr/plugins/`, not HM) |
| Rex | `nix/apps/rex.nix` → `.config/rex/init.lua`, `title-rule.md`, the shared SketchyBar module `~/.local/bin/rex_dispatch.py` and executables `~/.local/bin/ai`, `~/.local/bin/rex-title` and `~/.local/bin/rex-worktree` |
| sesh | `nix/apps/sesh.nix` → `.config/sesh/` |
| Hammerspoon | `nix/apps/hammerspoon.nix` → `.hammerspoon/` |
| Spaceman | Homebrew cask `anomaly-spaceman` in `darwin.nix`; `nix/apps/spaceman.nix` seeds writable `~/Library/Application Support/Spaceman/config.toml` from `.config/spaceman/config.toml` |
| CursorUIViewService monitor | Darwin-only user LaunchAgent in `nix/apps/spaceman.nix` runs `.config/spaceman/cursor_ui_monitor.py` with Nix Python. See the desktop guide for checks and idle restart safeguards. |
| SketchyBar | `nix/apps/sketchybar.nix` → `.config/sketchybar/` and `~/Library/Fonts/DotfilesIcons.ttf` from the prebuilt local asset via `nix/programs/sketchybar.nix` |
| Terminals (ghostty/kitty/wezterm) | `home.nix` `home.file` |
| OpenMono Nerd (terminal font) | `nix/programs/openmono-nerd.nix` → `home.packages`; macOS copy to `~/Library/Fonts` in `nix/apps/fonts.nix` |
| Python CLIs | `uv-packages.nix` / `pipx-packages.nix` |

## Editing patterns

### Add a new home-manager app module

1. Create `nix/apps/<name>.nix`
2. Import from `home.nix` (cross-platform) or `home-darwin.nix` (macOS-only)
3. Prefer `home.file."path".source = ../../.config/...` for real files in-repo
4. **Sync docs**: architecture tree + module table in nix/AGENTS.md; layout/highlights in README.md if user-visible

### Change Homebrew packages

Edit `homebrew.casks` / `homebrew.brews` in `darwin.nix`, then update README package notes if the cask/brew is part of the documented stack.

### Change system defaults

Edit `system.defaults` in `darwin.nix`.

### Do **not**

- Commit `.claude/settings.local.json` (gitignored)
- Hand-edit live HM symlinks under `~` for managed files
- Manage `~/.zshrc` via `home.file` / `programs.zsh` output — it must stay a writable regular file that sources `~/.zshrc.home-manager`
- Remove `--impure` from documented commands
- Assume Linux has SketchyBar / Hammerspoon / Spaceman modules applied (they are darwin-only)
- Ship structural/workflow changes without checking AGENTS.md / README.md
