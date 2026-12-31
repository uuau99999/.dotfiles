# Rex AI workflow

Press **Ctrl+Q**, release both keys, then press a letter. Inside a panel use its Ctrl shortcuts directly.

| I want to… | Start here | Next action |
| --- | --- | --- |
| Open a repository or return to a session | [`p` / `f`](#move-between-projects) | Search, press Enter, then use `prefix+Left` to go back |
| Talk to an agent myself | [`b`](#launch-an-interactive-agent) | Pick a client and press Enter |
| Assign work and collect a result | [Ask the current agent](#delegate-a-task) | Specify the task and the checks you want |
| See who needs me | [`a`](#find-an-agent) | Search by project or message, then press Enter |
| Find a quiet agent or jump to an unread result | [`j` / `d`](#find-an-agent) | `j` includes idle panes. `d` jumps directly |
| Review a delivery | [`a`](#review-a-delivery) | Ctrl+P filters the queue. Ctrl+V shows details |
| Keep a worker open | [`a`](#retain-or-reclaim-workers) | Ctrl+K on the worker or its pending review |
| Work on another branch | [`w`](#manage-worktrees) | Enter opens a branch. Ctrl+N creates one |

[First-time setup](#setup-and-updates) · [Track a task by ID](#track-a-dispatch) · [Configure checks](#run-project-checks) · [Troubleshooting](#troubleshooting) · [All Rex keys](../README.md#rex)

## A first run

1. Open a project with `prefix+p`. Press `prefix+b`, choose an installed client and press Enter.
2. Ask the agent to delegate a read-only review. For example, “Start a subagent to review my uncommitted edits. Share this directory, leave the files unchanged and report the highest-risk finding with a file and line number.”
3. The parent should return a session name, a tab ID and a `task_id`. Keep working in the parent session. Use `prefix+a` to check progress and jump directly to the worker if it needs input.
4. When the worker finishes, open `prefix+a`, press Ctrl+P and select the review. Read the parent's summary. Use Ctrl+V for Git and check details. Press Ctrl+X and confirm with `y` when you are done.

**Which workflow should I use?** Launchers open interactive clients and wait for your prompt. Dispatch sends the task, records the first result and lets the parent follow up. Opening a worktree simply gives you a shell in the checkout.

## Move between projects

Rex and the Zsh alias `p` use `~/.local/bin/sessionizer`. After upgrading, rebuild Home Manager files, reload Rex with `prefix+r` and start a new shell for the updated alias. Keep your existing `~/.tmux-repo` roots.

On each Mac, open Cmd+Shift+P and choose **Enable New Quick Switcher**. If the command says **Disable**, it is already enabled. Enable **Remote Control** in Rex Settings → General for script-based switching. Each picker opens fresh. Esc closes it.

- **`prefix+p`** searches Git repositories under the roots in `~/.tmux-repo`. Select a repository to focus its matching session or open a shell there.
- **`prefix+Shift+f`** opens the native Sessions list (Cmd+K) across connected hosts. Type a host name to filter or combine it with a session name, e.g. `studio api`, then press Enter. Cmd+P includes blocks.
- **`prefix+Left` / `prefix+Right`** move back and forward through pane history across hosts (Option+Cmd+[ / Option+Cmd+]). Each press moves one step. Native navigation leaves the host-local picker pair intact.
- **`prefix+f`** follows the Mac running the Rex app. From a remote session it opens this Mac’s native Sessions list (Cmd+K). Search by host and session, then press Enter, or Esc to stay on the remote session. This path uses the Mac’s connections and requires no SSH routes between remote machines.
  - From a local session it opens fzf with previews. Local sessions keep their short names and recent-first order, with the current session last in that group. Other hosts appear as `🌐 studio@api`. Type `studio@` to narrow the list or `studio api` to find a project. Enter selects the exact session on the displayed host. The preview reads the highlighted session on that host.
  - On the first lookup, each remote host is cached before its rows appear, even while other hosts are still responding. Reopening shows cached local and remote sessions in the current picker order without waiting for Rex. Each opening checks hosts in parallel and refreshes the open list only when the results change. Your search stays in place. A timeout keeps the last known entries, so a temporarily unavailable session may still appear. A successful empty result removes that host’s sessions.
  - Local and remote session names and routing IDs are cached per invoking client under `$XDG_CACHE_HOME/rex-picker/sessions` (default `~/.cache/rex-picker/sessions`). Preview contents stay out of the cache. Live updates use fzf’s private Unix socket and curl.
  - The local fzf picker queries the Mac’s saved Rex hosts in parallel. It needs CLI access and a connected Rex app with the same unique client label on the target. Use simple host labels with letters, digits, underscores, dots or hyphens, starting with a letter, digit or underscore.
  - If a host is offline, inaccessible from the current server, or missing a matching client, try **`prefix+Shift+f`** or Cmd+K on the Mac. Use **`prefix+l`** or **`prefix+Left`** to return immediately after a remote jump. Remote jumps leave the current host’s picker history intact.
- **`prefix+l`** toggles between the last two distinct sessions you visited on this Mac across local and remote hosts. Visits through the sidebar, fzf and the native picker all count. Changing tabs or splits keeps the same session. Use **`prefix+Left/Right`** for pane history.
  - The SketchyBar Rex listener samples the foreground session about every half second and slows down while Rex is in the background. Very brief visits can be missed. The shortcut uses the cached session ID immediately, even during a background sample. If Rex rejects it, the listener checks the live list for the most recent available session. History starts empty after a listener restart, so visit two sessions before toggling.
- **`prefix+g`**, **`prefix+n`** and **`prefix+m`** toggle Gitu, Neovim and a scratch terminal. Each session shares these floating panes across its tabs. Minimizing leaves the program running.
- **Ctrl+Tab** and **Ctrl+Shift+Tab** switch tabs, as do **Shift+Cmd+]** and **Shift+Cmd+[**.

### Reuse SSH connections

For hosts configured with a single Rex endpoint matching the SSH alias exactly (e.g. `ssh://studio` for `studio`), install the Rex CLI at `~/.local/bin/rex` on the target. On the machine running fzf, create a private directory with `mkdir -p ~/.ssh/control && chmod 700 ~/.ssh/control`. Add this to `~/.ssh/config` before conflicting defaults, substituting your target and jump aliases.

```sshconfig
Host studio studio-jump
  ControlMaster auto
  ControlPath ~/.ssh/control/%n-%C
  ControlPersist 10m
```

The first request opens SSH. The session list, preview and selection then share the authenticated connection. Each alias gets its own socket. Check it with `ssh -O check studio`. Idle connections close after ten minutes. Removing the block disables sharing for new connections. Custom endpoints and failed SSH calls use the native Rex route. The native Cmd+K picker is unchanged.

## Launch an interactive agent

Press `Ctrl+q`, then `b` in a terminal or run `ai`. The picker shows the working directory and checks the PATH for Claude Code, Codex, Cursor Agent, Grok Build and OpenCode on each launch. For one client, Enter opens a new tab, Ctrl+S splits the original terminal to the right, and Ctrl+R starts the client's native resume flow in a tab. Grok may resume the latest session directly. OpenCode only supports new launches here. Esc cancels. The picker supplies no prompt or permission overrides.

Home Manager installs `~/.local/bin/ai`. Install each desired client separately. Outside Rex, a regular single launch uses the current shell and splits are unavailable.

### Compare implementations in separate worktrees

In `prefix+b`, mark each client with Tab and press Enter. For a single isolated client press Ctrl+W. Enter a task name, review the commit, branches and paths, then type `y` to launch. Leave the name blank or press Enter at confirmation to cancel. This mode requires a running Rex server and Remote Control for switching.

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

## Delegate a task

After rebuilding, start a fresh conversation in Codex, Claude Code, Cursor, Grok or OpenCode. When starting a subagent, each client now prefers `~/.local/bin/ai dispatch`. You can omit the client, branch and session name. The default worker uses the same client as the caller. Name a different client to override it.

| Request | Default behavior |
| --- | --- |
| “Start a subagent to review my current edits” | One background tab in the current session, with access to uncommitted edits |
| “Have two agents investigate the frontend and backend in parallel” | Two background tabs sharing the checkout |
| “Have Claude and Codex implement separate features” | One Rex session and a separate Git worktree from committed HEAD for each client |
| “Use a native subagent” | The client's built-in delegation mechanism |
| “Create a branch” | Local Git operation without a worker |

The shared rule guides the client's decision when delegation is permitted. It does not intercept native tool calls. Explicit workspace choices take priority. A failed launch should be inspected before switching execution modes or retrying. A dispatched worker must finish its own handoff without creating more workers.

**One session per worktree, one tab per worker.** The caller needs shell access. The target needs an installed client and a running Rex server. Your current tab keeps focus. Each worker has its own process, conversation and task ID.

| Option | Where the worker runs |
| --- | --- |
| No placement flags, optionally `--task-name review` | A background tab in the session for this checkout. The name labels the tab |
| `--branch feat/upload` | A new worktree from committed HEAD and its own session |
| `--branch feat/upload --existing` | Reuse the branch's checkout and matching session. Create the checkout if needed |
| `--repo PATH` | Resolve placement relative to PATH, also usable outside Rex |
| `--session audit` | Explicitly create a separate session sharing the selected directory. The label must be unused |
| `--keep` | Disable automatic cleanup for this worker |

The launcher matches the Git worktree root, or the exact directory outside Git. It prefers the caller's session, then a verified cached worktree session, then a unique live match. Without a match it creates a session. If multiple sessions match, dispatch from the intended one or use an explicit new session label. The JSON receipt includes `placement` (`tab` or `session`), `session_id`, `window_id` and `task_id`. A preview rechecks placement at launch.

```bash
ai dispatch codex --branch feat/upload --dry-run
```

Check the preview for the intended branch, commit and directory. To launch the worker, run the same command with a task on stdin.

```bash
ai dispatch codex --branch feat/upload <<'TASK'
Implement upload retries and add regression tests. Leave the changes uncommitted.
TASK
```

- The current Git checkout supplies HEAD by default. Use `--repo PATH` to choose a repository. Use `--base NAME` to branch from a local or remote-tracking ref, or `--existing --branch NAME` for a checked-out branch, another local branch or a unique remote match. Fetch separately if fresh remote refs are needed. New branches require a free name and path.
- Preview checks branch and path availability without opening Rex. The real command creates any required worktree and launches the selected client. Send only the authorized task via UTF-8 stdin (up to 32 KiB). No transcript, credentials, permission switches or initialization scripts are supplied by the launcher. The task reaches the client's native prompt argument and can be visible in its process arguments and chat history.
- Read the JSON receipt. `stage=launched` means the client process started. Check progress in `prefix+a` or inspect the returned `session_id` and `block_id` with Rex. A runtime failure returns a nonzero exit code with the failing stage and known resources. Inspect them before retrying. Created worktrees are preserved. An agent exiting can close its Rex session.

## Track a dispatch

Keep the full `task_id` from each successful dispatch. It is the initial Rex block ID. Queries return JSON with a `tasks` array in request order. Each ID tracks only the first observed turn. Queries preserve focus, unread state and review acceptance. A parent reading a final result starts the cleanup grace period.

```bash
# List tasks launched from the current parent block.
ai status

# Replace both examples with the full task_id strings from your receipts.
first='block:example1'
second='block:example2'
ai status "$first" "$second"
ai wait "$first" "$second" --timeout 60
ai result "$first" "$second"
```

- Outside Rex, `ai status` without arguments lists external dispatches from the current directory. Explicit IDs work across directories. The listener supplies live public activity, progress when available, and reasons for blocked tasks. `listener_available` indicates whether the live feed responded.

`ai wait` waits up to 300 seconds by default. `ai result` returns immediately. Read the JSON even on a nonzero exit.

| Exit | Meaning | Next action |
| --- | --- | --- |
| 0 | All requested tasks completed | Inspect the report and check results |
| 1 | A task failed or was interrupted | Inspect its state and any saved work |
| 2 | Invalid input or missing task | Check the exact IDs from the receipts |
| 3 | A worker needs input | Use `prefix+a` to open its tab, then resume waiting |
| 4 | `ai result` found unfinished work | Use `ai wait` with the same IDs |
| 124 | The wait timed out | The workers keep running. Wait again with the same IDs |

- `ai result` includes the child's explicit `summary`, saved Git comparison and latest review checks when available. A completed turn can still have failed checks. Missing evidence is null. Results survive review acceptance. Later turns in the same terminal do not replace the first result.
- The launcher asks each child to submit one short handoff via `ai report` on stdin before its final reply. Use `ai report --failed` for unsuccessful work. Reports are limited to 16 KiB and can finish a task when the listener is unavailable. A client without shell access may leave the summary empty. This is a local handoff, independent of the client's native subagent result channel.
- Private JSON files under `~/.local/state/rex/dispatch/` retain dispatch metadata, explicit reports, Git summaries and verification metadata. Keep secrets, logs and chat transcripts out of reports. Live excerpts stay in memory. Avoid treating child-provided text as commands.

## Retain or reclaim workers

The SketchyBar listener checks every 30 seconds. To keep a worker, select it in `prefix+a` and press **Ctrl+K**, or run `ai keep TASK_ID`. A follow-up turn observed after completion also keeps that terminal.

| First outcome | Earliest automatic cleanup |
| --- | --- |
| Accepted with Ctrl+X | Next sweep after verification ends |
| Success, parent fetched `ai result` | 1 minute after the first fetch |
| Success, result still uncollected | 30 minutes after completion |
| Failure with a saved report | 2 hours after completion |
| Active, blocked, interrupted, uncertain or missing a saved report | Retained. Inspect the task before accepting a delivery |

**Only the dispatched pane is targeted.** A visible worker, another pane in its tab, a changed owner, a running check or a background job blocks cleanup. A dispatch-created session can close once it is empty. A user session keeps its last tab. Branches, worktrees, uncommitted edits, dispatch results and pending reviews survive automatic cleanup. Use `prefix+w` to reopen a checkout. The closed terminal's scrollback is unavailable.

```bash
# Preview all tracked workers. Read action and reason for each task.
ai cleanup --dry-run

# Apply the same checks to all eligible workers or one exact task.
ai cleanup
ai cleanup "$first"

# Retain a worker before cleanup.
ai keep "$second"
```

Older receipts are marked `legacy` and excluded from automatic cleanup. For a specific old task, run `ai cleanup --legacy --dry-run "$first"`. Only after reviewing that exact ID, use `ai cleanup --legacy "$first"` in a terminal and confirm the listed IDs with `y`. The same safety checks and delays apply.

If a task stays at `launched`, use `ai status` with its exact ID. The tracker can recover a missed completion from a matching Rex process and a timestamped done event. A recovered result may lack a Git comparison. An idle prompt or missing status alone cannot prove completion.

## Claude Code roles

Claude Code also offers `/rex-agent Review my current changes in a background tab`. The skill follows the shared defaults for Claude workers. You can specify a branch, session label or installed Claude agent role. The same CLI works from other shell-capable clients.

```bash
# Same directory and uncommitted files, separate terminal and conversation.
ai dispatch claude --task-name project-review --dry-run
ai dispatch claude --task-name project-review <<'TASK'
Review the current changes. Report findings without editing files.
TASK

# Separate worktree. Use a Claude agent definition available in that checkout.
ai dispatch claude --branch feat/retries --agent backend-engineer --dry-run
ai dispatch claude --branch feat/retries --agent backend-engineer <<'TASK'
Implement retry handling and run the related tests.
TASK
```

- `--agent NAME` forwards a named Claude role to [Claude Code](https://code.claude.com/docs/en/sub-agents). Omit it for a general Claude session. Project-local definitions must exist in the selected directory. The launcher preserves client permissions.
- This starts a separate Claude process. Native Agent calls stay in Claude Code. They are not intercepted or duplicated. The calling conversation can collect handoffs by task ID through `ai result`. You can also follow work via `prefix+a` and `prefix+f`.

## Find an agent

Agent navigation requires Rex Remote Control and the macOS SketchyBar listener. Priority runs from permission requests to other blocked tasks, errors, unopened completions, running tasks and idle panes. Reverse cycling wraps around and keeps its order until membership or external focus changes. Use `prefix+l` to return after switching sessions.

Both `prefix+a` and `prefix+j` start a fresh floating terminal and read the current task list on every invocation. Enter or Esc ends the picker process. As the highlight moves in either picker, the right pane shows agent status, duration, the available public update and, for a local repository, the branch and change count. Highlighting a pending review in `prefix+a` shows its saved Git comparison and verification results even offline. Previewing leaves unread and acceptance state unchanged. Ctrl+/ toggles the preview. Enter focuses the selected pane. Esc leaves the queue unchanged.

Only transitions from active to done or idle during this listener session count as unopened. Successful jumps and dashboard clicks clear the flag. Manual session, tab and pane changes also count when Rex is in front. The listener checks the focused pane roughly once a second while unread completions exist. Brief visits between checks can be missed. Background tabs and preview rows stay unread. Starting another turn, changing owners, closing the pane or restarting the listener clears it too. The queue can exceed the three recent dashboard rows.

## Review a delivery

| Indicator in `prefix+a` | Meaning | What clears it |
| --- | --- | --- |
| 完成·未读 | A turn finished and has not been viewed | Focus the pane in foreground Rex, jump through the picker or click the dashboard |
| 待验收 | A delivery is saved for your review | Ctrl+X, inspect the selection and confirm with `y` |
| 待验收·未读 | Both apply | Visiting clears unread. The delivery stays until acceptance |

**Acceptance removes the selected review record and makes a dispatch worker eligible for cleanup.** Your files, branch and dispatch result stay intact. Press Ctrl+K first if you need the terminal. Acceptance runs no checks and makes no Git commit, merge or push.

In `prefix+a`, filter by project, task or public message. Ordinary idle and completed rows disappear after 30 minutes. Pending reviews remain until you accept them, even after a pane closes or the listener restarts.

- **Automatic** — the first completed turn of each `ai dispatch` task, including reviews with no code changes.
- **Manual** — press Ctrl+B on an ordinary turn, including follow-up work in a dispatched session.
- **Batch** — filter with Ctrl+P, mark reviews with Tab and press Ctrl+X. Inspect the list before confirming. Failed or interrupted checks are highlighted.

| Key in the overview | Action |
| --- | --- |
| Enter | Close this overview and activate the original live tab and pane in one step, including within the same session. An older review can reopen the same pane if the agent app and directory still match. The newer turn stays unread. If the agent has exited, Enter visits an existing terminal in the recorded Git checkout without creating a session or accepting the review. Missing or ambiguous destinations show an inline notice |
| Ctrl+G / Ctrl+N | Open Gitu / Neovim in the task directory and return to the overview on exit |
| Ctrl+T | Choose project checks or a custom command, then confirm with `y` to run in a Verify tab |
| Ctrl+V | View the latest verification results and the saved Git comparison for a pending review |
| Ctrl+D | Remove the selected task's linked worktree and close its associated Rex session. Keep the branch and pending reviews |
| Ctrl+K | Keep the selected dispatch worker open, including after acceptance |
| Ctrl+B | Add the selected turn to pending reviews. For running or blocked agents, queue it when that turn finishes |
| Ctrl+P | Toggle pending reviews only, keeping the search text |
| Tab / Shift+Tab | Mark or unmark individual rows for batch acceptance |
| Ctrl+X | Inspect the marked reviews or the current review, then confirm once with `y`. Enter cancels. Mixed selections and running checks block batch acceptance. A change during confirmation requires a refresh |
| Ctrl+R / Esc | Refresh with the current search / close |

To free a checkout, select one agent or saved review and press **Ctrl+D**. This uses the same [worktree removal flow](#manage-worktrees) as `prefix+w`. Save editor buffers first.

Removal leaves pending reviews available for inspection. Use Ctrl+X separately to accept them.

Ctrl+B applies once to the selected turn. Press Ctrl+R to refresh after completion. Until the review is saved, the listener keeps the mark and Git comparison in memory. A listener restart loses unsaved marks. You can still add a rediscovered idle pane without a Git comparison or known duration.

Commands run directly without shell expansion. Check the displayed directory before confirming. Verification does not automatically accept a review. If a pane is gone or has moved on to another turn, use the saved directory for inspection. An unavailable directory prevents local actions.

The listener stores pending metadata under `~/.local/state/rex/reviews/` with one private file per turn. It saves the block ID, app, directory, timestamps, duration and optional Git summary. Git metadata includes the worktree path, branch, commit IDs, counts and up to 60 changed paths. Patches and file contents are never stored. Titles and replies stay in memory. Older turns may therefore show only their project, time and path. Accepting removes the selected file. The panel can still read pending reviews when the listener is offline. Use `prefix+j` for all live panes and `prefix+d` for unopened completions.

### Run project checks

In `prefix+a`, select a pending review and press Ctrl+T. Enter selects all checks, a number selects one, `m` enters a custom command and `q` cancels. Review the directory and arguments, then type `y`. Checks run sequentially in a separate Verify tab that stays open for logs. A failed check does not skip later checks. Ctrl+C interrupts the batch. Reopen the overview or press Ctrl+R for progress. Ctrl+V shows the latest batch with per-check status, elapsed time and exit code. A rerun replaces this batch. The results describe the files at execution time, which may have changed since the agent finished. Use Ctrl+X separately to accept.

The primary checkout at `~/.dotfiles` includes Rex tests and a Nix flake check by default. Other projects prompt for a custom command unless configured. To define presets, create the local file `~/.config/rex/worktree-checks.json` using absolute primary checkout paths and arrays of executable arguments. Replace the example path with your project root.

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

## Manage worktrees

Press `Ctrl+q`, then `w`, or run **Git: Manage Worktrees** in the Rex palette. Each invocation opens a fresh fzf panel for the current repository. The current checkout (●) and other worktrees appear first, followed by local and remote-tracking branches. Move the highlight to preview Git status on the right, grouped by conflicts, staged, unstaged and untracked paths. Branches without a checkout show their latest commit. Ctrl+/ toggles the preview. Fetch separately to update remote refs. Search or select a branch immediately while Git and agent details load in the background. The same panel fills in changes, ahead/behind counts and Rex agents matched by their foreground directory, keeping the query and selection. Ctrl+R reads a fresh branch list. Git actions remain available if the SketchyBar listener is offline.

| Key | Action |
| --- | --- |
| Enter | On the current checkout (●), close the panel and stay in the same tab. For other branches, open or create the checkout and switch to its Rex session |
| Ctrl+N | Name a new local branch based on the selected commit and open its worktree |
| Ctrl+G | Run Gitu in the selected checkout and return to the panel on exit |
| Ctrl+I / Tab | Review the target and command, then type `yes` to run it in a separate Init tab. The current checkout uses the invoking session |
| Ctrl+D | Remove the highlighted worktree and close its matching Rex session. Keep the branch and local commits |
| Ctrl+R / Esc | Refresh with the current query / close |

Initialization is opt-in. Enter a command when prompted or save an argument list under the absolute primary checkout path in `~/.config/rex/worktree-init.json`. For example, `{"/Users/me/app":["pnpm","install","--frozen-lockfile","--ignore-scripts"]}`. Rex starts the command directly without shell expansion and keeps the tab open for logs. Use an absolute executable path if it is missing from Rex's PATH. Avoid secrets in arguments.

**Ctrl+D in either picker** removes a clean, idle worktree immediately. Rex closes the associated session automatically, ending all its terminals and processes, including retained workers. Save editor buffers first. If there are staged, unstaged, untracked or ignored files (including `.env`), active agent tasks or unavailable agent status, a single prompt lists the risks. Press `y` or `Y` once to proceed immediately without Enter. Any other key cancels. Local commits remain on the branch even without a remote.

Rex verifies live terminal directories and session membership even if the session was renamed or its cached ID expired. When a saved review’s checkout has moved, the overview checks the original terminal, branch and commit history. Check the old and new paths and session before confirming. If Rex cannot verify the move, select the current worktree in `prefix+w`.

When an agent runs from the primary repository root but its terminal still reports the linked worktree, Ctrl+D verifies the terminal path and session membership. The same confirmation warns that closing the session will also stop the process running at the primary root. The primary checkout stays intact.

Removal protects the primary and current checkouts, `main`, `master`, detached HEADs, locked worktrees and the invoking session. A missing working directory in an unrelated session, such as a login pane, does not block removal. Multiple matching sessions, unrelated panes or unknown directories in the target session, and an unverifiable checkout still block removal. Git removal runs first so a Git failure leaves the session open. If the session has already closed, only the worktree is removed.

For example, picking `feature/login` from the main checkout of `app` opens a shell in `app/.worktrees/feature~login` and switches to `app-feature/login`. New worktrees are direct children of the primary checkout’s `.worktrees` directory. Each slash becomes `~` in the directory name only. Git forbids `~` in branch names. A remote-only branch creates a local tracking branch. A conflicting upstream stops the operation.

Already checked out branches use their existing directory, including the main checkout. Selecting the current checkout from any subdirectory keeps your session regardless of its name or cached ID and leaves `prefix+l` history unchanged. When returning from a linked worktree to the primary checkout, Rex first checks the original project session, even if the branch cache is empty or points to a duplicate. It verifies a tiled terminal’s Git root before switching. A uniquely matching custom session also works. If multiple custom sessions match, use `prefix+f`. Linked checkouts reuse their cached session under the expected label.

New checkout paths are ignored locally via Git's `info/exclude` when needed. The helper leaves tracked ignore files alone. It never forces a checkout or overwrites an occupied destination. Session IDs are cached by checkout path in `~/.cache/rex-worktrees/`.

## Setup and updates

1. Install the clients you use. Enable Remote Control in Rex Settings → General.
2. After changing the managed configuration, follow the [rebuild instructions](../README.md#daily-rebuild-workflow). Edit `.config/rex/init.lua` in the repository. The deployed file is read-only.
3. Press `prefix+r` to reload Rex. After listener changes, [restart the SketchyBar listener](../README.md#rex-agent-activity). Review new hooks and start a fresh client conversation.

### Task titles and client rules

In a Rex terminal, run `~/.local/bin/rex-title '优化工作区切换动画'` to name the current pane and, if focused, its tab. The session keeps its repository name. SketchyBar prefers the pane label over the terminal title. A custom label protects that pane or tab independently. Reset it to the Rex default to allow automatic naming again.

After a rebuild, start a fresh agent conversation. Codex, Grok and OpenCode use a managed section in their existing configuration directories (`~/.codex/AGENTS.md`, `~/.grok/AGENTS.md`, `~/.config/opencode/AGENTS.md`). Claude imports the shared rule. Cursor CLI receives it at session start and on each prompt through `beforeSubmitPrompt`, including resumed chats. If Cursor sets a terminal title without calling the helper, the SketchyBar listener mirrors that title to the pane and focused tab when the title owner matches the Cursor process. Manual labels and explicit helper titles take priority. Review new hooks in Cursor. If you install Codex, Grok or OpenCode later, run `~/.local/bin/rex-title --install-rules`. The agent chooses a short Chinese title when the goal changes. This depends on instruction following and shell access. The helper makes no model requests and reads no transcripts. It changes Rex labels only, leaving each agent’s own chat history untouched.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| A shortcut does nothing | Release Ctrl after Ctrl+Q. Use the panel shortcuts directly once the picker opens. |
| A session is missing from `prefix+a` | Try `prefix+j` for older idle agents or `prefix+Shift+f` for sessions across connected hosts. Check that Rex is running. |
| The picker says 监听器离线 or 无法读取 AI 任务 | Run `sketchybar --query rex.agents` and inspect `~/Library/Caches/sketchybar-rex/listener.log`. See [activity setup](../README.md#rex-agent-activity). |
| A worker is blocked | Open the worker tab in `prefix+a`. Check login, trust, permission requests or a pending question. |
| `ai wait` timed out | Run `ai status` with the same full ID, then wait again. Relaunching could run the task twice. |
| `ai status` is empty | Pass the exact receipt ID. The default list is scoped to the parent block or, outside Rex, the launch directory. Interactive launches have no dispatch ID. |
| Changes are missing in a new worktree | The new branch starts from a commit. Use a shared session to review edits that are still uncommitted. |
| Worktree cleanup is blocked | Check for protected branches, locks, changed checkout identity or ambiguous terminal ownership. See [cleanup protections](#manage-worktrees). |
