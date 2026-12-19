{...}:
{
  # Spaceman tiling window manager config.
  # Live path is the upstream default, not ~/.config/spaceman:
  #   ~/Library/Application Support/Spaceman/config.toml
  #
  # The file is a read-only symlink. Spaceman Settings and
  # `spaceman config set` cannot write it; edit .config/spaceman/config.toml
  # in this repo and rebuild.
  #
  # The app itself is installed by nix-darwin Homebrew
  # (`anomaly-spaceman` in darwin.nix). Do not install the unrelated
  # `spaceman` cask (Jaysce's Spaces menu-bar utility).
  home.file."Library/Application Support/Spaceman/config.toml".source =
    ../../.config/spaceman/config.toml;
}
