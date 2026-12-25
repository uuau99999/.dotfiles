# herdr

- Config + scripts live in `.config/herdr/`
- Deployed as **read-only** symlinks — herdr cannot write `config.toml` at runtime
- Aliases: `an`/`ap` cycle agent panes; `tn`/`tp` cycle tabs
- `herdr-cycle-agent.sh`: if any other agent is `blocked` (needs input/approval), jump to the nearest one in direction; otherwise normal next/prev. Current focus is excluded so a sole blocked agent does not trap the cycle. No local seen file — herdr’s own status model covers that.
- Workspace fzf/clear previews use `herdr pane read --source visible` on a representative pane

## Plugins

- Plugin: [herdr-auto-title](https://github.com/kryptamine/herdr-auto-title) (`herdr.auto-title`), pinned with `herdr plugin install kryptamine/herdr-auto-title --ref v0.8.0 --yes`. Checkout lives under `~/.config/herdr/plugins/` (herdr-managed, not `home.file`)
- Auto Title needs Herdr **0.8.2+**.
  After a Homebrew herdr upgrade, the old server keeps running until `herdr server stop`; plugins and `plugin_action` keybindings start on the next server.
  Restart the plugin in-place with `prefix+a` or `herdr plugin action invoke herdr.auto-title.restart` (not `prefix+R`, which is `reload_config`)
- Plugin: [herdr-floax](https://github.com/Tyru5/herdr-floax) (`herdr-floax`), pinned with `herdr plugin install Tyru5/herdr-floax --ref d6b283110c2e455fb3782595549895a840585e2b --yes`.
  Cargo build needs **rustc 1.88+** (`rustup update stable`) and Apple `clang` on this machine (`CC=/usr/bin/clang`), because Nix `gcc` fails with `library not found for -liconv`.
  Toggle with `prefix+m` (`herdr-floax.toggle`); plugin default `prefix+f` is already herdr-fzf.
  Do not run `install-keybinding.sh` against the HM-managed `config.toml`.
  Optional size/hint: `~/.config/herdr/plugins/config/herdr-floax/floax.conf`.
  Session persistence uses `tmux -L herdr-floax` when dtach/abduco are absent
- Plugin: [terminal-browser](https://github.com/zenbu-labs/terminal-browser) (`zenbu-labs.terminal-browser`), pinned with `herdr plugin install zenbu-labs/terminal-browser/herdr-plugin --ref v0.9.0 --yes`.
  Plugin build runs the official installer into `~/.local/share/terminal-browser` + `~/.local/bin` (already on zsh PATH).
  Open a right split with `prefix+u` (`zenbu-labs.terminal-browser.open-split`).
  Needs Herdr **0.8.2+** and a Kitty-graphics terminal (Ghostty).
  Browser quit is `ctrl+q`, same as the herdr prefix — send it twice or use `ctrl+c` if prefix mode eats the first.
  Run `terminal-browser setup` if trackpad/input capture was skipped

- Claude/Codex/Grok integrations are already installed; Auto Title uses those transcripts when present

## Persistent popups

- Yazi: `prefix+y` runs `herdr-yazi` in a 90%×90% popup.
  Yazi lives in a private tmux server (`tmux -L herdr-yazi`, config `herdr-yazi.tmux.conf`, prefix `C-q`).
  The popup consumes every key, so the same chord inside the popup is a tmux `detach-client`: the popup closes and Yazi, including nvim opened from it, keeps running.
  The next `prefix+y` attaches to that session.
  `q` in Yazi still quits Yazi and the session ends; the following `prefix+y` starts in `HERDR_ACTIVE_PANE_CWD`.
  Press the prefix twice to send `ctrl+q` into Yazi or nvim.
  Shell `yy` (cd-on-exit inside the current shell) is unchanged
- Neovim: `prefix+n` runs `herdr-nvim` in a 100%×100% popup.
  One session per focused workspace on a private tmux server (`tmux -L herdr-nvim`, config `herdr-nvim.tmux.conf`, prefix `C-q`).
  The workspace id comes from `herdr workspace list` (`focused == true`), not `HERDR_WORKSPACE_ID`.
  The popup consumes every key, so the same chord inside the popup is a tmux `detach-client`.
  The next `prefix+n` in that workspace attaches; another workspace gets its own Neovim.
  `:qa` ends only that session, and the next launch starts in `HERDR_ACTIVE_PANE_CWD`.
  A workspace Herdr no longer lists has its session killed on the next launch.
  Press the prefix twice to send `ctrl+q` into Neovim.
  Herdr always draws a 1-cell popup border; `theme.custom.panel_bg = "reset"` makes that frame use the terminal background so it matches transparent Neovim (Ghostty opacity 0.6).
  Shell alias `v` is unchanged

- Edit in-repo, then rebuild
