{ env, ... }:
let
  user = env.user;
  homeDirectory = env.home;
in 
{
  # services.nix-daemon.enable = true;
  nix.settings = {
    experimental-features = "nix-command flakes";
    substituters = [
      "https://mirrors.tuna.tsinghua.edu.cn/nix-channels/store"
      "https://cache.nixos.org/"
      # gitu flake binary cache — https://github.com/altsem/gitu/blob/master/docs/installing.md
      "https://gitu.cachix.org"
    ];
    trusted-public-keys = [
      "cache.nixos.org-1:6NCHdD59X431o0gWypbMrAURkbJ16ZPMQFGspcDShjY="
      "gitu.cachix.org-1:iUIaNys1l3W1LF/M8OXzaTl7N/OinGOlzdUJUSc+5eY="
    ];
  };
  system.stateVersion = 5;
  security.pam.services.sudo_local.touchIdAuth = true;
  users.users.${user}.home = homeDirectory;
  home-manager.backupFileExtension = "backup";
  system.primaryUser = user;

  # zsh starts compinit and the suse prompt theme in /etc/zshrc. home-manager's
  # oh-my-zsh runs compinit itself and starship sets PROMPT, so skip both here
  # (keep promptinit and prompt_sp).
  programs.zsh = {
    enableGlobalCompInit = false;
    promptInit = "autoload -U promptinit && promptinit && setopt prompt_sp";
  };

  system.defaults = {
    dock.autohide = true;
    dock.orientation = "bottom";
    dock.mru-spaces = false;
    finder.AppleShowAllExtensions = true;
    finder.FXPreferredViewStyle = "clmv";
    NSGlobalDomain._HIHideMenuBar = true;
  };

  # homebrew
  homebrew.enable = true;
  homebrew.casks = [
    "sf-symbols"
    "font-sf-mono"
    "font-sf-pro"
    "wireshark"
    "google-chrome"
    # "hammerspoon"
    "kitty"
    "wezterm"
    # Official Homebrew Cask token. Bare "spaceman" is a different app.
    "anomaly-spaceman"
    "ghostty"
  ];

  homebrew.brews = [
    "coreutils"
    "sqlite3"
    # "koekeishiya/formulae/yabai"
    "FelixKratz/formulae/sketchybar"
    "nowplaying-cli"
    "media-control"
    "qu8n/tap/mddog"
    # "uv"
    # "pipx"
    # "fnm"
    "serie"
    "lazysql"
    "sesh"
    "taplo"
    "herdr"
    "terminal-notifier"
  ];
}
