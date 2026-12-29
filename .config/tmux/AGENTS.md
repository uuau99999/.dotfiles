# tmux and session discovery

- Prefix: **`C-q`**
- Theme: Tokyo Night (TPM) + Catppuccin status modules (Catppuccin tree is Nix-vendored under `~/.config/tmux/plugins/`)
- Plugins via TPM: tpm, tokyo-night-tmux, tmux-floax, tmux-cpu, tmux-nerd-font-window-name
- Session picker: `prefix + f` → `tv sesh` popup; `prefix + l` → last sesh
- Helper scripts: `tmux-sessionizer`, `tmux-fzf`, `tmux-clear`, `tmux-cht.sh`, `tmux-tldr`, `tmux-lastsession`, `tmux-preview`

- Shell aliases: `p` / `f` / `x` wrap sessionizer / fzf / clear

## Shared sessionizer

- `tmux-sessionizer` is dual-mode: default is tmux (zsh alias `p`, `tmux-fzf` fallback).
  `--rex` or a Rex terminal (`REX_BLOCK`) uses Rex sessions instead: repo basename as the label, plain shell on create, then `rex -C <client> do session.select`.
  Remote Control must be on.
  Repository discovery walks the `~/.tmux-repo` roots at depth 0-2 with bash globs, pruning nested repos, without forking `test` per directory.
  `--rex-launch` passes the original block ID to `ai` after setting up PATH. Ordinary tab and split launches leave switch history alone. For isolated worktrees, pass the source session through `REX_LAUNCH_SOURCE` and let `--rex-select` switch to the first newly prepared session by ID using the shared history path.
  `--rex-overview` passes the source session via `REX_LAUNCH_SOURCE` to protect it during Ctrl-D removal.
  `--rex-worktrees` passes the initiating session ID as `REX_LAUNCH_SOURCE` for initialization in the current checkout. Share client selection and switch history with the session and project pickers. Empty output skips switching and history updates on cancellation or selection of the current checkout.
  `--session-id` from Lua skips the `rex whoami` lookup.

Read the [Rex picker rules](../rex/AGENTS.md) for Rex mode. Check syntax with `bash -n .config/tmux/tmux-sessionizer` from the repository root. Verify tmux reload with `prefix+r`.
