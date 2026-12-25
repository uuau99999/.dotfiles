# AGENTS.md

Guidance for AI coding agents working in this repository.

## Overview

This is a **macOS-focused** dotfiles repo managed primarily with **Nix** (nix-darwin + home-manager). Configs live in-repo under `.config/`, `.claude/`, `.codex/`, `.hammerspoon/`, and are deployed as symlinks via `home.file`. GNU Stow remains an optional lightweight alternative.

**Always respond to the user in Chinese** (see `.claude/CLAUDE_GLOBAL.md`). Code comments, commit messages, and these docs stay in English unless the user asks otherwise.

## Critical rules

1. **Never apply `darwin-rebuild` / `home-manager switch` without the user asking** — rebuilds change the live machine.
2. After changing files under `.claude/`, `.codex/`, `nix/`, or managed `.config/*`, remind the user to rebuild for deployment.
3. Hooks deployed via home-manager must set `executable = true` in the nix module.
4. **Documentation must track code** — after any project change, check whether **AGENTS.md** and/or **README.md** need updates before calling the work done. See [Documentation sync (mandatory)](#documentation-sync-mandatory).
5. Prefer editing source files in this repo; do not edit the live `~/.config/...` targets when they are HM-managed symlinks.

## Install / rebuild commands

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
│   └── assets/fonts/          # private fonts (Ioskeley Mono); OpenMono Nerd is fetched, not vendored
├── .config/                   # Source of truth for app configs
│   ├── nvim/                  # LazyVim
│   ├── tmux/
│   ├── herdr/
│   ├── rex/
│   ├── sesh/
│   ├── sketchybar/
│   ├── spaceman/              # Spaceman config.toml template
│   ├── ghostty/ kitty/ wezterm/ alacritty/
│   ├── yazi/
│   ├── zsh/                   # writable ~/.zshrc template (sources HM file)
│   └── starship.toml
├── .claude/                   # CLAUDE.md + hooks deployed via claude-code.nix;
│                              # settings.json is a local writable file, not home.file
│   ├── CLAUDE_GLOBAL.md       # → ~/.claude/CLAUDE.md (global agent rules)
│   ├── CLAUDE.md              # Project-local rules for this repo only
│   ├── settings.json          # reference copy; not deployed
│   ├── hooks/
│   └── skills/
├── .codex/                    # Hook scripts deployed via codex.nix;
│                              # hooks.json is a local writable file, not home.file
├── .hammerspoon/
├── docs/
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
| tmux + helper scripts | `nix/apps/tmux.nix` → `.config/tmux/` |
| Git + delta | `nix/apps/git.nix` (`git lg` graph log alias) |
| gitu (TUI git) | flake input `gitu` → `home.packages` via `gituPackage` |
| Claude Code | `nix/apps/claude-code.nix` → `~/.claude/CLAUDE.md` + hooks; `settings.json` is not a `home.file` |
| Codex hook scripts | `nix/apps/codex.nix` → `~/.codex/hooks/*.py`; `hooks.json` is not a `home.file` |
| herdr | `nix/apps/herdr.nix` → `.config/herdr/` (GitHub plugins stay in `~/.config/herdr/plugins/`, not HM) |
| Rex | `nix/apps/rex.nix` → `.config/rex/init.lua`, `title-rule.md` and executable `~/.local/bin/rex-title` and `~/.local/bin/rex-worktree` |
| sesh | `nix/apps/sesh.nix` → `.config/sesh/` |
| Hammerspoon | `nix/apps/hammerspoon.nix` → `.hammerspoon/` |
| Spaceman | Homebrew cask `anomaly-spaceman` in `darwin.nix`; `nix/apps/spaceman.nix` seeds writable `~/Library/Application Support/Spaceman/config.toml` from `.config/spaceman/config.toml` |
| SketchyBar | `nix/apps/sketchybar.nix` → `.config/sketchybar/` |
| Terminals (ghostty/kitty/wezterm) | `home.nix` `home.file` |
| OpenMono Nerd (terminal font) | `nix/programs/openmono-nerd.nix` → `home.packages`; macOS copy to `~/Library/Fonts` in `nix/apps/fonts.nix` |
| Python CLIs | `uv-packages.nix` / `pipx-packages.nix` |

## App behavior notes for agents

### Terminal font

- Family in Ghostty, Kitty, WezTerm, and Alacritty: **OpenMono Nerd** (`OpenMono Nerd`). Regular OpenMono is the editor face (some symbols are two cells wide) and is not what these configs select.
- Pin: GitHub release **v1.001** TTF zip, SIL OFL 1.1, fetched by `nix/programs/openmono-nerd.nix`. Do not vendor the binaries under `nix/assets/fonts/`.
- Shipped styles: Regular, Bold, Italic, Bold Italic. Ghostty `font-style` is Regular — there is no Medium cut.
- Linux: `home.packages` plus `fonts.fontconfig.enable` (`share/fonts`). macOS: `fonts.nix` activation copies the four TTFs to `~/Library/Fonts` so Core Text apps see them. That module is darwin-only (`home-darwin.nix`).
- Alacritty's config in-repo sets the same family. It is not a `home.file` (Ghostty, Kitty, and WezTerm are).
- Private Ioskeley Mono files under `nix/assets/fonts/` are still copied on macOS. They are no longer the Ghostty face.

### tmux

- Prefix: **`C-q`**
- Theme: Tokyo Night (TPM) + Catppuccin status modules (Catppuccin tree is Nix-vendored under `~/.config/tmux/plugins/`)
- Plugins via TPM: tpm, tokyo-night-tmux, tmux-floax, tmux-cpu, tmux-nerd-font-window-name
- Session picker: `prefix + f` → `tv sesh` popup; `prefix + l` → last sesh
- Helper scripts: `tmux-sessionizer`, `tmux-fzf`, `tmux-clear`, `tmux-cht.sh`, `tmux-tldr`, `tmux-lastsession`, `tmux-preview`
- `tmux-sessionizer` is dual-mode: default is tmux (zsh alias `p`, `tmux-fzf` fallback). `--rex` or a Rex terminal (`REX_BLOCK`) uses Rex sessions instead: repo basename as the label, plain shell on create, then `rex -C <client> do session.select`. Remote Control must be on. Repository discovery walks the `~/.tmux-repo` roots at depth 0-2 with bash globs, pruning nested repos, without forking `test` per directory. `--session-id` from Lua skips the `rex whoami` lookup.
- Shell aliases: `p` / `f` / `x` wrap sessionizer / fzf / clear

### Rex

- Config lives in `.config/rex/init.lua`, deployed as a **read-only** symlink. Edit in-repo, then rebuild.
- The current agent proposes titles using `.config/rex/title-rule.md`. Home Manager merges a marked section into regular Codex/Grok AGENTS files after linking, skipping symlinks. Claude imports the rule and Cursor receives it via `sessionStart` and `beforeSubmitPrompt` in Rex. Resumed chats skip startup. Keep the submit reminder independent of SketchyBar availability and never override other hook decisions. Never send transcripts to another model. Keep `rex-title` scoped to REX_BLOCK and its focused window, never the project session. Change only default or previously managed labels. Ownership hashes live under `~/Library/Caches/sketchybar-rex/title-*`. SketchyBar re-reads block labels on notification and during scans. Mirror Cursor terminal titles asynchronously via `rex-title --cursor-pid` only for the matching title owner. Native mirrors may replace only defaults or prior mirrors. Keep terminal titles as the fallback.
- Prefix: **`C-q`**. `prefix+f` uses `tmux-sessionizer --rex-sessions` to pick an existing session by ID with fzf. `prefix+p` runs `tmux-sessionizer --rex` for Git repositories. Resolve the Rex executable before launching fzf and pass its quoted path to the preview shell, which can reset PATH. Each window reuses its own floating layer (`session-picker` or `sessionizer`): a picker is only found in `view.active_window_id`, so pressing the binding in another tab/window creates or restores that window's picker instead of jumping back to where another picker was opened. The picker runs with `--persistent`: after a pick or Esc the picker minimizes itself, writes `idle:<version>` to `~/.cache/rex-picker/<block>.idle`, and waits on its tty; the next press restores and focuses the layer and sends a `block.event` paste `x\n`, while a still-running picker is only focused. `~/.config/tmux/tmux-sessionizer.version` (sha256 built by `nix/apps/tmux.nix`) makes a stale idle layer close and start fresh after a rebuild. `cmd+k` retains the native picker.
- `prefix+w` runs `open_branch_worktree` from the invoking terminal's reported cwd (foreground cwd fallback). Use Rex's native picker, `session.create` and queued `session.select`. Deploy `.config/rex/rex-worktree` via `nix/apps/rex.nix`. List local and remote-tracking refs without fetching. Create only one directory level under the primary checkout's `.worktrees/`. Replace every branch slash with `~` only in the directory name. Keep slashes in Git refs and Rex labels. Reuse existing checkouts, never force or reset. Ignore only generated paths in local Git info/exclude. Label sessions `<project basename>-<branch>` and match the cached session ID for that path plus the label, never the label alone. Exercise with temporary repositories in `tests/test_rex_worktree.py`.
- `prefix+a` opens a dedicated per-window `agent-overview` layer via `tmux-sessionizer --rex-overview`. Use two-line fzf records with full hidden block IDs. Hide idle and completed rows after 30 minutes only in this view. Ctrl-R refreshes without losing the query. Keep public hook excerpts in memory through completion, clearing them on new work, removal or owner change. Never capture terminal contents.
- Agent jumps use `prefix+shift+a` (reverse through all panes) and `prefix+d` (newest unopened completion). Preserve priority order across consecutive jumps despite read acknowledgements. Refresh on membership changes or external focus changes. Pass the original focused block to the listener and skip it. `prefix+j` reuses the per-window persistent picker via `tmux-sessionizer --rex-tasks`. Keep the task list and public previews in memory via the user-only `tasks.sock` in the listener cache. Preserve full block IDs and record cross-session jumps in picker-pair. Resolve the window and macOS client from one live session inspection. Activate Rex only for dashboard clicks. Skip redundant block focus when the selected window already focuses the target. Only acknowledge completions after successful focus. Keep unopened items independent of the three recent rows.
- Run full Rex scans off the event loop with bounded concurrency. Inspect only affected blocks when IDs are available. Merge on the listener thread, discarding stale results for changed or removed blocks. Preserve newer titles and early hooks. Run `python3 -B -m unittest discover -s tests` after changes.
- Animation is app-wide (`client.setting.interface.animation.style` with `value=off`). `rex.set` is resume-rule settings only, and `session.new_layer` has no animation option. The app setting is Settings > Interface > Animation > Animation style; macOS Reduce Motion also forces animations off.
- `prefix+f/p` record destination and source IDs in writable `~/.config/rex/picker-pair` after a successful switch. Keep those two IDs first, followed by older live IDs in most recently used order. `prefix+f` uses fzf’s default bottom prompt and lists recent sessions first from the bottom, then unvisited sessions in Rex order, with the current session last. `prefix+l` toggles the first two IDs when both sessions exist, otherwise uses `focus_history.reverse` excluding the current session.
- Session names use the repo `basename` with no `tr . _`. New sessions start a plain shell in the selected directory.
- `pick_git_session` remains in `init.lua` unbound, for rollback to Rex's native palette.
- Switching the visible session from the script requires Remote Control in Rex Settings > General.

### herdr

- Config + scripts live in `.config/herdr/`
- Deployed as **read-only** symlinks — herdr cannot write `config.toml` at runtime
- Aliases: `an`/`ap` cycle agent panes; `tn`/`tp` cycle tabs
- `herdr-cycle-agent.sh`: if any other agent is `blocked` (needs input/approval), jump to the nearest one in direction; otherwise normal next/prev. Current focus is excluded so a sole blocked agent does not trap the cycle. No local seen file — herdr’s own status model covers that.
- Workspace fzf/clear previews use `herdr pane read --source visible` on a representative pane
- Plugin: [herdr-auto-title](https://github.com/kryptamine/herdr-auto-title) (`herdr.auto-title`), pinned with `herdr plugin install kryptamine/herdr-auto-title --ref v0.8.0 --yes`. Checkout lives under `~/.config/herdr/plugins/` (herdr-managed, not `home.file`)
- Auto Title needs Herdr **0.8.2+**. After a Homebrew herdr upgrade, the old server keeps running until `herdr server stop`; plugins and `plugin_action` keybindings start on the next server. Restart the plugin in-place with `prefix+a` or `herdr plugin action invoke herdr.auto-title.restart` (not `prefix+R`, which is `reload_config`)
- Plugin: [herdr-floax](https://github.com/Tyru5/herdr-floax) (`herdr-floax`), pinned with `herdr plugin install Tyru5/herdr-floax --ref d6b283110c2e455fb3782595549895a840585e2b --yes`. Cargo build needs **rustc 1.88+** (`rustup update stable`) and Apple `clang` on this machine (`CC=/usr/bin/clang`), because Nix `gcc` fails with `library not found for -liconv`. Toggle with `prefix+m` (`herdr-floax.toggle`); plugin default `prefix+f` is already herdr-fzf. Do not run `install-keybinding.sh` against the HM-managed `config.toml`. Optional size/hint: `~/.config/herdr/plugins/config/herdr-floax/floax.conf`. Session persistence uses `tmux -L herdr-floax` when dtach/abduco are absent
- Plugin: [terminal-browser](https://github.com/zenbu-labs/terminal-browser) (`zenbu-labs.terminal-browser`), pinned with `herdr plugin install zenbu-labs/terminal-browser/herdr-plugin --ref v0.9.0 --yes`. Plugin build runs the official installer into `~/.local/share/terminal-browser` + `~/.local/bin` (already on zsh PATH). Open a right split with `prefix+u` (`zenbu-labs.terminal-browser.open-split`). Needs Herdr **0.8.2+** and a Kitty-graphics terminal (Ghostty). Browser quit is `ctrl+q`, same as the herdr prefix — send it twice or use `ctrl+c` if prefix mode eats the first. Run `terminal-browser setup` if trackpad/input capture was skipped
- Yazi: `prefix+y` runs `herdr-yazi` in a 90%×90% popup. Yazi lives in a private tmux server (`tmux -L herdr-yazi`, config `herdr-yazi.tmux.conf`, prefix `C-q`). The popup consumes every key, so the same chord inside the popup is a tmux `detach-client`: the popup closes and Yazi, including nvim opened from it, keeps running. The next `prefix+y` attaches to that session. `q` in Yazi still quits Yazi and the session ends; the following `prefix+y` starts in `HERDR_ACTIVE_PANE_CWD`. Press the prefix twice to send `ctrl+q` into Yazi or nvim. Shell `yy` (cd-on-exit inside the current shell) is unchanged
- Neovim: `prefix+n` runs `herdr-nvim` in a 100%×100% popup. One session per focused workspace on a private tmux server (`tmux -L herdr-nvim`, config `herdr-nvim.tmux.conf`, prefix `C-q`). The workspace id comes from `herdr workspace list` (`focused == true`), not `HERDR_WORKSPACE_ID`. The popup consumes every key, so the same chord inside the popup is a tmux `detach-client`. The next `prefix+n` in that workspace attaches; another workspace gets its own Neovim. `:qa` ends only that session, and the next launch starts in `HERDR_ACTIVE_PANE_CWD`. A workspace Herdr no longer lists has its session killed on the next launch. Press the prefix twice to send `ctrl+q` into Neovim. Herdr always draws a 1-cell popup border; `theme.custom.panel_bg = "reset"` makes that frame use the terminal background so it matches transparent Neovim (Ghostty opacity 0.6). Shell alias `v` is unchanged
- Claude/Codex/Grok integrations are already installed; Auto Title uses those transcripts when present
- Edit in-repo, then rebuild

### Yazi

- Enter on `*.md` / `*.markdown` (or `text/markdown`) runs `mdd` in the foreground. The open-with menu still includes `nvim`.
- Other text files keep the `edit` opener (`nvim`).

### Neovim (LazyVim)

- Source: `.config/nvim/`
- Deployed: `init.lua`, `lua/`, `defaults/`, `stylua.toml`
- `lazy-lock.json` / `lazyvim.json` linked from shell init if missing (not HM-managed, so Lazy can update locks)
- Vue/TS-oriented plugins; avante, harpoon, yazi, neogit, etc. under `lua/plugins/`

### Hammerspoon

- Keep `.hammerspoon/` intact. Spaceman does not replace these bindings.
- `alt+A` Cursor, `alt+B` Brave, `alt+C` Chrome, `alt+I`/`alt+R` Rex, `alt+W` WeCom, `alt+S` Spotify, `alt+Q` QQMusic, `alt+Y` YouTube Music, `alt+N` Notes, `alt+Z` Telegram, `alt+D` WeChat DevTools, `alt+E` Simulator
- Auto input method switching (`input-source.lua`); `ctrl+cmd+.` shows focused app path / name / IME
- Auto-resize on app launch via Raycast `alt+m` is currently disabled (`autoResizeOnLaunch = false` in `init.lua`) because a window manager can place windows and it added switching lag
- Do not enable Spaceman named workspaces `A`–`Z`: those register `Option+letter` and would steal the Hammerspoon launchers

### Spaceman

- macOS tiling WM from [anomalyco/spaceman](https://github.com/anomalyco/spaceman). Apple silicon, macOS 14+. Not in nixpkgs; installed as Homebrew cask `anomaly-spaceman` (never bare `spaceman`, which is a different Spaces utility)
- `writableSpacemanConfig` runs after `linkGeneration` removes the legacy symlink. It seeds `~/Library/Application Support/Spaceman/config.toml` from `.config/spaceman/config.toml` only when absent. Keep the live file writable for Settings and CLI rules. Never manage it via `home.file`. Template changes only affect fresh installs.
- After rebuild: grant Accessibility, then `open /Applications/Spaceman.app`. Confirm bundle id `anomaly.spaceman`
- Do not run Spaceman together with AeroSpace, yabai, or another tiling WM. Keep the yabai brew disabled; yabai config files may still be deployed
- Named workspaces `A`–`Z` stay off so Hammerspoon `alt+letter` launchers keep working
- Spaceman uses explicit bindings only (`defaults = false`). Plain `alt+letter` chords are omitted because Rex and herdr use them. Directional focus is `alt+ctrl+h/j/k/l`. `alt+shift+h/j/k/l` still move tiles
- Layout shortcuts: `alt+ctrl+f` fullscreen layout, `alt+ctrl+shift+f` float/retile
- Explicit numbered workspace shortcuts remain `alt+1`…`alt+0` / `alt+shift+1`…`alt+shift+0`; `alt+tab` is back-and-forth
- Spotify and QQ Music float via `[[rules]]`. Keep workspaces 1–10 assigned to `main` with `per_display_workspaces = false`. Update both the template and existing writable config when changing routing
- SketchyBar uses `display=main`. Keep the left items in order: Apple, Spaceman, front app. Right items lay out from the right edge in insertion order; source media between memory and Rex so the cover and song sit just right of the agent capsule (add `media.cover` before `media.name` to keep title-then-cover order). Use `media.name` padding_left=8 and `media.cover` padding_right=13 so the widget keeps clear gaps from the capsule and memory; keep `mem` at a fixed width of 72 so its percentage updates do not shift the media and Rex items. `plugins/spaceman.py` polls `spaceman ctl debug` once per second and on events, supplements live windows with bound slots and floating entries from Spaceman’s `workspace-state.json` (0.3.11 omits parked tiles from debug), selects the main display by ID, and caches state in `~/Library/Caches/sketchybar-spaceman`. Use ordinary items, independent of macOS Spaces. Verify with `sketchybar --query spaceman.1` and `spaceman workspaces list`
- `items/rex.sh` adds the Rex capsule beside the media widget and memory usage. `plugins/rex_agents.py` reads the bundled Rex CLI with `--autostart=false`, subscribes to `events --all --json` and reconciles `program_status` every minute. Prefer explicit pane labels. Read terminal titles via `block call title` and `title_changed`, with the status title as fallback. Use the rotating block ID for the capsule title and click target, falling back to the session name and reserving space for the status before truncating. Keep the title alongside the latest public assistant excerpt until Rex ends the task. Never replace it with a generic tool label. Bound transcript reads to the current session tail and stop at turn boundaries. Skip user, reasoning and tool records. Keep `ACTIVE_WIDTH` fixed at 420 during active rotation and use compact completion and idle layouts. Prioritize new blocked panes and rotate the waiting subset every three seconds. Keep working panes accessible via ten-second manual scroll selection. Pause automatic cycling on hover. Remove completed panes immediately from the capsule. Show a separate three-second completion notice when the last active agent reports `done` or `idle`. Cancel it on new activity. Load `items/memory.sh` and leave the CPU helper, CPU widgets and weather disabled. Keep `ACCENTS` in sync with `APPS` and the idle slots in `items/rex.sh`. The `rex.summary` bracket groups idle counts by agent in reverse SketchyBar insertion order. On hover use the Rex app’s current session and its active window’s focused block to mark the selected row. Use `LOGOS` with a full-name fallback in `rex.row.N`. Pair `rex.title.N` and `rex.message.N` with their header for hover and clicks. Keep idle rows collapsed by default. Check popup item registration on `rex.summary` before enabling the expanded dashboard. Count sessions by ID and render compact idle panes below the fold. Discard a pane’s previous completion and toast count on new work, blocked state, owner change or removal. Use the same filtered records for completion rows and click targets. Retry empty bar queries during reload without discarding Rex state. Keep the recent rows in fixed columns with titles in icon and right-aligned monospaced durations in label. Keep the latest completion per block ID in memory, newest first, with titles and elapsed times for up to three distinct panes. Bind each click script to the full block ID, keep row order stable while hovering, and select the current session and window with the macOS client before focusing the pane. Keep the static logo in the app-font icon and the spinner and digits together in the monospaced OpenMono Nerd label to prevent layout jitter. Choose black or white by capsule background contrast. Swap opposite foregrounds and their backgrounds together. Place `rex.duration` before `rex.agents` on the right for a separate right-aligned completion timer. Keep the dark summary bracket visible from completion through idle. Reveal idle counts from zero width in sync with the main item. Animate only changed widths and colors. Spinner ticks must leave transitions alone. Host the Rex popup on the `rex.summary` bracket with `popup.align=center` so it centers over the full capsule in active, completion and idle states; `rex_agents.py` toggles `popup.drawing` on `rex.summary`, while its serve loop reads `script` from `rex.agents` and popup `items` from `rex.summary`. Keep one listener per user via the lock in `~/Library/Caches/sketchybar-rex`. Only count recognized agent apps, never capture terminal text. Verify `rex.agents`, `rex.summary` and `rex.row.0` with `sketchybar --query`.
- Darwin-only `nix/apps/sketchybar.nix` deploys `plugins/rex_activity.py` as executable `~/.local/bin/rex-activity`. After `linkGeneration`, run its idempotent `--install` via Home Manager to merge local Codex, Claude, Grok and Cursor hooks and register the OpenCode TUI plugin. Use only public assistant text for Cursor and public response events for OpenCode excerpts. Cursor and Grok submit hooks send lifecycle metadata only. Without native status, match Rex foreground processes and ancestors by executable or private runtime path, never generic agent/node names. Track working and completion by process and hook session, clear on exit. Preserve the Cursor fallback public excerpt across stop for the completion notice and popup. Clear it on the next prompt. Never subscribe to thought events. Grok may import other clients’ hooks, so suppress duplicate reporting. OpenCode v2 loads the `rex_opencode` directory from `cli.json`, while v1 uses `tui.js` in existing TUI settings. Filter by the selected TUI session to support shared servers. Preserve unrelated settings and skip symlinks. Never auto-trust hooks. Route activity by `REX_BLOCK` and app, match session and tool IDs for cleanup, and prefer native Rex state and completion whenever available. Keep excerpts in memory and never forward raw hook payloads. Ignore Cursor subagent hooks and reject mismatched CLI PIDs even when REX_BLOCK matches. For legacy packets and cache recovery check store.db ownership with lsof without reading its contents. Reconcile missed stops only from a matching main transcript ending in a fresh `turn_ended` record. Cursor tool hooks also extract public assistant text from the matching agent-transcripts JSONL tail. Stop at the latest user record and preserve lifecycle events if no excerpt is available. Cache only running Cursor block IDs, PIDs, session IDs and start times in cursor-running.json. Restore on exact block and PID match.
- `media.play` polls `media-control get` once per second. Use the `playing` boolean for the action icon. Use item-local mouse enter/exit events only. Center the popup on title entry and right-align it on cover entry. Preserve its anchor while crossing to the buttons. Playback and track changes must not open it. `media.sh` records the last active playback timestamp in `~/Library/Caches/sketchybar-media/last_played` and hides `media.name` and `media.cover` after 300 seconds without playback; the 3-second timer restores them when playback resumes.
- SketchyBar metadata polling depends on Homebrew `nowplaying-cli` in `nix/darwin.nix`. Version 2.1.0 works on macOS 26.5.1. Version 1.2.1 returned null during playback.
- Validate: `spaceman config-check "$HOME/Library/Application Support/Spaceman/config.toml"`

### Shell aliases (from `zsh.nix`)

```bash
v / vt     # nvim / nvim $(tv files)
ll         # eza long listing
yy         # yazi with cd-on-exit
c / ct     # bat / bat $(tv files)
t          # television
b / d / i  # npm run build / nr dev / ni
tma        # tmux attach
gup        # git pull --rebase
git lg     # colorful graph log (all branches)
up / down  # docker compose
s          # serie
an ap tn tp  # herdr navigation
```

### zsh

- home-manager writes **`~/.zshrc.home-manager`** (read-only store symlink), not `~/.zshrc`.
- **`~/.zshrc` is a regular writable file** so CLI installers can append to it. It sources `~/.zshrc.home-manager`.
- Suffix aliases: typing `file.md` or `file.markdown` runs `mdd`. `.env` / `.html` / `.css` / `.toml` still open with `bat`.
- Template: `.config/zsh/zshrc` (deployed to `~/.config/zsh/zshrc` as a copyable reference).
- First activation: if `~/.zshrc` is missing (or still an HM symlink), bootstrap it and prepend the source line. Existing `~/.zshrc.local` is copied in when present.
- Machine-local customizations belong in `~/.zshrc`. Do not re-manage `~/.zshrc` via `home.file`. The old `~/.zshrc.local` path is no longer sourced by Nix.
- Startup: nix-darwin sets `programs.zsh.enableGlobalCompInit = false` and `promptInit = "autoload -U promptinit && promptinit && setopt prompt_sp"` so `/etc/zshrc` skips compinit and the suse prompt theme; oh-my-zsh runs compinit and starship sets PROMPT. `.zshenv` sets `ZSH_DISABLE_COMPFIX=true` (skips compaudit over trusted Nix fpath entries) and only runs `fnm env` for non-interactive shells, since interactive shells get `--use-on-cd` from `~/.zshrc.home-manager`. `~/.zshrc` derives `DOCKER_HOST` from `${TMPDIR%/}/podman/podman-machine-default-api.sock` instead of spawning `podman machine inspect` each shell. Do not reintroduce duplicate compinit, prompt suse, fnm env duplication, or per-shell podman inspection.

### Claude Code conventions

| File | Role |
|------|------|
| `.claude/CLAUDE_GLOBAL.md` | Global rules deployed to `~/.claude/CLAUDE.md` |
| `.claude/CLAUDE.md` | **This repo only** — project structure notes |
| `.claude/settings.json` | Reference copy only. Live file is writable `~/.claude/settings.json` and must not be added back to `home.file` |
| `.claude/hooks/` | permission-guard, post-edit-lint-smart |
| `.claude/skills/` | bash-helper, create-skill, git-commit |

After a deployed `.claude/` change (`CLAUDE_GLOBAL.md`, hooks): user must run `darwin-rebuild switch` (or equivalent). `settings.json` is not deployed.

### Codex

Hook scripts under `.codex/hooks/` are deployed by `codex.nix`. Keep them executable in the nix module. `hooks.json` is a writable file at `~/.codex/hooks.json` and must not be added back to `home.file`. The in-repo `.codex/hooks.json` is a reference copy only.

## Documentation sync (mandatory)

Docs lagging behind code is a recurring failure mode in this repo. **Treat documentation as part of the change, not a follow-up.**

### Process (every PR / every multi-file edit)

1. Finish the code/config change.
2. Re-read the diff mentally against **AGENTS.md** and **README.md**.
3. Update whichever docs are affected (often both when structure or install flow changes).
4. Only then mark the task complete or commit.
5. If you deliberately skip a doc update (pure typo, comment-only, lockfile-only), state that explicitly in the reply to the user.

### When docs **must** be updated

Update **AGENTS.md** and/or **README.md** if the change does any of the following:

| Change type | Typical doc target |
|-------------|--------------------|
| New/removed directory or top-level layout | Both (architecture tree) |
| New/removed `nix/apps/*` module or import path | Both (module table / layout) |
| Install, rebuild, or `stow` commands change | Both (install sections) |
| Homebrew casks/brews, packages, or platform split (darwin vs linux) | README highlights + AGENTS module notes |
| Keybindings, aliases, workspace routing, prefixes | README cheat sheet + AGENTS app notes |
| Claude / Codex / herdr / sesh / tmux behavior or deploy path | AGENTS app notes; README if user-facing |
| New troubleshooting mode or breaking deploy constraint | README troubleshooting + AGENTS critical rules |
| New skill/hook that agents should know about | AGENTS (and README only if users run it manually) |

### When docs can usually stay unchanged

- Pure content tweaks inside an existing config that do not change public behavior (e.g. theme color, one-off plugin option)
- `lazy-lock.json` / font asset binary updates with no workflow change
- Comment-only or formatting-only edits
- `docs/` plan notes that are not the live install path

When unsure: **update the docs**. Outdated docs cost more than a short extra edit.

### Ownership split

| File | Audience | Keep accurate for |
|------|----------|-------------------|
| **README.md** | Humans | Install, rebuild, layout overview, keybindings, troubleshooting |
| **AGENTS.md** | AI agents | Critical rules, module map, edit patterns, deploy constraints, verification |
| **`.claude/CLAUDE.md`** | Claude in this repo | Project-local structure notes if agent conventions change |
| **`.claude/CLAUDE_GLOBAL.md`** | Claude globally | Only if global workflow rules change (deployed via HM) |

Do not leave AGENTS.md describing modules or paths that no longer exist. Do not leave README install commands that would fail on a clean machine.

## Editing patterns

### Add a new home-manager app module

1. Create `nix/apps/<name>.nix`
2. Import from `home.nix` (cross-platform) or `home-darwin.nix` (macOS-only)
3. Prefer `home.file."path".source = ../../.config/...` for real files in-repo
4. **Sync docs**: architecture tree + module table in AGENTS.md; layout/highlights in README.md if user-visible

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

## Verification checklist

When changing configs:

1. Nix evaluates: `nix flake check ~/.dotfiles/nix --impure` (if applicable) or dry-run rebuild when the user requests it
2. Shell syntax: careful with nested quotes in `zsh.nix` `initContent` / `envExtra`
3. tmux: config reloads with `prefix + r`
4. Hammerspoon: reloads on `.lua` save via pathwatcher
5. Hooks: confirm `executable = true` and that paths match `settings.json` / `hooks.json`
6. **Docs**: re-check AGENTS.md and README.md against the change (see [Documentation sync](#documentation-sync-mandatory)); update or explicitly skip with reason

## Related docs

- [README.md](./README.md) — human-oriented install & overview
- [.claude/CLAUDE.md](./.claude/CLAUDE.md) — project-local Claude instructions
- [.claude/CLAUDE_GLOBAL.md](./.claude/CLAUDE_GLOBAL.md) — global agent language/workflow rules
- [docs/](./docs/) — migration plans and superpowers notes
