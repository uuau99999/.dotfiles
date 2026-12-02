# OpenMono Nerd — the terminal cut of OpenMono (SIL OFL 1.1).
# Every glyph is one cell wide. Regular OpenMono keeps some two-cell symbols
# and is the editor face; do not swap this package for that family.
# https://github.com/anomalyco/openmono
# https://openmono.com
#
# Pinned to release v1.001 (newer than v1.000: one-cell U+055F, redrawn status
# marks). Hash is the GitHub release asset digest (flat file hash).
{ pkgs, lib, ... }:

let
  version = "1.001";
in
pkgs.stdenvNoCC.mkDerivation {
  pname = "openmono-nerd";
  inherit version;

  src = pkgs.fetchurl {
    url = "https://github.com/anomalyco/openmono/releases/download/v${version}/OpenMonoNerd-${version}.zip";
    hash = "sha256-HOQfwJ7BgCROzBwV0B2it1X+SRKMR5ZLiiPnYx3A5mc=";
  };

  nativeBuildInputs = [ pkgs.unzip ];

  # Zip root is OpenMonoNerd-<version>/{ttf,woff2,OFL.txt,licenses,NERD-FONTS.md}.
  sourceRoot = "OpenMonoNerd-${version}";

  dontConfigure = true;
  dontBuild = true;
  dontFixup = true;

  installPhase = ''
    runHook preInstall
    mkdir -p "$out/share/fonts/truetype/openmono-nerd" \
             "$out/share/licenses/openmono-nerd"
    # Desktop and terminal installs use TTF. WOFF2 is for the web.
    cp ttf/*.ttf "$out/share/fonts/truetype/openmono-nerd/"
    cp OFL.txt NERD-FONTS.md "$out/share/licenses/openmono-nerd/"
    cp -R licenses "$out/share/licenses/openmono-nerd/icon-licenses"
    runHook postInstall
  '';

  meta = {
    description = "OpenMono Nerd, the one-cell-wide terminal family from OpenMono";
    homepage = "https://openmono.com";
    license = lib.licenses.ofl;
    platforms = lib.platforms.all;
  };
}
