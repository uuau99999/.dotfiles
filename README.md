# Hoyup .dotfiles

macOS-focused development environment managed with **Nix** ([nix-darwin](https://github.com/LnL7/nix-darwin) + [home-manager](https://github.com/nix-community/home-manager)). Optional [GNU Stow](https://www.gnu.org/software/stow/) for lightweight symlink-only installs.

## Highlights

| Area | Stack |
|------|--------|
| Package / system | Nix flakes, nix-darwin, home-manager, Homebrew (casks/brews) |
| Shell | zsh + oh-my-zsh, fzf, zoxide, starship, carapace, television |
| Editor | Neovim (LazyVim), lazygit, [gitu](https://github.com/altsem/gitu), delta |
| Terminal | Ghostty (primary), Kitty, WezTerm, Alacritty — [OpenMono Nerd](https://openmono.com) |
| Multiplexer | tmux (prefix `C-q`) + [sesh](https://github.com/joshmedeski/sesh) / [herdr](https://herdr.dev) |
| Window mgmt | Spaceman + SketchyBar + Hammerspoon |
| AI tooling | Claude Code & Codex configs/hooks via home-manager |

## Requirements

- macOS (primary) or Linux/WSL (home-manager only)
- [Nix](https://nixos.org/download/) with flakes enabled
- Git
- (Optional) [GNU Stow](https://www.gnu.org/software/stow/) for non-Nix symlink installs
- (macOS) Homebrew is managed by nix-darwin once the flake is applied

## Quick start

### 1. Clone

```bash
git clone git@github.com:uuau99999/.dotfiles.git ~/.dotfiles
cd ~/.dotfiles
```

### 2. Apply Nix environment

`env.nix` auto-detects `USER` / `HOME` / platform. **Always pass `--impure`.**

**macOS (nix-darwin + home-manager):**

```bash
sudo nix run --extra-experimental-features 'nix-command flakes' \
  nix-darwin -- switch --flake ~/.dotfiles/nix/#dev --impure
```

After the first successful switch you can use:

```bash
darwin-rebuild switch --flake ~/.dotfiles/nix/#dev --impure
```

**Linux / WSL (home-manager only):**

```bash
nix run home-manager -- switch --flake ~/.dotfiles/nix/#dev --impure
```

### 3. Optional: Stow-only configs

If you only want config file symlinks without Nix packages:

```bash
cd ~/.dotfiles
stow .
```

Most day-to-day configs are already deployed by home-manager (`home.file`); Stow is mainly a fallback.

### 4. tmux plugins

TPM and the Catppuccin theme are vendored via Nix. Remaining TPM plugins install on first run:

```bash
# Enter tmux, then:
# prefix + I   install plugins
# prefix + r   reload config
```

## Daily rebuild workflow

After editing anything under `nix/`, `.config/`, `.claude/`, `.codex/`, or `.hammerspoon/`:

```bash
# macOS
darwin-rebuild switch --flake ~/.dotfiles/nix/#dev --impure

# Linux/WSL
home-manager switch --flake ~/.dotfiles/nix/#dev --impure
```

## Repository layout

```
.dotfiles/
├── nix/                         # Flake entrypoint
│   ├── flake.nix                # homeConfigurations.dev + darwinConfigurations.dev
│   ├── env.nix                  # Auto-detect user / home / platform
│   ├── darwin.nix               # macOS system defaults + Homebrew
│   ├── home.nix                 # Shared packages & home.file
│   ├── home-darwin.nix          # macOS-only home modules
│   ├── apps/                    # Per-app home-manager modules
│   ├── programs/                # Custom derivations (hammerspoon, sketchybar, openmono-nerd)
│   └── assets/fonts/            # Private fonts copied to ~/Library/Fonts (Ioskeley Mono)
├── .config/
│   ├── nvim/                    # LazyVim config
│   ├── tmux/                    # tmux.conf + helper scripts
│   ├── herdr/                   # herdr config + workspace helpers
│   ├── rex/                     # Rex config, worktree and title helpers, agent rule
│   ├── sesh/                    # sesh session picker
│   ├── sketchybar/              # Status bar items/plugins/helper
│   ├── spaceman/                # Spaceman config.toml template
│   ├── ghostty/ kitty/ wezterm/ alacritty/
│   ├── yazi/                    # File manager
│   ├── zsh/                     # Writable ~/.zshrc template (sources HM file)
│   └── starship.toml
├── .claude/                     # Claude Code (CLAUDE.md, rex-agent skill and hooks via HM, settings.json stays local)
│   ├── CLAUDE_GLOBAL.md         # → ~/.claude/CLAUDE.md
│   ├── CLAUDE.md                # Project-local instructions for this repo
│   ├── settings.json            # reference copy; not linked
│   ├── hooks/
│   └── skills/
├── .codex/                      # Codex hook scripts (hooks.json stays local)
├── .hammerspoon/                # App hotkeys + input method switching
├── docs/                        # Plans, migration notes and shared guides in agents/
├── tests/                       # Rex agent regression tests
├── AGENTS.md                    # Global repository rules and module guide index
└── README.md
```

## Key bindings (cheat sheet)

### Spaceman

Install is the Homebrew cask `anomaly-spaceman` (nix-darwin). Do **not** `brew install --cask spaceman` — that is a different Spaces menu-bar app. Home Manager copies `.config/spaceman/config.toml` to `~/Library/Application Support/Spaceman/config.toml` when the file is missing. Edit the writable copy in Settings or with the CLI. Rebuilds preserve local rules. To share changes, copy them back to the template manually. After `darwin-rebuild switch`, grant Accessibility and run `open /Applications/Spaceman.app`. Pause any other tiling WM first.

Spaceman uses explicit bindings only (`defaults = false`). Named workspaces `A`–`Z` are left disabled so Hammerspoon `alt+letter` app launchers keep working. `alt+h/j/k/l` stay free for Rex panes/tabs and herdr tabs/agents.

| Keys | Action |
|------|--------|
| `alt+1` … `alt+9`, `alt+0` | Switch to workspace 1 … 10 |
| `alt+shift+1` … `alt+shift+0` | Move focused window to workspace 1 … 10 |
| `alt+tab` | Focus the previously focused workspace |
| `alt+ctrl+h/j/k/l` | Focus tile left/down/up/right |
| `alt+shift+h/j/k/l` | Move or nest the focused tile |
| `alt+ctrl+f` / `alt+shift+f` | Toggle workspace Fullscreen Layout |
| `alt+ctrl+shift+f` / `alt+shift+space` | Float or retile the focused window |
| `alt+/` | Flip the root split axis |
| `alt+-` / `alt+=` | Shrink or grow the focused tile |

### SketchyBar workspaces

SketchyBar runs on the main display. The song and cover appear on the right, just right of the Rex agent capsule and left of the memory percentage. Each numbered item shows one icon per tiled or floating window. The current workspace stays highlighted even when empty. Click a number to switch. The label `0` selects workspace 10. Rex, Grok Bot, Grok Build and Codex have distinct icons. SketchyBar uses the repository's **Dotfiles Icons** font. Darwin installs the checked-in TTF without fetching a font or running a compiler.

#### Update an app icon

1. Add a monochrome SVG to `nix/assets/app-icons/svg/`, for example `my_app.svg`. Use a viewBox and closed, filled paths with transforms and strokes converted to outlines. An existing token filename replaces that icon.
2. Map the macOS app bundle name without `.app` to `:my_app:` in `.config/sketchybar/plugins/icon_map.sh`. For Rex agents also update `LOGOS` in `plugins/rex_agents.py`.
3. Run these from the repository root. The first run may download the pinned Python dependencies. Subsequent runs can use `uv run --offline`.

```bash
uv run nix/assets/app-icons/build.py
uv run nix/assets/app-icons/build.py --check
bash .config/sketchybar/plugins/icon_map.sh 'My App'
```

Keep the SVG, mapping and generated TTF together in Git. Rebuild macOS and run `sketchybar --reload "$HOME/.config/sketchybar/sketchybarrc"` for persistent deployment. Restart the Rex listener as described below after changing its code. For a temporary local preview before rebuilding, run the following. The original font can coexist with the new family.

```bash
install -m 644 nix/assets/app-icons/DotfilesIcons.ttf "$HOME/Library/Fonts/DotfilesIcons.ttf"
sketchybar --reload "$PWD/.config/sketchybar/sketchybarrc"
```

Hover over the song to center the controls below its title, or enter from the cover to align them to the title’s right edge. The controls stay in place while moving to a button and close when the pointer leaves. The button shows the next action. Homebrew supplies `media-control` for playback state and `nowplaying-cli` for metadata. After five minutes without active playback the song and cover hide, and they return when playback resumes.

Spaceman assigns all ten workspaces to `main` with `per_display_workspaces = false`. Existing writable configs need a one-time update for this routing. Run `spaceman config set per_display_workspaces false` followed by `for i in {1..10}; do spaceman workspaces assign "$i" main; done` in zsh. Check with `spaceman workspaces list`. After rebuilding, run `sketchybar --reload`.

### Rex agent activity

The right side shows the Rex capsule next to the media widget and memory usage. Click the memory percentage to open Activity Monitor. CPU and weather widgets are disabled. Working agents use distinct colors in the capsule and popup (Codex white, Claude orange, Gemini blue, Cursor silver, Copilot purple, OpenCode mint, Grok cyan, Pi pink). The capsule picks black or white text and icons for contrast. Claude uses its orange accent with black text. Hovering the capsule centers its popup to the capsule’s full width. Waiting agents pulse amber. The popup shows errors in red and completed tasks in green for three seconds. The timer measures time since the observed status began. A reported percentage replaces it when available. Each reporting terminal counts once, including panes with subtasks.

The macOS rebuild installs `~/.local/bin/rex-activity` and merges activity adapters into local settings. Launch the client in a Rex terminal. Rex program status takes priority. When Claude finishes a turn or goes idle, background jobs such as a dev server from the same process no longer keep the pane running. Blocked and error alerts remain visible. When absent, the listener recognizes Cursor CLI and Grok Build from Rex foreground process metadata, including Cursor’s bundled Node runtime. Cursor tool events can restore a missed start. A matching stop marks completion. The listener restores running Cursor tasks after restart only for the same Rex block and PID. It saves block, PID, session ID and start time in `~/Library/Caches/sketchybar-rex/cursor-running.json`. Reply text stays in memory. Cursor events from other processes sharing the same Rex block are ignored. Cursor subagent hooks are ignored. A missed stop can be recovered on the next scan when the matching main transcript ends with a fresh `turn_ended` record. It does not infer completion from a tool call.

| Client | Local configuration | Activity source |
|---|---|---|
| Codex and Claude Code | `~/.codex/hooks.json`, `~/.claude/settings.json` | Public assistant text from the current turn at tool boundaries |
| Grok Build | `~/.grok/hooks/rex-activity.json` | Assistant text in the matching local chat history at tool boundaries |
| Cursor CLI | `~/.cursor/hooks.json` | Latest public assistant text from the matching transcript at tool start and finish, plus final replies via `afterAgentResponse`. In process tracking mode the latest excerpt remains visible in the completion notice and hover panel until the next prompt or process exit. |
| OpenCode TUI | `~/.config/opencode/cli.json` (v2), existing `tui.json(c)` (v1) | Assistant text events from the selected terminal session, including on shared servers |

After upgrading the listener, run `pkill -f "/sketchybar/plugins/rex_agents[.]py listen$"` and `sketchybar --update` to load the new code. Review new hooks in each client and start fresh sessions. Rebuilds preserve unrelated hooks and migrate old checkout paths. Run `~/.local/bin/rex-activity --install` to repair settings or after OpenCode first migrates a legacy TUI config. The installer skips symlinks and files that are not strict JSON, including commented JSONC. For Stow only, run `python3 ~/.config/sketchybar/plugins/rex_activity.py --install` after linking the plugin.

The active capsule pairs the title with a short excerpt of the latest public assistant update. It keeps that update through gaps until Rex ends the task. Without an update it uses the Rex status or title. Completion and idle counts stay compact. Codex, Claude, Cursor and Grok read at most the last 256 KiB of the matching local transcript. Submit hooks send only lifecycle metadata. Excerpts skip prompt, reasoning and tool records. Excerpts are local but visible on screen and may contain sensitive text quoted by the assistant.

The active capsule stays 420 points wide. It trims introductory phrases and repeated titles, reserves up to 35% of the available text area for the title when both fields are long, and gives spare room to the other field. Waiting panes take priority. Multiple waiting panes rotate every three seconds until all are unblocked, then working panes resume rotation. The dots show the displayed pane (●), other waiting panes (◆) and working panes (○). More than five panes use a numeric position.

- Scroll over the capsule to select any active pane for ten seconds. A new request for input takes priority. Click to focus the displayed pane.
- Hover to pause automatic cycling. The dashboard shows agent and session totals, status counts and the longest running task duration. Active panes show the session, title and progress. Idle panes expand as compact rows. The highlighted row marked `当前` identifies the focused Rex pane. Click any line to focus that pane. Click the idle summary to expand or collapse idle panes. Scroll over the dashboard to browse more than seven panes.
- When the last active task finishes, a three-second notification shows its title and right-aligned elapsed time, or a count for simultaneous completions. The dashboard keeps the latest completion for each of the three most recently finished panes. Starting a new task or waiting for input removes the previous completion for that pane. Only finishing the new task adds it back. Elapsed times share a right-aligned column. Hover a record to give its title more space and show the latest Cursor excerpt when available. Click to return to its original pane if still available. The completion checkmark and idle counts share a dark capsule. Counts fade in as the completion label contracts.

Rex must be running and report program status. The widget never starts the Rex server.

### Hammerspoon app launchers

| Keys | App |
|------|-----|
| `alt+A` | Cursor |
| `alt+B` | Brave |
| `alt+C` | Chrome |
| `alt+I` / `alt+R` | Rex |
| `alt+W` | 企业微信 |
| `alt+Q` | QQMusic |
| `alt+S` | Spotify |
| `alt+Y` | YouTube Music |
| `alt+N` | Notes |
| `alt+Z` | Telegram |
| `alt+D` | WeChat DevTools |
| `alt+E` | Simulator |

Hammerspoon stays in place for app launchers and input-method switching. Auto-resize on app launch (Raycast `alt+m`) is currently disabled; see `autoResizeOnLaunch` in `.hammerspoon/init.lua`.

### tmux

| Keys | Action |
|------|--------|
| `C-q` | Prefix (not `C-b`) |
| `prefix + r` | Reload config |
| `prefix + f` | Sesh session picker (via television) |
| `prefix + l` | Last sesh session |
| `prefix + m` | Floax floating pane |
| `M-Up` / `M-Down` | Select pane vertically |

Shell shortcuts (outside tmux): `p` sessionizer · `f` tmux-fzf · `x` clear · `an`/`ap` herdr agent cycle · `tn`/`tp` herdr tab cycle.

### herdr

Prefix is also `C-q`. Auto Title names tabs/panes from cwd, git branch, and agent work. Floax (`prefix+m`) is a per-workspace floating scratch shell. Terminal Browser (`prefix+u`) splits a Chromium pane to the right. Yazi (`prefix+y`) opens a popup; the same chord hides it and leaves the Yazi session running, including an editor opened from Yazi. `q` in Yazi quits that session. Neovim (`prefix+n`) opens a popup scoped to the focused workspace; the same chord hides it and leaves that Neovim running. `:qa` quits only that workspace's session. Popup frames use the terminal background (`theme.custom.panel_bg = "reset"`) so they follow Ghostty's transparency.

| Keys | Action |
|------|--------|
| `prefix + a` | Restart Auto Title (`herdr.auto-title.restart`) |
| `prefix + m` | Toggle Floax floating shell (`herdr-floax.toggle`) |
| `prefix + u` | Open Terminal Browser in a right split (`zenbu-labs.terminal-browser.open-split`) |
| `prefix + y` | Toggle Yazi popup (hide keeps the session, including nvim; `q` in Yazi quits it) |
| `prefix + n` | Toggle Neovim popup for this workspace (hide keeps the session; `:qa` quits it) |
| `prefix + p` | Git workspace picker |
| `prefix + f` | Existing workspace picker |
| `prefix + l` | Previous workspace |
| `prefix + x` | Close workspaces |
| `alt+h` / `alt+l` | Previous / next tab |
| `alt+j` / `alt+k` | Next / previous agent |

### rex

Config lives at `.config/rex/init.lua` (read-only symlink; edit in-repo then rebuild). Prefix is also `C-q`. `cmd+k` keeps Rex's default session picker (`session.switch`). `prefix+f` runs `tmux-sessionizer --rex-sessions` with fzf and a terminal preview. Reading upward from the bottom prompt, the picker shows sessions used via `prefix+f` or `prefix+p` most recent first, followed by unvisited sessions in Rex order, with the current session last. It selects by session ID without reading `~/.tmux-repo`. Press `ctrl+q`, release it, then press `f`; holding Control makes the second key `ctrl+f`, which does not match the binding. `prefix+p` opens a floating layer that runs `~/.config/tmux/tmux-sessionizer --rex`: the same `~/.tmux-repo` roots and `tmux-preview` fzf UI as tmux, then it focuses the session whose label matches the repo basename or creates a plain shell session in that directory. Every invocation opens a fresh floating terminal in the active window. The search prompt starts while Rex lists sessions or the shell scans repositories. Selection or Esc ends the process and closes the layer. Only session switch history is retained for ordering and `prefix+l`. Switching the visible session needs **Remote Control** turned on in Rex Settings > General. The older native-palette action `pick_git_session` is still in `init.lua` but unbound. `prefix+l` toggles the last pair selected with `prefix+f`, `prefix+p`, `prefix+w` or an isolated launch from `prefix+b`. Sidebar switches do not rewrite the pair. Outside the pair or if a session closed, it uses Rex focus history. `prefix+g`, `prefix+n`, and `prefix+m` toggle floating panes labeled `gitu`, `nvim`, and `scratch`; they are scoped to the session, so any tab finds the same pane, and minimizing keeps the program running. Tab switching keeps Rex's defaults: `ctrl+tab` / `ctrl+shift+tab` and `shift+cmd+]` / `shift+cmd+[`. `prefix+[` enters Rex's vim-style Copy Mode (`shift+cmd+c` also works), and `prefix+]` pastes the clipboard.

**Agent task titles.** In a Rex terminal, run `~/.local/bin/rex-title '优化工作区切换动画'` to name the current pane and, if focused, its tab. The session keeps its repository name. SketchyBar prefers the pane label over the terminal title. A custom label protects that pane or tab independently. Reset it to the Rex default to allow automatic naming again.

After a rebuild, start a fresh agent conversation. Codex, Grok and OpenCode use a managed section in their existing configuration directories (`~/.codex/AGENTS.md`, `~/.grok/AGENTS.md`, `~/.config/opencode/AGENTS.md`). Claude imports the shared rule. Cursor CLI receives it at session start and on each prompt through `beforeSubmitPrompt`, including resumed chats. If Cursor sets a terminal title without calling the helper, the SketchyBar listener mirrors that title to the pane and focused tab when the title owner matches the Cursor process. Manual labels and explicit helper titles take priority. Review new hooks in Cursor. If you install Codex, Grok or OpenCode later, run `~/.local/bin/rex-title --install-rules`. The agent chooses a short Chinese title when the goal changes. This depends on instruction following and shell access. The helper makes no model requests and reads no transcripts. It changes Rex labels only, leaving each agent’s own chat history untouched.


| Keys | Action |
|------|--------|
| `prefix + r` | Reload config |
| `prefix + c` | New tab |
| `prefix + "` / `prefix + %` | Split down / right |
| `prefix + [` | Enter vim-style Copy Mode (`shift+cmd+c` also works) |
| `prefix + ]` | Paste the clipboard into the focused pane |
| `prefix + 1..9` | Go to tab |
| `prefix + l` | Toggle to the other of the two most recently used sessions |
| `prefix + b` | Launch or resume an agent, or start several in independent worktrees |
| `prefix + a` | Search live agents, inspect worktrees and accept pending reviews |
| `prefix + shift+a` | Cycle backwards through all agent panes, including idle panes |
| `prefix + j` | Search all agent tasks with fzf, including idle panes |
| `prefix + d` | Jump to the newest unopened completion outside the current pane |
| `prefix + f` | Pick an existing Rex session with fzf and preview |
| `prefix + w` | Manage worktrees, Git branches and their Rex sessions |
| `prefix + p` | Open the Git sessionizer floating layer (`tmux-sessionizer --rex`); needs Remote Control |
| `prefix + g` | Toggle the session's gitu floating pane |
| `prefix + n` | Toggle the session's Neovim floating pane |
| `prefix + m` | Toggle the session's scratch terminal floating pane |
| `prefix + ,` | Rename current session |
| `prefix + shift+x` | Close current session |
| `alt+h` / `alt+l` | Focus pane left / right |
| `M-Up` / `M-Down` | Focus pane up / down |
| `alt+j` / `alt+k` | Next / previous tab |

**Agent launcher.** Press `Ctrl+q`, then `b` in a terminal or run `ai`. The picker shows the working directory and checks the PATH for Claude Code, Codex, Cursor Agent, Grok Build and OpenCode on each launch. For one client, Enter opens a new tab, Ctrl+S splits the original terminal to the right, and Ctrl+R starts the client's native resume flow in a tab. Grok may resume the latest session directly. OpenCode only supports new launches here. Esc cancels. The picker supplies no prompt or permission overrides.

Home Manager installs `~/.local/bin/ai`. Install each desired client separately. Outside Rex, a regular single launch uses the current shell and splits are unavailable.

**Independent worktrees.** In `prefix+b`, mark each client with Tab and press Enter. For a single isolated client press Ctrl+W. Enter a task name, review the commit, branches and paths, then type `y` to launch. Leave the name blank or press Enter at confirmation to cancel. This mode requires a running Rex server and Remote Control for switching.

For example, selecting Codex and Claude with `feature/upload` creates `feature/upload-codex` and `feature/upload-claude`. Each gets a flat directory under the primary checkout (e.g. `.worktrees/feature~upload-codex`) and a separate `<project>-<branch>` session with a shell and an agent tab. A single client uses the exact branch name. All branches start from the invoking checkout's committed HEAD. Uncommitted files stay in place. The launcher skips initialization and sends no task text to the clients.

The first selected session gets focus. Use `prefix+f` to visit the others and `prefix+l` to return after the initial switch. Split and resume are single-client actions in the current directory. Existing branches and occupied directories block the batch. Use `prefix+w` to open existing worktrees or recover after a partial failure. Created branches, worktrees and sessions are preserved.

```bash
ai codex
ai claude --split
ai cursor --resume
ai new --grok
ai opencode
ai cursor --worktree feature/upload
ai parallel feature/upload codex claude cursor grok
```

**Delegate development to a named agent.** From a client with shell access, ask it to create a branch and assign a specific task to Codex, Claude, Cursor, Grok or OpenCode. The shared instructions point to `~/.local/bin/ai dispatch`. The calling agent can run outside Rex. The target needs an installed client and a running local Rex server. Every dispatch starts a fresh Rex session with the agent in its first terminal. The visible session keeps focus. Use `prefix+f` to visit it for trust, login or permission prompts.

```bash
ai dispatch codex --branch feat/upload --base origin/main --dry-run
ai dispatch codex --branch feat/upload --base origin/main <<'TASK'
Implement upload retries and add regression tests. Leave the changes uncommitted.
TASK
```

- The current Git checkout supplies HEAD by default. Use `--repo PATH` to choose a repository. Use `--base NAME` to branch from a local or remote-tracking ref, or `--existing --branch NAME` for an unused local branch or a unique remote match. Fetch separately if fresh remote refs are needed. Occupied paths and branches in use are rejected.
- Preview checks branch and path availability without opening Rex. The real command creates the worktree for branch mode and launches the selected client. Send only the authorized task via UTF-8 stdin (up to 32 KiB). No transcript, credentials, permission switches or initialization scripts are supplied by the launcher. The task reaches the client's native prompt argument and can be visible in its process arguments and chat history.
- Read the JSON receipt. `stage=launched` means the client process started. Check progress in `prefix+a` or inspect the returned `session_id` and `block_id` with Rex. A runtime failure returns a nonzero exit code with the failing stage and known resources. Inspect them before retrying. Created worktrees are preserved. An agent exiting can close its Rex session.

**Claude Code subagents in Rex.** After rebuilding, start a fresh Claude Code conversation. Ask Claude to start a subagent or invoke `/rex-agent Review my current changes in a separate Rex session`. The skill chooses a short session label for a review and prefers an isolated branch for implementation. You can also specify the branch, session label or an installed Claude agent role. Claude decides whether to follow a natural-language request. The same CLI works from other shell-capable clients.

```bash
# Same directory and uncommitted files, separate terminal and conversation.
ai dispatch claude --session project-review <<'TASK'
Review the current changes. Report findings without editing files.
TASK

# Separate worktree. Use a Claude agent definition available in that checkout.
ai dispatch claude --branch feat/retries --agent backend-engineer <<'TASK'
Implement retry handling and run the related tests.
TASK
```

- Choose exactly one of `--session LABEL` and `--branch NAME`. Session mode also works outside Git. It shares files, skips worktree creation and leaves the checkout's session mapping intact. The label must be unused. Preview with `--dry-run` checks arguments without connecting to Rex. Live session conflicts are checked at launch.
- `--agent NAME` forwards a named Claude role to [Claude Code](https://code.claude.com/docs/en/sub-agents). Omit it for a general Claude session. Project-local definitions must exist in the selected directory. The launcher preserves client permissions.
- This starts a separate Claude process. Native Agent calls stay in Claude Code. They are not intercepted or duplicated. The calling conversation receives the launch receipt. To follow the work, use `prefix+a` or `prefix+f`. Results do not flow back through the native Agent tool.

**Worktree manager.** Press `Ctrl+q`, then `w`, or run **Git: Manage Worktrees** in the Rex palette. Each invocation opens a fresh fzf panel for the current repository. The current checkout (●) and other worktrees appear first, followed by local and remote-tracking branches. Fetch separately to update remote refs. Search or select a branch immediately while Git and agent details load in the background. The same panel fills in changes, ahead/behind counts and Rex agents matched by their foreground directory, keeping the query and selection. Ctrl+R reads a fresh branch list. Git actions remain available if the SketchyBar listener is offline.

| Key | Action |
| --- | --- |
| Enter | Open the checkout or create it, then switch to its Rex session |
| Ctrl+N | Name a new local branch based on the selected commit and open its worktree |
| Ctrl+G | Run Gitu in the selected checkout and return to the panel on exit |
| Ctrl+I / Tab | Review the target and initialization command, then type `yes` to open the checkout and run it in a separate Init tab |
| Ctrl+D | Type the full local branch name to remove its worktree and keep the branch |
| Ctrl+R / Esc | Refresh with the current query / close |

Initialization is opt-in. Enter a command when prompted or save an argument list under the absolute primary checkout path in `~/.config/rex/worktree-init.json`. For example, `{"/Users/me/app":["pnpm","install","--frozen-lockfile","--ignore-scripts"]}`. Rex starts the command directly without shell expansion and keeps the tab open for logs. Use an absolute executable path if it is missing from Rex's PATH. Avoid secrets in arguments.

Cleanup protects the primary and current checkout, detached HEADs, locked worktrees, uncommitted changes, untracked and ignored files (including local `.env` files), and commits missing from the tracked remote branch or all known remote refs when no remote upstream is configured. Close the linked Rex session and leave the directory in other Rex terminals first. Unknown terminal state blocks removal. These checks cover Rex, so check other apps separately.

For example, picking `feature/login` from anywhere in `app` opens a shell in `app/.worktrees/feature~login` and switches to `app-feature/login`. New worktrees are direct children of the primary checkout’s `.worktrees` directory. Each slash becomes `~` in the directory name only. Git forbids `~` in branch names. A remote-only branch creates a local tracking branch. A conflicting upstream stops the operation. Already checked out branches use their existing directory, including the main checkout. Repeating a selection reuses the matching session created by this action while it remains open under the same label.

New checkout paths are ignored locally via Git's `info/exclude` when needed. The helper leaves tracked ignore files alone. It never forces a checkout or overwrites an occupied destination. Session IDs are cached by checkout path in `~/.cache/rex-worktrees/`.

**Agent navigation** requires Rex Remote Control and the macOS SketchyBar listener. Priority runs from permission requests to other blocked tasks, errors, unopened completions, running tasks and idle panes. Reverse cycling wraps around and keeps its order until membership or external focus changes. Use `prefix+l` to return after switching sessions.

**Agent overview** (`prefix+a`) lists live tasks, pending reviews and recent idle panes. Type to filter by project, task or public message. Ordinary idle and completed rows expire from this view after 30 minutes. Pending reviews remain until you accept them, even after the pane closes or the listener restarts. New turns with a complete Git comparison and no changed files or commits stay in the live completion list without adding a review. Unknown, partial and failed comparisons still get reviews. Existing reviews are preserved. Failed and interrupted checks are highlighted. The review row shows completion time and elapsed work time. Opening a pane clears its unread indicator independently of review status.

| Key in the overview | Action |
| --- | --- |
| Enter | Jump to the matching live task |
| Ctrl+G / Ctrl+N | Open Gitu / Neovim in the task directory and return to the overview on exit |
| Ctrl+T | Choose project checks or a custom command, then confirm with `y` to run in a Verify tab |
| Ctrl+V | View the latest verification results and the saved Git comparison for a pending review |
| Ctrl+P | Toggle pending reviews only, keeping the search text |
| Tab / Shift+Tab | Mark or unmark individual rows for batch acceptance |
| Ctrl+X | Inspect the marked reviews or the current review, then confirm once with `y`. Enter cancels. Mixed selections and running checks block batch acceptance. A change during confirmation requires a refresh |
| Ctrl+R / Esc | Refresh with the current search / close |

Commands run directly without shell expansion. Check the displayed directory before confirming. Verification does not automatically accept a review. If a pane is gone or has moved on to another turn, use the saved directory for inspection. An unavailable directory prevents local actions.

The listener stores pending metadata under `~/.local/state/rex/reviews/` with one private file per turn. It saves the block ID, app, directory, timestamps, duration and optional Git summary. Git metadata includes the worktree path, branch, commit IDs, counts and up to 60 changed paths. Patches and file contents are never stored. Titles and replies stay in memory. Older turns may therefore show only their project, time and path. Accepting removes the selected file. The panel can still read pending reviews when the listener is offline. Use `prefix+j` for all live panes and `prefix+d` for unopened completions.

**Project checks.** In `prefix+a`, select a pending review and press Ctrl+T. Enter selects all checks, a number selects one, `m` enters a custom command and `q` cancels. Review the directory and arguments, then type `y`. Checks run sequentially in a separate Verify tab that stays open for logs. A failed check does not skip later checks. Ctrl+C interrupts the batch. Reopen the overview or press Ctrl+R for progress. Ctrl+V shows the latest batch with per-check status, elapsed time and exit code. A rerun replaces this batch. The results describe the files at execution time, which may have changed since the agent finished. Use Ctrl+X separately to accept.

The primary checkout at `~/.dotfiles` includes Rex tests and a Nix flake check by default. Other projects prompt for a custom command unless configured. To define presets, create the local file `~/.config/rex/worktree-checks.json` using absolute primary checkout paths and arrays of executable arguments. For example, replace the example path below with your own.

```json
{
  "/Users/me/app": {
    "Lint": ["pnpm", "run", "lint"],
    "Tests": ["pnpm", "test"]
  }
}
```

Linked worktrees share the primary checkout's presets. Each preset runs at the selected worktree root. Custom commands run in the recorded task directory. An empty project object disables built-in presets. Only configure and run checks you trust. The launcher does not load repository-supplied presets. Review files store check labels, directory, timestamps, durations, status, exit codes and the active runner PID. Arguments and output stay out of the review file. A live agent with no pending review can run checks with terminal output only.

**Review changes** reflect net changes in the worktree between background observations. The summary includes commits, staged and unstaged edits, and new untracked paths. It can include concurrent edits by other agents or people. Pre-existing dirty paths are compared by Git status and filesystem metadata. Unchanged ones are excluded and those touched again are flagged separately. Line totals exclude previously dirty paths, binary files and untracked files. Renames count as separate paths. If the listener discovers a running task during a scan, the summary covers only the observed interval. Branch or history changes, a late baseline or missing Git data can prevent a comparison. Ctrl+V reads the saved result even after the checkout closes. Ctrl+G shows the current checkout.

Both `prefix+a` and `prefix+j` start a fresh floating terminal and read the current task list on every invocation. Enter or Esc ends the picker process. The full task picker (`prefix+j`) preview shows the available public update, time in the current state, and Git branch and change count when the terminal reports a local repository. Enter focuses the selected pane. Esc leaves the queue unchanged.

Only transitions from active to done or idle during this listener session count as unopened. Successful jumps or clicks through the Rex dashboard clear the flag. Manual tab switches do not. Starting another turn, changing owners, closing the pane or restarting the listener clears it too. The queue can exceed the three recent dashboard rows.

After deploying, reload Rex with `prefix+r` and restart the listener as described under [Rex agent activity](#rex-agent-activity). Run `python3 -B -m unittest discover -s tests` for offline regression tests.

### Shell aliases (selected)

```bash
v      # nvim
vt     # nvim $(tv files)
ll     # eza with icons
yy     # yazi (cd on exit); Enter on .md / .markdown opens mdd
c      # bat -p
t      # television (tv)
b      # npm run build
d      # nr dev
i      # ni
tma    # tmux attach
gup    # git pull --rebase
git lg # colorful graph log (all branches)
up     # docker compose up
s      # serie (git log TUI)
```

Typing `file.md` or `file.markdown` in zsh opens it with `mdd`.

## Components in more detail

### Nix flow

1. `env.nix` reads `SUDO_USER` / `USER`, home path, and `builtins.currentSystem` (needs `--impure`).
2. `flake.nix` exposes:
   - `homeConfigurations.dev` — Linux/WSL
   - `darwinConfigurations.dev` — macOS (nix-darwin + home-manager)
3. `darwin.nix` — dock/finder defaults, Touch ID sudo, Homebrew casks/brews, binary caches (Tsinghua mirror + cache.nixos.org).
4. `home.nix` — shared CLI tools and imports under `nix/apps/`.
5. `home-darwin.nix` — SketchyBar, Hammerspoon, Spaceman, fonts (yabai config present; skhd commented out).

### Terminal font

Ghostty, Kitty, WezTerm, and Alacritty use **OpenMono Nerd** (family name `OpenMono Nerd`). That is the terminal cut of [OpenMono](https://github.com/anomalyco/openmono): every glyph is one cell wide. Regular OpenMono keeps some two-cell symbols and is not installed here.

The TTF release is pinned in `nix/programs/openmono-nerd.nix` (v1.001, [SIL OFL 1.1](https://scripts.sil.org/OFL)). It is fetched at build time, not vendored under `nix/assets/fonts/`. Styles in the Nerd family are Regular, Bold, Italic, and Bold Italic.

- Linux / WSL: the package is on `home.packages`. `fonts.fontconfig.enable` picks up `share/fonts`.
- macOS: `nix/apps/fonts.nix` also copies the four TTFs into `~/Library/Fonts`, which is what Homebrew Ghostty, Kitty, and WezTerm (Core Text) actually load. Private Ioskeley Mono files stay installed the same way; they are no longer the terminal face.

Alacritty's in-repo config sets the same family. Unlike Ghostty, Kitty, and WezTerm, it is not a `home.file`.

After a rebuild (`darwin-rebuild switch` or `home-manager switch`, always with `--impure`), restart the terminal so it reloads the face.

### AI tooling

- **Claude Code**: `CLAUDE_GLOBAL.md`, the `/rex-agent` skill and hooks under `.claude/` deploy to `~/.claude/` via `nix/apps/claude-code.nix`. `~/.claude/settings.json` is a writable local file and is not linked by home-manager. This repo’s own notes are in `.claude/CLAUDE.md`.
- **Codex**: hook scripts under `.codex/hooks/` via `nix/apps/codex.nix`. `~/.codex/hooks.json` is a writable local file and is not linked by home-manager.
- **herdr**: multi-agent terminal config + helper scripts under `.config/herdr/` (managed as read-only symlinks; edit in-repo then rebuild). Tab titles come from the [herdr-auto-title](https://github.com/kryptamine/herdr-auto-title) plugin (`herdr.auto-title`), installed at runtime with `herdr plugin install kryptamine/herdr-auto-title --ref v0.8.0 --yes` (needs Herdr 0.8.2+; not a home-manager symlink). Floating scratch shell is [herdr-floax](https://github.com/Tyru5/herdr-floax), installed with `CC=/usr/bin/clang herdr plugin install Tyru5/herdr-floax --ref d6b283110c2e455fb3782595549895a840585e2b --yes` (needs rustc 1.88+; bound to `prefix+m` because `prefix+f` is the workspace picker). In-terminal Chromium is [terminal-browser](https://github.com/zenbu-labs/terminal-browser), installed with `herdr plugin install zenbu-labs/terminal-browser/herdr-plugin --ref v0.9.0 --yes` (binary lands in `~/.local/bin`; bound to `prefix+u`).

### zsh

home-manager writes `~/.zshrc.home-manager` (read-only). `~/.zshrc` is a regular writable file that sources it, so CLI installers can append PATH/completions. Template: `.config/zsh/zshrc`. On first activation, an existing `~/.zshrc.local` is copied into `~/.zshrc`. For startup speed, `/etc/zshrc` skips its compinit and suse prompt setup (oh-my-zsh runs compinit; starship supplies the prompt), `.zshenv` skips compaudit via `ZSH_DISABLE_COMPFIX=true` and defers fnm to interactive `--use-on-cd` setup, and `~/.zshrc` derives `DOCKER_HOST` from `$TMPDIR/podman/podman-machine-default-api.sock` instead of spawning `podman machine inspect` on every shell.

### Neovim

LazyVim-based setup under `.config/nvim/`. Deployed pieces: `init.lua`, `lua/`, `defaults/`, `stylua.toml`. `lazy-lock.json` / `lazyvim.json` are linked at shell init if missing.

## Troubleshooting

| Problem | What to try |
|---------|-------------|
| `error: experimental Nix feature ... is disabled` | Pass `--extra-experimental-features 'nix-command flakes'`, or enable them in `/etc/nix/nix.conf`. |
| Wrong user/home when using `sudo` | Expected: `env.nix` uses `SUDO_USER`. Always keep `--impure`. |
| home-manager backup conflicts | Backups use extension `.backup` (set in `darwin.nix`). Move/remove `*.backup` files under `~` and rebuild. |
| GitHub rate limits during flake eval | Set a token: `--access-tokens github.com=YOUR_TOKEN` or `nix.conf` `access-tokens`. |
| Claude/Codex hooks not executable after edit | Ensure `executable = true` in the corresponding `nix/apps/*.nix` module, then rebuild. |
| CLI installer fails to write `~/.zshrc` | `~/.zshrc` should be a regular file that sources `~/.zshrc.home-manager`. If it is still a Nix symlink, rebuild. |
| herdr cannot write `config.toml` | Symlink is read-only by design. Edit `.config/herdr/config.toml` in this repo and rebuild. |
| rex cannot write `init.lua` | Symlink is read-only by design. Edit `.config/rex/init.lua` in this repo and rebuild. |
| Rex `prefix+p` creates a session but the window does not switch | Turn on Remote Control in Rex Settings > General, then retry. The sessionizer prints the CLI error in the floating layer if `rex do session.select` is refused. |
| Rex `prefix+f` preview cannot find `rex` | The picker passes the resolved CLI path to fzf. It prefers the injected CLI and falls back to the bundled executable in `/Applications/Rex.app`. |
| Rex `prefix+f` does nothing | Use `ctrl+q`, then `f`, without holding Control. Check `rex keymap` for `ctrl+q>f` bound to `open_session_picker`. |
| Rex floating panes animate open | Set [Animation style](https://www.superlogical.com/rex/docs/reference/mac-settings) to Off under Settings > Interface > Animation. With one connected Mac and Remote Control enabled, run `rex do client.setting.interface.animation.style value=off`. This affects the whole app. |
| herdr Auto Title missing on a new machine | `herdr plugin install kryptamine/herdr-auto-title --ref v0.8.0 --yes`. Plugin starts on the next Herdr server start. |
| herdr Floax missing on a new machine | `rustup update stable` if rustc is below 1.88, then `CC=/usr/bin/clang herdr plugin install Tyru5/herdr-floax --ref d6b283110c2e455fb3782595549895a840585e2b --yes`. Nix `gcc` as `cc` fails with `library not found for -liconv`. Plugin starts on the next Herdr server start; `prefix+m` needs a config rebuild. |
| herdr Terminal Browser missing on a new machine | `herdr plugin install zenbu-labs/terminal-browser/herdr-plugin --ref v0.9.0 --yes`. Plugin build installs the CLI to `~/.local/bin` (needs Ghostty/Kitty graphics). `prefix+u` needs a config rebuild; plugin starts on the next Herdr server start. |
| herdr CLI says `protocol_mismatch` / Auto Title not renaming | Homebrew upgraded the binary, but the old server is still running. `herdr server stop` then reattach with `herdr` (this exits pane processes; supported agents resume). After that, `prefix+a` restarts Auto Title without another server stop. |
| Rex capsule offline | Open Rex and check `sketchybar --query rex.agents`. The listener retries automatically. For errors inspect `~/Library/Caches/sketchybar-rex/listener.log`. |
| SketchyBar missing | Installed via Homebrew (`FelixKratz/formulae/sketchybar`). Start it with `brew services start sketchybar`. |
| SketchyBar music missing | The media widget uses Homebrew `nowplaying-cli` from nix-darwin. If `nowplaying-cli get title` returns `null` during playback on macOS 26, upgrade with `brew upgrade nowplaying-cli` (tested with 2.1.0). |
| Spaceman missing or wrong app | Rebuild so nix-darwin installs cask `anomaly-spaceman`. Confirm `defaults read /Applications/Spaceman.app/Contents/Info CFBundleIdentifier` is `anomaly.spaceman`. Bare `spaceman` is a different app. |
| Spaceman Settings cannot save | Rebuild once to migrate the old Home Manager symlink to a writable file. Check that `test -w "$HOME/Library/Application Support/Spaceman/config.toml"` succeeds. |
| Two window managers fighting | Pause or quit AeroSpace / yabai before opening Spaceman (`aerospace enable off`, `yabai --stop-service`). |
| tmux plugins missing | Open tmux and run `prefix + I`. |

## Contributing / personalizing

Start with the [agent guide index](AGENTS.md). It links to per-app guides under `.config/`, the [Nix module map](nix/AGENTS.md) and [shared guides](docs/agents/). Follow those links for the area you are editing, including when using a client that only reads the root guide.

1. Prefer adding new app modules under `nix/apps/` and importing them from `home.nix` or `home-darwin.nix`.
2. Keep machine-local shell overrides in `~/.zshrc` (writable; it sources `~/.zshrc.home-manager`). Do not let home-manager manage `~/.zshrc` itself.
3. Python CLI tools: declare in `nix/apps/uv-packages.nix` or `pipx-packages.nix`.
4. **Docs follow code**: after any structural, install, keybinding, or module change, update the affected guides and README in the same change. Follow the [documentation sync rules](AGENTS.md#documentation-sync-mandatory).

## License

Personal dotfiles — use at your own risk. Adapt freely for your own setup.
