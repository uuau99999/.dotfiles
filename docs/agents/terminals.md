# Terminal fonts

- Family in Ghostty, Kitty, WezTerm, and Alacritty: **OpenMono Nerd** (`OpenMono Nerd`). Regular OpenMono is the editor face (some symbols are two cells wide) and is not what these configs select.
- Pin: GitHub release **v1.001** TTF zip, SIL OFL 1.1, fetched by `nix/programs/openmono-nerd.nix`. Do not vendor the binaries under `nix/assets/fonts/`.
- Shipped styles: Regular, Bold, Italic, Bold Italic. Ghostty `font-style` is Regular — there is no Medium cut.
- Linux: `home.packages` plus `fonts.fontconfig.enable` (`share/fonts`). macOS: `fonts.nix` activation copies the four TTFs to `~/Library/Fonts` so Core Text apps see them. That module is darwin-only (`home-darwin.nix`).
- Alacritty's config in-repo sets the same family. It is not a `home.file` (Ghostty, Kitty, and WezTerm are).
- Private Ioskeley Mono files under `nix/assets/fonts/` are still copied on macOS. They are no longer the Ghostty face.
