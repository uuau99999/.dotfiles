# SketchyBar

Applies to `.config/sketchybar/`, `nix/apps/sketchybar.nix` and the Rex listener tests. See [Rex](../../.config/rex/AGENTS.md) for picker actions and [Spaceman](desktop.md) for workspace routing.

## Display and item order

- SketchyBar uses `display=main`.
- Keep the left items in order: Apple, Spaceman, front app.
- Right items lay out from the right edge in insertion order; source media between memory and Rex so the cover and song sit just right of the agent capsule (add `media.cover` before `media.name` to keep title-then-cover order).
- Use `media.name` padding_left=8 and `media.cover` padding_right=13 so the widget keeps clear gaps from the capsule and memory; keep `mem` at a fixed width of 72 so its percentage updates do not shift the media and Rex items.

## App icons

- All app ligature fields use `Dotfiles Icons:Regular`. Keep labels and numeric counts in their existing text fonts. Grok Bot uses `:grok_bot:`, while Grok Build uses `:grok:`.
- `nix/assets/app-icons/base.ttf` is [sketchybar-app-font v2.0.58](https://github.com/kvndrsslr/sketchybar-app-font/releases/tag/v2.0.58) with its upstream CC0 text in `LICENSE.base`. The base may log two extra post table bytes during decoding. Keep it immutable. The local Rex and Grok Bot silhouettes follow the installed app icons.
- Add or replace `svg/<token>.svg` using lowercase ASCII letters, digits, underscores or hyphens, starting with a letter. Use plain path elements with only a d attribute, opposite contour winding for holes and no inherited styling or transforms. Check the result at 16 pt.
- Build and verify as described in the README. The builder fits each viewBox to 1000 units, preserves existing ligatures and advances, and tests concatenated glyphs with HarfBuzz. It checks plugin tokens and compares the rebuilt bytes in `--check` mode.
- Check workspace aliases with `bash .config/sketchybar/plugins/icon_map.sh 'Grok Bot'`. After loading, query the workspace label and Rex icon fonts. A new font family allows rollback by reloading an older config.

## Workspace indicators

- `plugins/spaceman.py` polls `spaceman ctl debug` once per second and on events, supplements live windows with bound slots and floating entries from Spaceman’s `workspace-state.json` (0.3.11 omits parked tiles from debug), selects the main display by ID, and caches state in `~/Library/Caches/sketchybar-spaceman`.
- Use ordinary items, independent of macOS Spaces.
- Verify with `sketchybar --query spaceman.1` and `spaceman workspaces list`

## Media controls

- `media.play` polls `media-control get` once per second.
- Use the `playing` boolean for the action icon.
- Use item-local mouse enter/exit events only.
- Center the popup on title entry and right-align it on cover entry.
- Preserve its anchor while crossing to the buttons.
- Playback and track changes must not open it.
- `media.sh` records the last active playback timestamp in `~/Library/Caches/sketchybar-media/last_played` and hides `media.name` and `media.cover` after 300 seconds without playback; the 3-second timer restores them when playback resumes.

- SketchyBar metadata polling depends on Homebrew `nowplaying-cli` in `nix/darwin.nix`. Version 2.1.0 works on macOS 26.5.1. Version 1.2.1 returned null during playback.

## Rex listener and titles

- Run full Rex scans off the event loop with bounded concurrency. Inspect only affected blocks when IDs are available. Merge on the listener thread, discarding stale results for changed or removed blocks. Preserve newer titles and early hooks. Run `python3 -B -m unittest discover -s tests` after changes.

- `items/rex.sh` adds the Rex capsule beside the media widget and memory usage.
- `plugins/rex_agents.py` reads the bundled Rex CLI with `--autostart=false`, subscribes to `events --all --json` and reconciles `program_status` every minute.
- Prefer explicit pane labels.
- When the unnamed Claude status is done or idle, ignore named working records from the same PID in both events and scans. Keep blocked and error records eligible and preserve jobs with unknown or different owners.
- Read terminal titles via `block call title` and `title_changed`, with the status title as fallback.
- Use the rotating block ID for the capsule title and click target, falling back to the session name and reserving space for the status before truncating.
- Keep the title alongside the latest public assistant excerpt until Rex ends the task.
- Never replace it with a generic tool label.
- Bound transcript reads to the current session tail and stop at turn boundaries.
- Skip user, reasoning and tool records.

## Rotation and notifications

- Keep `ACTIVE_WIDTH` fixed at 420 during active rotation and use compact completion and idle layouts.
- Prioritize new blocked panes and rotate the waiting subset every three seconds.
- Keep working panes accessible via ten-second manual scroll selection.
- Pause automatic cycling on hover.
- Remove completed panes immediately from the capsule.
- Show a separate three-second completion notice when the last active agent reports `done` or `idle`.
- Cancel it on new activity.

## Dashboard

- Load `items/memory.sh` and leave the CPU helper, CPU widgets and weather disabled.
- Keep `ACCENTS` in sync with `APPS` and the idle slots in `items/rex.sh`.
- The `rex.summary` bracket groups idle counts by agent in reverse SketchyBar insertion order.
- On hover use the Rex app’s current session and its active window’s focused block to mark the selected row.
- Use `LOGOS` with a full-name fallback in `rex.row.N`.
- Pair `rex.title.N` and `rex.message.N` with their header for hover and clicks.
- Keep idle rows collapsed by default.
- Check popup item registration on `rex.summary` before enabling the expanded dashboard.
- Count sessions by ID and render compact idle panes below the fold.

## Completion history and clicks

- The `mac-history` lock capability enables `prefix+l`. Keep the shortcut sender ahead of dashboard imports. Serialize jumps on a dedicated worker. Consume completed samples before jumping and discard unfinished ones. Pause sampling until queued jumps finish. Keep up to 64 distinct host-qualified session IDs in memory across event stream reconnects. Check the foreground source and show the cached session object by ID. Resolve the live list only on failure and recheck the source before retrying. A listener restart clears this history.
- The listener advertises overview-v2 in its lock file after acquiring exclusive ownership. Send the legacy two-field pick to older listeners. Extended overview picks include the source session, picker block and selection key. Close only the invoking single-block floating agent-overview layer if still present. Retain the source ID for switch history after picker exit. Recheck review identity before focusing. A visit to the same block, app and directory after a turn change preserves the newer completion’s unread state. If the original agent is offline, the picker can directly visit an existing tiled pane matching the recorded checkout through rex-worktree. Recheck session identity before focus and preserve review and unread state.

- While unread completions exist, probe the foreground Rex session and its active window’s focused block off the listener loop. Apply a result only to the same block and completion timestamp. Background apps, inactive windows and picker highlights never acknowledge tasks. Preserve a newer turn on an older review visit until focus moves away. Keep recent rows and review files intact.
- Discard a pane’s previous completion and toast count on new work, blocked state, owner change or removal.
- Use the same filtered records for completion rows and click targets.
- Retry empty bar queries during reload without discarding Rex state.
- Keep the recent rows in fixed columns with titles in icon and right-aligned monospaced durations in label.
- Keep the latest completion per block ID in memory, newest first, with titles and elapsed times for up to three distinct panes.
- Bind each click script to the full block ID, keep row order stable while hovering, and explicitly focus an inactive target window before selecting the session with the macOS client. An inactive window can remember a focused pane.

## Dispatch tracking

- `plugins/rex_dispatch.py` shares private state with the launcher under `~/.local/state/rex/dispatch/`. Only update pre-registered block IDs. Match the expected app and first active owner. A missing pane, owner replacement or unobserved exit is not evidence of success.
- Record state transitions and numeric progress. Join live excerpts in memory only. The first completed dispatch turn creates an automatic review, including tasks without file changes. Wait for the worker to attach the review key and available Git summary. If an explicit `ai report` finalizes a task without an observed turn, publish its review using the launch directory and no Git comparison. Match check updates by exact block, review key and status timestamp. Freeze the outcome across later turns and acceptance.
- The child may submit a separate, explicit report. Never persist public hook excerpts, prompts, command lines, transcripts or check output in dispatch files. Keep tracking independent of the review queue and tolerate missing or malformed dispatch state.

- Missed starts can be recovered from a timestamped native done event matching the launch PID and client. A missing baseline means no Git totals. Query reconciliation must recheck the receipt under lock. Passive idle, process exit and listener disconnect never establish success.
- Schedule cleanup off the UI loop every 30 seconds. Never sweep legacy terminals automatically. Require a saved report and review or explicit acceptance. Wait one minute after parent collection, 30 minutes after uncollected success or two hours after reported failure. Acceptance skips the delay. Mark later work as kept. Match the exact owner, turn, session, window and lone pane. Skip active checks, foreground or background work, visible targets and ambiguous state. Only remove dispatch-owned sessions after a fresh empty window list. See [user rules](../rex.md#retain-or-reclaim-workers).
- `ai keep TASK_ID`, `--keep` and overview Ctrl-K protect the worker. Main tabs always survive cleanup. Test the cleanup path using temporary state and an isolated Rex endpoint.

## Pending reviews

- `plugins/rex_reviews.py` keeps a separate queue from unread and recent completions. Capture the local working directory asynchronously on entry to working or blocked. Keep the latest ordinary turn's comparison in memory only. Save one private file under `~/.local/state/rex/reviews/` by atomic rename for dispatch completions or explicit Ctrl-B requests. A request during working or blocked applies only to the same owner's current turn. A request after completion uses the original snapshot. Serialize requests with the worker and never recreate an accepted file. An idle pane discovered after restart has no reliable baseline or duration.
- Persist only block ID, app, directory, completion time, duration, status timestamp, optional Git metadata and the latest verification batch metadata. Keep titles, public replies, commands and output out of storage. Clear live associations on owner change, new work or removal without deleting earlier reviews.
- `plugins/rex_changes.py` samples HEAD, branch, status and dirty path metadata in the review worker. Keep the baseline in memory. Persist only worktree path, branch names, commit IDs, counts, comparison flags and up to 60 relative paths with change labels. Never store file contents, patches or commit messages.
- Compare net worktree changes against the initial HEAD. Never attribute concurrent edits to a specific agent. Exclude pre-existing dirty paths from line totals, flag observations starting mid-turn, and degrade to a review without totals on errors. Ctrl-V renders saved data without calling Git.
- `plugins/rex_checks.py` runs only explicitly confirmed checks. Pass argv through a private one-shot local socket. Keep logs in the Verify terminal. Store only labels, directory, start time, elapsed times, statuses, exit codes and active worker PID. Detect interrupted workers. Serialize atomic updates with acceptance. Never recreate an accepted review or write results to another turn in the same pane.
- Match user presets by primary Git checkout and execute in the selected checkout. Keep custom commands in the original task directory. Never auto-accept a review after verification or execute checks from the listener.
- Preserve the first seven fields on `tasks.sock`. The optional eighth field identifies a saved turn or its native status timestamp for restart matching. Fields nine through eleven carry a per-turn token, review request flag and owner PID for hook-only completion matching. Ctrl-B sends the block ID and token to `events.sock` and receives a private datagram reply. Reject expired tokens without changing focus or unread state. Never attach a newer reply to an older review by block ID alone.
- Highlight previews read live state from the task socket. Join a saved review to an excerpt only through the exact completion match in rex_reviews.combine. Render saved Git and check data offline without querying a reused terminal, acknowledging a completion or accepting a review.
- Overview Ctrl-D uses the review directory and saved Git identity or a live pane directory. Only live selections can resolve a primary-root process via the selected terminal’s verified linked checkout. If a saved root is missing, let rex-worktree verify the original block, branch and commit ancestry before offering the relocated checkout for confirmation. Never infer a move from a branch name alone. Both pickers delegate removal to rex-worktree. Use task IDs and turn tokens to detect new work during confirmation. Keep pending reviews and dispatch receipts intact.
- Only explicit acceptance removes a file. Show failed and interrupted verification in the overview. Confirm exact review IDs once, reject batches with running checks and recheck every selected record under the verification lock before removing any files. Keep the queue accessible from `prefix+a` if the listener is offline. Use temporary directories for review tests.

## Layout and transitions

- Keep the static logo in the app-font icon and the spinner and digits together in the monospaced OpenMono Nerd label to prevent layout jitter.
- Choose black or white by capsule background contrast.
- Swap opposite foregrounds and their backgrounds together.
- Place `rex.duration` before `rex.agents` on the right for a separate right-aligned completion timer.
- Keep the dark summary bracket visible from completion through idle.
- Reveal idle counts from zero width in sync with the main item.
- Animate only changed widths and colors.
- Spinner ticks must leave transitions alone.

## Popup registration and verification

- Host the Rex popup on the `rex.summary` bracket with `popup.align=center` so it centers over the full capsule in active, completion and idle states; `rex_agents.py` toggles `popup.drawing` on `rex.summary`, while its serve loop reads `script` from `rex.agents` and popup `items` from `rex.summary`.
- Keep one listener per user via the lock in `~/Library/Caches/sketchybar-rex`.
- Only count recognized agent apps, never capture terminal text.
- Verify `rex.agents`, `rex.summary` and `rex.row.0` with `sketchybar --query`.

## Hook installation and public messages

- Darwin-only `nix/apps/sketchybar.nix` deploys `plugins/rex_activity.py` as executable `~/.local/bin/rex-activity`.
- After `linkGeneration`, run its idempotent `--install` via Home Manager to merge local Codex, Claude, Grok and Cursor hooks and register the OpenCode TUI plugin.
- Use only public assistant text for Cursor and public response events for OpenCode excerpts.
- Cursor and Grok submit hooks send lifecycle metadata only. On session start and prompt submission, give the main Cursor conversation its `cursor` host key and the shared subagent rule. Outside Rex, deliver these instructions without sending activity or reading transcripts.
- Without native status, match Rex foreground processes and ancestors by executable or private runtime path, never generic agent/node names.
- Track working and completion by process and hook session, clear on exit.
- Preserve the Cursor fallback public excerpt across stop for the completion notice and popup.
- Clear it on the next prompt.
- Never subscribe to thought events.
- Grok may import other clients’ hooks, so suppress duplicate reporting.

## OpenCode and hook routing

- OpenCode v2 loads the `rex_opencode` directory from `cli.json`, while v1 uses `tui.js` in existing TUI settings.
- Filter by the selected TUI session to support shared servers.
- Preserve unrelated settings and skip symlinks.
- Never auto-trust hooks.
- Route activity by `REX_BLOCK` and app, match session and tool IDs for cleanup, and prefer native Rex state and completion whenever available.
- Keep excerpts in memory and never forward raw hook payloads.

## Cursor ownership and recovery

- Ignore Cursor subagent hooks and reject mismatched CLI PIDs even when REX_BLOCK matches.
- For legacy packets and cache recovery check store.db ownership with lsof without reading its contents.
- Reconcile missed stops only from a matching main transcript ending in a fresh `turn_ended` record.
- Cursor tool hooks also extract public assistant text from the matching agent-transcripts JSONL tail.
- Stop at the latest user record and preserve lifecycle events if no excerpt is available.
- Cache only running Cursor block IDs, PIDs, session IDs and start times in cursor-running.json.
- Restore on exact block and PID match.
