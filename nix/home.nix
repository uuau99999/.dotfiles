# home.nix
# home-manager switch 

{ config, pkgs, env, gituPackage, ... }:

let 
  user = env.user;
  homeDirectory = env.home;
  # Terminal face. Linux fontconfig discovers it via share/fonts in this
  # profile. macOS also copies the TTFs to ~/Library/Fonts (nix/apps/fonts.nix).
  openmonoNerd = import ./programs/openmono-nerd.nix { inherit pkgs; inherit (pkgs) lib; };
in

{
  home.username = "${user}";
  home.homeDirectory = "${homeDirectory}";
  home.stateVersion = "23.05"; # Please read the comment before changing.
  # Makes sense for user specific applications that shouldn't be available system-wide
  home.packages = (with pkgs; [
    # (nerdfonts.override { fonts = [ "FiraCode" ]; })
    fira-code
    ast-grep
    gcc
    gnumake
    tmux
    python3
    fastfetch
    rustup
    pkg-config
    openssl
    # nodejs_18
    glow
    carapace
    xh
    fnm
    yq
    btop
    duf
    delta
    pipx
    uv
    jq
    go
    television
    zoxide
  ]) ++ [
    # Magit-inspired TUI git client from flake input (github:altsem/gitu)
    gituPackage
    # OpenMono Nerd v1.001 — one-cell-wide terminal font (SIL OFL 1.1).
    openmonoNerd
  ];

  fonts.fontconfig.enable = true;

  home.file = {
    ".local/bin/sessionizer" = {
      source = ../.local/bin/sessionizer;
      executable = true;
    };
    ".vimrc".source = ../.vimrc;
    ".config/starship.toml".source = ../.config/starship.toml;
    ".config/yazi/yazi.toml".source = ../.config/yazi/yazi.toml;
    ".config/yazi/theme.toml".source = ../.config/yazi/theme.toml;
    ".config/kitty".source = ../.config/kitty;
    ".config/wezterm".source = ../.config/wezterm;
    ".config/ghostty".source = ../.config/ghostty;
  };

  # Home Manager is pretty good at managing dotfiles. The primary way to manage
  # plain files is through 'home.file'.

  home.sessionVariables = {
  };
  home.sessionPath = [
    "/run/current-system/sw/bin"
      "$HOME/.nix-profile/bin"
  ];
  programs.home-manager.enable = true;
  programs.starship.enable = true;
  programs.yazi.enable = true;
  programs.eza.enable = true;
  programs.bat.enable = true;
  programs.ripgrep.enable = true;
  programs.fd.enable = true;
  programs.lazydocker.enable = true;

  programs.lazydocker.settings = {
    gui = {
      returnImmediately = true;
    };
    commandTemplates = {
      serviceLogs = "{{ .DockerCompose }} logs --since=120m --follow {{ .Service.Name }}";
    };
  };

  imports = [
    ./apps/zsh.nix
    ./apps/nvim.nix
    ./apps/tmux.nix
    ./apps/git.nix
    ./apps/uv-packages.nix
    ./apps/pipx-packages.nix
    ./apps/claude-code.nix
    ./apps/codex.nix
    ./apps/sesh.nix
    ./apps/herdr.nix
    ./apps/rex.nix
  ];
}
