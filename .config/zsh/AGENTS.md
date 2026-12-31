# Zsh

- home-manager writes **`~/.zshrc.home-manager`** (read-only store symlink), not `~/.zshrc`.
- **`~/.zshrc` is a regular writable file** so CLI installers can append to it. It sources `~/.zshrc.home-manager`.
- Suffix aliases: typing `file.md` or `file.markdown` runs `mdd`. `.env` / `.html` / `.css` / `.toml` still open with `bat`.
- Template: `.config/zsh/zshrc` (deployed to `~/.config/zsh/zshrc` as a copyable reference).
- First activation: if `~/.zshrc` is missing (or still an HM symlink), bootstrap it and prepend the source line. Existing `~/.zshrc.local` is copied in when present.
- Machine-local customizations belong in `~/.zshrc`. Do not re-manage `~/.zshrc` via `home.file`. The old `~/.zshrc.local` path is no longer sourced by Nix.

## Startup

- Startup: nix-darwin sets `programs.zsh.enableGlobalCompInit = false` and `promptInit = "autoload -U promptinit && promptinit && setopt prompt_sp"` so `/etc/zshrc` skips compinit and the suse prompt theme; oh-my-zsh runs compinit and starship sets PROMPT.
  `.zshenv` sets `ZSH_DISABLE_COMPFIX=true` (skips compaudit over trusted Nix fpath entries) and only runs `fnm env` for non-interactive shells, since interactive shells get `--use-on-cd` from `~/.zshrc.home-manager`.
  `~/.zshrc` derives `DOCKER_HOST` from `${TMPDIR%/}/podman/podman-machine-default-api.sock` instead of spawning `podman machine inspect` each shell.
  Do not reintroduce duplicate compinit, prompt suse, fnm env duplication, or per-shell podman inspection.

## Shell aliases (from `zsh.nix`)

```bash
v / vt     # nvim / nvim $(tv files)
ll         # eza long listing
yy         # yazi with cd-on-exit
c / ct     # bat / bat $(tv files)
t          # television
b / d / i  # npm run build / nr dev / ni
p          # ~/.local/bin/sessionizer (Rex inside Rex, tmux otherwise)
tma        # tmux attach
gup        # git pull --rebase
git lg     # colorful graph log (all branches)
up / down  # docker compose
s          # serie
an ap tn tp  # herdr navigation
```
