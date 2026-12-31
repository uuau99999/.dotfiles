# tmux and session discovery

- Prefix: **`C-q`**
- Theme: Tokyo Night (TPM) + Catppuccin status modules (Catppuccin tree is Nix-vendored under `~/.config/tmux/plugins/`)
- Plugins via TPM: tpm, tokyo-night-tmux, tmux-floax, tmux-cpu, tmux-nerd-font-window-name
- Session picker: `prefix + f` → `tv sesh` popup; `prefix + l` → last sesh
- Helper scripts: `tmux-fzf`, `tmux-clear`, `tmux-cht.sh`, `tmux-tldr`, `tmux-lastsession`, `tmux-preview`

- Shell aliases: `p` / `f` / `x` wrap sessionizer / fzf / clear

## Shared sessionizer

- `nix/home.nix` deploys `.local/bin/sessionizer` to `~/.local/bin/sessionizer`. It is dual-mode: default is tmux (zsh alias `p`, `tmux-fzf` fallback).
  `--rex` or a Rex terminal (`REX_BLOCK`) uses Rex sessions instead: repo basename as the label, plain shell on create, then `rex -C <client> do session.select`.
  Remote Control must be on.
  Repository discovery walks the `~/.tmux-repo` roots at depth 0-2 with bash globs, pruning nested repos, without forking `test` per directory.
  `--rex-launch` passes the original block ID to `ai` after setting up PATH. Ordinary tab and split launches leave switch history alone. For isolated worktrees, pass the source session through `REX_LAUNCH_SOURCE` and let `--rex-select` switch to the first newly prepared session by ID using the shared history path.
  `--rex-overview` passes the source session via `REX_LAUNCH_SOURCE` to protect it during Ctrl-D removal.
  `--rex-worktrees` passes the initiating session ID as `REX_LAUNCH_SOURCE` for initialization in the current checkout. Share client selection and switch history with the session and project pickers. Empty output skips switching and history updates on cancellation or selection of the current checkout.
  `--session-id` from Lua skips the `rex whoami` lookup.
  Keep per-client remote snapshots private. Commit each successful host before emitting its first row. Preserve stable host order and a failed host’s old rows. Replace changed files atomically. Cache local rows in Rex order and reapply picker history without waiting for a live list. Notify only the invoking fzf via its private Unix socket after the initial load. Use reload-sync with the latest local and remote rows. Never wait for warm probes on Enter or Esc. Test with `tests/test_rex_sessions.py`.
  Use the shared SSH path only for an exact single ssh://alias endpoint with ControlMaster auto and the per-alias ~/.ssh/control/%n-%C path. Keep the initial ProxyJump process independent of the floating terminal. List, preview and select through the same helper. Pass only validated tokens to the remote shell and discard failed SSH output before native fallback.
  `--rex-sessions --picker-client ID` resolves the invoking app on the source server. For remote rows (`🌐 host@session`), match the app label on the target and route preview and selection through that host with autostart disabled. Preserve local picker-pair on remote jumps. Keep the native Cmd+K fallback for missing routes.

Read the [Rex picker rules](../rex/AGENTS.md) for Rex mode. Check syntax with `bash -n .local/bin/sessionizer` from the repository root. Verify tmux reload with `prefix+r`.
