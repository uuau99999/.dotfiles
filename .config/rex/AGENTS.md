# Rex

- Config lives in `.config/rex/init.lua`, deployed as a **read-only** symlink. Edit in-repo, then rebuild.

Keep the [Rex user guide](../../docs/rex.md) and README shortcut table in sync. Use `~/.local/bin/sessionizer` for all shell pickers and isolated launch selection. For shared picker scripts see [tmux](../tmux/AGENTS.md). For activity hooks, the task socket and dashboard rendering see [SketchyBar](../../docs/agents/sketchybar.md).

## Task titles

- The current agent proposes titles using `.config/rex/title-rule.md`.
  Home Manager merges the host client key and shared rule into a marked section in regular Codex/Grok/OpenCode AGENTS files after linking, skipping symlinks.
  Claude imports the rule and Cursor receives it via `sessionStart` and `beforeSubmitPrompt`. Outside Rex, supply instructions without activity reporting.
  Resumed chats skip startup.
  Keep the submit reminder independent of SketchyBar availability and never override other hook decisions.
  Never send transcripts to another model.
  Keep `rex-title` scoped to REX_BLOCK and its focused window, never the project session.
  Change only default or previously managed labels.
  Ownership hashes live under `~/Library/Caches/sketchybar-rex/title-*`.
  SketchyBar re-reads block labels on notification and during scans.
  Mirror Cursor terminal titles asynchronously via `rex-title --cursor-pid` only for the matching title owner.
  Native mirrors may replace only defaults or prior mirrors.
  Keep terminal titles as the fallback.

## Session and repository pickers

- Prefix: **`C-q`**.
  `prefix+Shift+f` binds directly to the client action `session.switch` (Cmd+K). Enable New Quick Switcher per Mac client for cross-host search. Use `prefix+Left/Right` for client pane history. Keep native navigation independent of server-local picker-pair.
  When `ctx.server` identifies a remote session, `prefix+f` queues `session.switch` on the invoking client before any session or layer call. Never start a remote picker or transfer local cache data.
  In local sessions, `prefix+f` uses `sessionizer --rex-sessions` with the invoking ctx.client_id. Render cached local and remote rows before waiting for Rex. Apply current picker history to cached local rows. Refresh local and remote lists concurrently and persist each completed host before displaying it. Keep the cache per invoking client and exclude preview contents. Keep host, destination client ID and session ID separate from the searchable `🌐 host@session` label. Keep local session names unprefixed. Only select through a unique connected app label on the target server. Test with tests/test_rex_sessions.py.
  `prefix+p` runs `sessionizer --rex` for Git repositories.
  For remote list, preview and selection, see the shared SSH path in the tmux guide. Keep client IDs on the target server and fall back to the Rex CLI for custom routes.
  Resolve the Rex executable before launching fzf and pass its quoted path to the preview shell, which can reset PATH.
  Always launch a new floating layer and shell for local `prefix+f` and for `prefix+p/a/j/w/b`.
  Never park or wake pickers.
  Close legacy minimized layers only in the active window with a matching idle marker.
  Start fzf concurrently with the live session or repository listing.
  Pass the source ID from Lua and use a non-interactive /bin/sh for previews.
  `cmd+k` retains the native picker.

- `prefix+f/p/w` and isolated launches from `prefix+b` record same-host destination and source IDs in writable `~/.config/rex/picker-pair` after a successful switch.
  Keep those two IDs first, followed by older live IDs in most recently used order.
  `prefix+f` uses fzf’s default bottom prompt and lists recent sessions first from the bottom, then unvisited sessions in Rex order, with the current session last.
  `prefix+l` enqueues `tasks last-session` on the Mac for local and remote contexts. Keep the listener's foreground session history independent of picker-pair ordering. Never call back into Rex synchronously from rex.exec.
- Session names use the repo `basename` with no `tr . _`. Picker sessions start a plain shell in the selected directory. Dispatch starts the agent directly.
- `pick_git_session` remains in `init.lua` unbound, for rollback to Rex's native palette.
- Switching the visible session from the script requires Remote Control in Rex Settings > General.

## Agent launcher

- `prefix+b` opens a fresh `agent-launcher` via `sessionizer --rex-launch` in the invoking terminal directory. Pass the focused block ID before creating the layer. Target that block for Ctrl-S splits and its session for new tabs.
- Deploy `.config/rex/ai` as `~/.local/bin/ai`. Enter opens a tab. Ctrl-R delegates resume to supported clients. Use fixed client arguments and preserve the client's permissions. Outside Rex a regular single launch replaces the CLI with the client. Never run a real agent for a launcher test. Use `tests/test_rex_launch.py` and isolated stub executables.
- Tab selects multiple clients for Enter. Ctrl-W also isolates a single client. Keep split and resume single-client only. `ai parallel TOPIC CLIENT ...` appends each client key for multiple selections. `ai CLIENT --worktree BRANCH` uses the exact new branch name.
- Load the adjacent `rex-worktree` helper only for isolated launches. Resolve all executables, preview flat paths and the invoking checkout's HEAD, require confirmation and revalidate the batch before creation. Finish every checkout before opening agent tabs. Never copy local changes, invoke Init or forward the task name as a prompt. Preserve partial work. Focus the first session via the shared switcher. Test with temporary Git repositories and stub clients.

## Agent dispatch

- Use `ai dispatch CLIENT` by default for authorized subagents across all five clients. Follow `title-rule.md` for user requests and permitted agent-initiated delegation. Use the requested client or default to the caller's host client. Respect native-only and no-delegation requests. Never recursively delegate a handoff, duplicate a native invocation, or treat a branch request alone as delegation.
- Use `--task-name NAME` for shared work and distinct `--branch NAME` worktrees for isolated implementation. Reserve `--session LABEL` for explicit separate sessions. Respect workspace choices. Never force, fetch, run Init or switch focus. Preview each launch with `--dry-run` and recheck placement at launch.
- Match canonical Git roots (exact directories outside Git). Prefer the caller's block, then a verified worktree cache entry, then a unique live match. Reject ambiguity and label-only matches. `--existing` can reuse a checked-out branch. Keep fresh branch conflicts strict. Serialize creation and cleanup with the placement lock.
- In a matching session launch a new window with `--focus=false`. Otherwise create a fresh Rex session. Validate the returned window's first block ID before sending any task. Claude alone accepts `--agent NAME` for a named role. See [client rules](../../docs/agents/clients.md) for the Claude skill. Send task text through a private one-shot local socket only to the returned Rex block. Never send keystrokes to an existing terminal. Keep prompt text out of saved Rex commands, receipts and review metadata. The client receives an initial prompt via argv. A launch receipt does not imply task completion.
- Exercise with fake clients, temporary repositories and an isolated Rex server. Check exact block IDs, unchanged focus and failure recovery.

## Dispatch tracking

- `ai status`, `ai wait` and `ai result` read the shared `rex_dispatch.py` module. Register the initial block ID as the task ID before sending the task. Scope implicit listings to the parent block or external invoking directory. Only wait on explicit IDs. Preserve request order and stop for blocked tasks without switching focus.
- Pass `REX_DISPATCH_ID` to the new client. Accept one explicit UTF-8 report from the matching block using `ai report` or `ai report --failed`. Never collect arbitrary terminal output or incoming prompts. Tests must use temporary state directories, synthetic reports and stub executables.
- Treat the initial block ID as the only cleanup target. Preserve parent sessions, accepted results, branch files and worktrees. Test `ai cleanup --dry-run`, `ai keep`, Ctrl-K in the overview and explicit legacy protection in temporary state only. Run `tests/test_rex_dispatch.py` with the Rex suite.
- Keep exact turn and verification matching in the [SketchyBar guide](../../docs/agents/sketchybar.md). Loading a result must never accept a review or mark it read.

## Worktrees

- `prefix+w` runs `open_branch_worktree` from the invoking terminal's reported cwd (foreground cwd fallback).
  Use a fresh `worktree-manager` layer and `sessionizer --rex-worktrees`. Reserve stdout for the session ID and label so the shared switcher updates history on success.
  Render the branch list before running status checks. Use a single fzf load event with reload-sync, tracking and fixed row order. The private temporary input contains only paths and refs for this invocation. Never reuse it across opens or Ctrl-R. Revalidate the selected checkout before acting.
  Pass only the hidden numeric row index to the right preview. Resolve it against the same private snapshot as the status worker. Read Git status without optional locks or show the latest commit for a ref without a checkout.
  Put existing worktrees first. Resolve listener task IDs to live Rex foreground directories and prefer the deepest matching checkout. Keep Git usable without the listener.
  Compare the verified destination with the invoking Git toplevel. On the same checkout, Enter closes the picker without consulting the session cache or emitting a switch target. Confirmed initialization opens only an Init window in `REX_LAUNCH_SOURCE`.
  Enter opens other checkouts, Ctrl-N branches from the selected ref, Ctrl-G runs Gitu, Ctrl-R refreshes with the query intact. Ctrl-I (Tab) previews the target and argv from user input or `~/.config/rex/worktree-init.json`. Require confirmation before running in a separate Init window.
  Ctrl-D shares remove_checkout with the overview. Remove clean idle linked checkouts immediately. Combine dirty paths, active tasks and unavailable listener status in one prompt. Read a single y/Y keystroke without Enter, cancel on other keys or missing TTY and restore terminal settings. Use a single --force only for confirmed local changes. Preserve branches, local commits and reviews. Protect primary, current, main/master, detached and locked checkouts and the invoking session.
  Track unresolved block IDs separately from directory matches. Ignore unavailable directories outside the target session. Reject unresolved selected or target panes, an unresolved same-label candidate without a verified match, and a fully unavailable scan. Prefer verified live block directories and session membership over cached IDs and labels. Reject nested repositories. For missing review roots, verify the original block, branch and commit ancestry, show both paths and require confirmation. Recheck this mapping under the lock. Recheck Git status, path metadata, session membership and active turns under the dispatch placement lock. Remove via Git first, then close only the verified session ID with unchanged membership.
  For a verified session, allow a foreground process at the exact primary root only when the terminal pwd resolves to the selected linked checkout. Include these panes in the single confirmation and recheck the mapping before removal. Reject foreign sessions and unrelated directories.
  Deploy `.config/rex/rex-worktree` via `nix/apps/rex.nix`.
  List local and remote-tracking refs without fetching.
  Create only one directory level under the primary checkout's `.worktrees/`.
  Replace every branch slash with `~` only in the directory name.
  Keep slashes in Git refs and Rex labels.
  Reuse existing checkouts, never force or reset.
  Ignore only generated paths in local Git info/exclude.
  Label sessions `<project basename>-<branch>` and match the cached session ID for that path plus the label, never the label alone.
  When returning to the primary checkout, prefer the verified project basename session over a branch-specific cache. Use exact Git roots of tiled panes, exclude floating pickers and reject ambiguous custom matches. Serialize lookup and creation with the placement lock.
  Exercise with temporary repositories in `tests/test_rex_worktree.py`.

## Agent navigation

- `prefix+a` opens a fresh `agent-overview` layer via `sessionizer --rex-overview`.
  Share the right preview command with prefix+j. Pass only the hidden ID to the preview process. Ctrl+/ toggles the preview in the overview, full task picker and worktree picker.
  Use two-line fzf records with full hidden block IDs.
  Hide ordinary idle and completed rows after 30 minutes only in this view. Keep pending reviews until explicit Ctrl-X confirmation. Reading and accepting are independent. Ctrl-P toggles pending-only mode. Tab marks exact turns for Ctrl-X. Reject mixed batches and keep other actions single-select. Preserve the query across refresh and filter changes.
  Only the first completion of an `ai dispatch` task enters the queue automatically, including an analysis with no edits. Ctrl-B adds one ordinary turn or marks a running or blocked turn for review at completion. Use the listener's exact turn token, reject stale selections and preserve unread state.
  Ctrl-D resolves the live directory or saved review identity before using the shared worktree removal flow above.
  Ctrl-G and Ctrl-N open Gitu and Neovim in the recorded directory. Return to the overview and preserve the query after those tools exit.
  Ctrl-T offers named presets from `~/.config/rex/worktree-checks.json` and custom argv. Confirm before launching a Verify tab in the invoking Rex session. Run presets at the actual worktree root using the primary path for configuration only. Custom commands use the task directory. Close the picker on launch.
  Ctrl-V displays the latest verification results and the saved worktree comparison for a pending review, even offline. Keep the latest public message alongside the compact Git summary.
  Use a hidden review key for pending rows. Enter dismisses the invoking overview and jumps in one step. Only acknowledge the exact live turn. A saved review can revisit the original block with the same app and directory without acknowledging a later turn. For an offline block, use the recorded checkout to visit a verified live terminal without creating a session or acknowledging another turn. Keep missing destinations inline without a second prompt. Never fall back to the picker directory.
  Ctrl-R refreshes without losing the query.
  Keep public hook excerpts in memory through completion, clearing them on new work, removal or owner change.
  Never capture terminal contents.
- Agent jumps use `prefix+shift+a` (reverse through all panes) and `prefix+d` (newest unopened completion).
  Preserve priority order across consecutive jumps despite read acknowledgements.
  Refresh on membership changes or external focus changes.
  Pass the original focused block to the listener and skip it.
  `prefix+j` opens a fresh `agent-picker` via `sessionizer --rex-tasks`.
  Keep the task list and public previews in memory via the user-only `tasks.sock` in the listener cache.
  Preserve full block IDs and record cross-session jumps in picker-pair.
  Resolve the window and macOS client from one live session inspection.
  Activate Rex only for dashboard clicks.
  Focus an inactive window by ID before session.select, even if the window remembers the target block. Skip redundant block focus when the selected window already focuses the target.
  Only acknowledge completions after successful focus. Manual foreground focus clears the matching completion across sessions, windows and split panes. Keep review acceptance independent.
  Keep unopened items independent of the three recent rows.

## Animation

- Animation is app-wide (`client.setting.interface.animation.style` with `value=off`). `rex.set` is resume-rule settings only, and `session.new_layer` has no animation option. The app setting is Settings > Interface > Animation > Animation style; macOS Reduce Motion also forces animations off.
