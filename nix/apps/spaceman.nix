{ lib, ... }:
{
  # linkGeneration removes the old home.file symlink before we seed the file.
  # Keep the live file writable for Settings and preserve local rules on rebuild.
  home.activation.writableSpacemanConfig = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    (
      configDir="$HOME/Library/Application Support/Spaceman"
      configFile="$configDir/config.toml"
      if [ ! -e "$configFile" ] && [ ! -L "$configFile" ]; then
        run mkdir -p "$configDir"
        run install -m 600 ${../../.config/spaceman/config.toml} "$configFile"
      fi
    )
  '';
}
