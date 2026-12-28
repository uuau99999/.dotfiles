# Hammerspoon and Spaceman

## Hammerspoon

- Keep `.hammerspoon/` intact. Spaceman does not replace these bindings.
- `alt+A` Cursor, `alt+B` Brave, `alt+C` Chrome, `alt+I`/`alt+R` Rex, `alt+W` WeCom, `alt+S` Spotify, `alt+Q` QQMusic, `alt+Y` YouTube Music, `alt+N` Notes, `alt+Z` Telegram, `alt+D` WeChat DevTools, `alt+E` Simulator
- Auto input method switching (`input-source.lua`); `ctrl+cmd+.` shows focused app path / name / IME
- Auto-resize on app launch via Raycast `alt+m` is currently disabled (`autoResizeOnLaunch = false` in `init.lua`) because a window manager can place windows and it added switching lag
- Do not enable Spaceman named workspaces `A`–`Z`: those register `Option+letter` and would steal the Hammerspoon launchers

## Spaceman

- macOS tiling WM from [anomalyco/spaceman](https://github.com/anomalyco/spaceman). Apple silicon, macOS 14+. Not in nixpkgs; installed as Homebrew cask `anomaly-spaceman` (never bare `spaceman`, which is a different Spaces utility)
- `writableSpacemanConfig` runs after `linkGeneration` removes the legacy symlink. It seeds `~/Library/Application Support/Spaceman/config.toml` from `.config/spaceman/config.toml` only when absent. Keep the live file writable for Settings and CLI rules. Never manage it via `home.file`. Template changes only affect fresh installs.
- After rebuild: grant Accessibility, then `open /Applications/Spaceman.app`. Confirm bundle id `anomaly.spaceman`
- Do not run Spaceman together with AeroSpace, yabai, or another tiling WM. Keep the yabai brew disabled; yabai config files may still be deployed
- Named workspaces `A`–`Z` stay off so Hammerspoon `alt+letter` launchers keep working
- Spaceman uses explicit bindings only (`defaults = false`). Plain `alt+letter` chords are omitted because Rex and herdr use them. Directional focus is `alt+ctrl+h/j/k/l`. `alt+shift+h/j/k/l` still move tiles
- Layout shortcuts: `alt+ctrl+f` fullscreen layout, `alt+ctrl+shift+f` float/retile
- Explicit numbered workspace shortcuts remain `alt+1`…`alt+0` / `alt+shift+1`…`alt+shift+0`; `alt+tab` is back-and-forth
- Spotify and QQ Music float via `[[rules]]`. Keep workspaces 1–10 assigned to `main` with `per_display_workspaces = false`. Update both the template and existing writable config when changing routing

- Validate: `spaceman config-check "$HOME/Library/Application Support/Spaceman/config.toml"`

### CursorUIViewService monitor

- `nix/apps/spaceman.nix` runs `.config/spaceman/cursor_ui_monitor.py --apply` as a per-user LaunchAgent at load and every 1,800 seconds. Without the flag the script only prints a diagnostic.
- Count all CoreGraphics records owned by the exact launchd PID, including offscreen windows. Verify the UID and Apple executable path. Do not target the Cursor editor or match process names by substring.
- Above 1,000 records, poll HID idle time every minute within this cycle. Require at least 300 idle seconds and recheck count, identity and idle time before TERM and any KILL fallback after three seconds. Start the registered job if necessary and verify its replacement. Fail closed on probe errors.
- Logs rotate at 1 MiB with three backups under `~/Library/Logs/cursor-ui-monitor.log`. Never log window titles or input data.
- Run `python3 -B -m unittest discover -s tests -p 'test_cursor_ui_monitor.py'` and the read-only command in the README. Use mocks for restart paths.

For workspace indicators see [SketchyBar](sketchybar.md). Hammerspoon reloads on Lua saves via its path watcher.
