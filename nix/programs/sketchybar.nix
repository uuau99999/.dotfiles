{ pkgs, ... }:
# The prebuilt font keeps Darwin activation independent of the SVG toolchain.
pkgs.runCommand "dotfiles-icons" { } ''
  mkdir -p "$out/Library/Fonts"
  cp ${../assets/app-icons/DotfilesIcons.ttf} "$out/Library/Fonts/DotfilesIcons.ttf"
''
