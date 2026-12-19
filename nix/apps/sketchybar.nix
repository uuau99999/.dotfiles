{ lib, pkgs ,...}:
let
  sketchybarFont = import ../programs/sketchybar.nix { inherit lib pkgs; };
in
{
  home.file = {
    ".config/sketchybar".source = ../../.config/sketchybar;
    ".local/bin/rex-activity" = {
      source = ../../.config/sketchybar/plugins/rex_activity.py;
      executable = true;
    };
  };

  # Keep each client's settings local and merge only our hooks and OpenCode TUI plugin.
  home.activation.rexActivityHooks = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    run ${pkgs.python3}/bin/python3 "$HOME/.local/bin/rex-activity" --install
  '';

  # Copy sketchybar-app-font to ~/Library/Fonts so macOS can discover it
  home.activation.installSketchybarFont = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    fontsDir="$HOME/Library/Fonts"
    mkdir -p "$fontsDir"
    $DRY_RUN_CMD cp -f "${sketchybarFont}/Library/Fonts/sketchybar-app-font.ttf" "$fontsDir/sketchybar-app-font.ttf"
  '';
}
