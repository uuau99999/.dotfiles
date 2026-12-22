{ config, lib, pkgs, ... }:
let
  # First-activation helper: restore a writable ~/.zshrc that sources the
  # home-manager file. Prefers existing ~/.zshrc.local (machine-local
  # overrides / secrets) so CLI-installed PATH snippets are not lost.
  bootstrapZshrc = pkgs.writeShellScript "bootstrap-zshrc" ''
    set -euo pipefail
    zshrc="$HOME/.zshrc"
    localrc="$HOME/.zshrc.local"

    if [ -L "$zshrc" ]; then
      rm -f "$zshrc"
    fi

    if [ -e "$zshrc" ]; then
      exit 0
    fi

    {
      echo '# Writable ~/.zshrc — CLIs may append here.'
      echo '# Nix/home-manager zsh config is sourced from ~/.zshrc.home-manager.'
      echo '[ -s "$HOME/.zshrc.home-manager" ] && source "$HOME/.zshrc.home-manager"'
      echo
      if [ -f "$localrc" ]; then
        cat "$localrc"
      fi
    } > "$zshrc"
  '';
in
{
  programs.zsh = {
    enable = true;
    enableCompletion = true;
    syntaxHighlighting.enable = true;
    oh-my-zsh = {
      enable = true;
      plugins = [ "vi-mode" "colored-man-pages" "last-working-dir" "git" ];
    };
    autosuggestion.enable = true;
    initContent = ''
      # Sourced from writable ~/.zshrc via ~/.zshrc.home-manager.

      # default editor
      export EDITOR=vim

      # Suffix aliases
      alias -s {env,html,css,toml}=bat
      alias -s {md,markdown}=mdd
      alias -s {js,ts,py,go,yml,yaml,json,zshrc}=vim
      alias -s git="git clone"

      # Global aliases
      alias -g JQ='| jq'
      alias -g NE='2>/dev/null'

      # zmv
      autoload -U zmv

      # Add any additional configurations here
      export PATH=$HOME/.local/bin:/run/current-system/sw/bin:$HOME/.nix-profile/bin:$PATH
      if [ -e '/nix/var/nix/profiles/default/etc/profile.d/nix-daemon.sh' ]; then
        . '/nix/var/nix/profiles/default/etc/profile.d/nix-daemon.sh'
      fi
      # tmux fzf keymapping
      # bindkey -s ^p "~/.dotfiles/.config/tmux/tmux-sessionizer\n"
      # bindkey -s ^f "~/.dotfiles/.config/tmux/tmux-fzf\n"
      # bindkey -s ^x "~/.dotfiles/.config/tmux/tmux-clear\n"
      # fzf
        # [ -f ~/.fzf.zsh ] && source ~/.fzf.zsh
        #   export FZF_DEFAULT_COMMAND="fd --hidden --strip-cwd-prefix --exclude .git"
        #     export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
        #     export FZF_ALT_C_COMMAND="fd --type=d --hidden --strip-cwd-prefix --exclude .git"
      export FZF_CTRL_T_COMMAND=""

      # television
      eval "$(tv init zsh)"

      # Use fd (https://github.com/sharkdp/fd) for listing path candidates.
      # - The first argument to the function ($1) is the base path to start traversal
      # - See the source code (completion.{bash,zsh}) for the details.
            _fzf_compgen_path() {
              fd --hidden --exclude .git . "$1"
            }

      # Use fd to generate the list for directory completion
      _fzf_compgen_dir() {
        fd --type=d --hidden --exclude .git . "$1"
      }

      ll_shell="eza -A --color=always --long --icons=always --smart-group --no-permissions --no-user --no-time"

      export FZF_CTRL_T_OPTS="--preview '[ -f {} ] && bat -n --color=always --style=plain,changes --line-range :500 {} || $ll_shell {}'"
      export FZF_ALT_C_OPTS="--preview 'eza --tree --color=always {} | head -200'"

      # Advanced customization of fzf options via _fzf_comprun function
      # - The first argument to the function is the name of the command.
      # - You should make sure to pass the rest of the arguments to fzf.
      _fzf_comprun() {
        local command=$1
          shift

        case "$command" in
          cd)           fzf --preview 'eza --tree --color=always {} | head -200' "$@" ;;
          export|unset) fzf --preview "eval 'echo $'{}"         "$@" ;;
          ssh)          fzf --preview 'dig {}'                   "$@" ;;
          *)            fzf --preview "bat -n --color=always --style=plain,changes --line-range :500 {}" "$@" ;;
          esac
      }
    # ---- Eza (better ls) -----

    alias ll=$ll_shell

    # zoxide
    eval "$(zoxide init zsh)"

    # yazi
    function yy() {
      local tmp="$(mktemp -t "yazi-cwd.XXXXXX")"
        yazi "$@" --cwd-file="$tmp"
        if cwd="$(cat -- "$tmp")" && [ -n "$cwd" ] && [ "$cwd" != "$PWD" ]; then
          cd -- "$cwd"
            fi
            rm -f -- "$tmp"
    }

    # nvim lazy lock
    [[ ! -f ~/.config/nvim/lazy-lock.json ]] && ln -s ~/.dotfiles/.config/nvim/lazy-lock.json ~/.config/nvim/lazy-lock.json 
    [[ ! -f ~/.config/nvim/lazyvim.json ]] && ln -s ~/.dotfiles/.config/nvim/lazyvim.json ~/.config/nvim/lazyvim.json 

    # carapace
      export CARAPACE_BRIDGES='zsh,fish,bash,inshellisense' # optional
        zstyle ':completion:*' format $'\e[2;37mCompleting %d\e[m'
        source <(carapace _carapace)

    # fnm (--use-on-cd only works in interactive shells)
      __dotfiles_eval_fnm_env --use-on-cd

    '';
    envExtra = ''
      # oh-my-zsh runs compinit itself. Skip compaudit over the trusted
      # Nix/Homebrew fpath entries to avoid its scan (~10ms) on each shell.
      export ZSH_DISABLE_COMPFIX=true

      # Deduplicate inherited fpath/FPATH before /etc/zshrc runs compinit.
      # A duplicated fpath changes compinit's completion-file count, making it
      # consider ~/.zcompdump stale and regenerate it on every shell startup.
      typeset -U path cdpath fpath manpath

      # Homebrew zsh completions (no longer inherited via exported FPATH).
      [[ -d /opt/homebrew/share/zsh/site-functions ]] && \
        fpath=(/opt/homebrew/share/zsh/site-functions $fpath)

      # fnm: ensure node/npm available in non-interactive shells (e.g. OpenClaw, scripts)
      __dotfiles_eval_fnm_env() {
        if [[ -n "''${CODEX_SANDBOX:-}" || -n "''${CODEX_CI:-}" ]]; then
          local fnm_state_home="''${TMPDIR:-/tmp}/codex-fnm-state"
          mkdir -p "$fnm_state_home" 2>/dev/null || return 0

          local fnm_env
          if fnm_env="$(XDG_STATE_HOME="$fnm_state_home" fnm env --shell zsh "$@")"; then
            eval "$fnm_env"
          fi
        else
          eval "$(fnm env --shell zsh "$@")"
        fi
      }

      # Interactive shells get `fnm env --use-on-cd` in ~/.zshrc.home-manager,
      # so only pay for the base environment in non-interactive shells.
      if [[ ! -o interactive ]] && command -v fnm &>/dev/null; then
        __dotfiles_eval_fnm_env
      fi
    '';
    shellAliases = {
      b = "npm run build";
      c = "bat -p";
      ct = "bat $(tv files)";
      d = "nr dev";
      i = "ni";
      t = "tv";
      v = "nvim";
      vt= "nvim $(tv files)";
      rmvc = "rm -rf node_modules/.vite";
      ii = "npm i -g @antfu/ni";
      python = "python3";
      pip = "pip3";
      ktmux = "pkill -f tmux";
      ltmux = "tmux ls";
      tma = "tmux a";
      gup = "git pull --rebase";
      up = "docker compose up";
      down = "docker compose down";
      s = "serie";
      f = "bash ~/.config/tmux/tmux-fzf";
      p = "bash ~/.config/tmux/tmux-sessionizer";
      x = "bash ~/.config/tmux/tmux-clear";
      # herdr: 在 agent panes 间循环切换焦点
      an = "bash ~/.config/herdr/herdr-cycle-agent.sh next";
      ap = "bash ~/.config/herdr/herdr-cycle-agent.sh prev";
      # herdr: 在当前 workspace 内的 tab 间循环切换焦点
      tn = "bash ~/.config/herdr/herdr-cycle-tab.sh next";
      tp = "bash ~/.config/herdr/herdr-cycle-tab.sh prev";
    };
  };

  # programs.zsh names this file "${home}/.zshrc" (absolute), target ~/.zshrc.
  # Retarget so ~/.zshrc stays a writable regular file.
  home.file."${config.home.homeDirectory}/.zshrc".target = ".zshrc.home-manager";
  home.file.".config/zsh/zshrc".text = ''
    # Writable ~/.zshrc — CLI installers may append here.
    # Nix/home-manager writes the managed config to ~/.zshrc.home-manager (read-only).
    [ -s "$HOME/.zshrc.home-manager" ] && source "$HOME/.zshrc.home-manager"
  '';

  home.activation.writableZshrc = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    $DRY_RUN_CMD ${bootstrapZshrc}
  '';

  programs.fzf = {
    enable = true;
    enableZshIntegration = false;
    enableBashIntegration = false;
    # defaultOptions = [
    #   "--height=100%"
    #   "--layout=reverse"
    #   "--border"
    #   "--info=inline"
    #   "--color=bg:-1,bg+:-1,info:-1,prompt:0,pointer:2,marker:0,spinner:0,header:7"
    # ];
  };
}
