{ lib, pkgs, ... }:
{
  imports = [
    ./apps/yabai.nix
    ./apps/hammerspoon.nix
    ./apps/spaceman.nix
    ./apps/sketchybar.nix
    ./apps/fonts.nix
    # ./apps/skhd.nix
  ];
}

