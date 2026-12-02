{ pkgs, lib, config, ... }:

let
  fontDir = ../assets/fonts;
  fontFiles = builtins.filter (name: lib.hasSuffix ".otf" name || lib.hasSuffix ".ttf" name)
    (builtins.attrNames (builtins.readDir fontDir));

  # Fetched release (not vendored). Family name is "OpenMono Nerd".
  # Styles: Regular, Bold, Italic, Bold Italic — there is no Medium.
  openmonoNerd = import ../programs/openmono-nerd.nix { inherit pkgs; inherit (pkgs) lib; };
  openmonoNerdFiles = [
    "OpenMonoNerd-Regular.ttf"
    "OpenMonoNerd-Bold.ttf"
    "OpenMonoNerd-Italic.ttf"
    "OpenMonoNerd-BoldItalic.ttf"
  ];
  
  # Build a derivation containing all custom fonts
  customFonts = pkgs.stdenvNoCC.mkDerivation {
    pname = "custom-fonts";
    version = "1.0";
    src = fontDir;
    dontPatch = true;
    dontConfigure = true;
    dontBuild = true;
    doCheck = false;
    dontFixup = true;
    installPhase = ''
      runHook preInstall
      mkdir -p $out
      cp -r . $out/
      runHook postInstall
    '';
  };
in
{
  # Use activation script to copy fonts to ~/Library/Fonts
  home.activation.installCustomFonts = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    fontsDir="$HOME/Library/Fonts"
    mkdir -p "$fontsDir"
    
    # Copy each font file (overwrite if exists)
    for fontFile in ${lib.concatStringsSep " " fontFiles}; do
      $DRY_RUN_CMD cp -f "${customFonts}/$fontFile" "$fontsDir/$fontFile"
    done
  '';

  # Core Text (Ghostty, Kitty, WezTerm via Homebrew) does not see fonts that
  # only live in the Nix profile. Copy the TTFs next to the private fonts.
  home.activation.installOpenMonoNerd = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    fontsDir="$HOME/Library/Fonts"
    mkdir -p "$fontsDir"
    ${lib.concatMapStrings (name: ''
      $DRY_RUN_CMD cp -f "${openmonoNerd}/share/fonts/truetype/openmono-nerd/${name}" "$fontsDir/${name}"
    '') openmonoNerdFiles}
  '';

  home.packages = with pkgs; [
    # (nerdfonts.override {
    #   fonts = [
    #     "NerdFontsSymbolsOnly"
    #   ];
    # })
  ];
}
