{ lib, pkgs, ... }:
{
  imports = [
    ./apps/yabai.nix
    # ./apps/aerospace.nix  # disabled: poor experience, see git history e4cd4c3
    ./apps/hammerspoon.nix
    ./apps/spaceman.nix
    ./apps/sketchybar.nix
    ./apps/fonts.nix
    # ./apps/skhd.nix
  ];
}

