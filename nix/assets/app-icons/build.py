# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools==4.60.1", "uharfbuzz==0.52.0"]
# ///
"""Build the offline SketchyBar font from a pinned base and monochrome paths."""
import argparse
import io
import re
from pathlib import Path
from xml.etree import ElementTree

import uharfbuzz as hb
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.otTables import Ligature

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "DotfilesIcons.ttf"


def outline(path):
    svg = ElementTree.parse(path).getroot()
    x, y, w, h = map(float, svg.attrib["viewBox"].split())
    scale = 1000 / max(w, h)
    pen = TTGlyphPen(None)
    transform = (scale, 0, 0, -scale, 500 - (x + w / 2) * scale, 500 + (y + h / 2) * scale)
    target = TransformPen(Cu2QuPen(pen, 0.5, reverse_direction=True), transform)
    for element in svg:
        if element.tag.split("}")[-1] != "path" or set(element.attrib) != {"d"}:
            raise ValueError(f"{path}: flatten to filled <path d=...> outlines first")
        parse_path(element.attrib["d"], target)
    glyph = pen.glyph()
    glyph.recalcBounds(None)
    bounds = BoundsPen(None)
    glyph.draw(bounds, None)
    if not bounds.bounds or min(bounds.bounds) < -1 or max(bounds.bounds) > 1001:
        raise ValueError(f"{path}: empty or outside viewBox {bounds.bounds}")
    return glyph


def build():
    font = TTFont(ROOT / "base.ttf", recalcTimestamp=False)
    names = {1: "Dotfiles Icons", 3: "DotfilesIcons-Regular", 4: "Dotfiles Icons Regular",
             6: "DotfilesIcons-Regular", 10: "Dotfiles Icons based on sketchybar-app-font v2.0.58"}
    for record in font["name"].names:
        if record.nameID in names:
            record.string = names[record.nameID].encode(record.getEncoding())

    # Preserve all original ligatures, including adjacent :app::app: sequences.
    cmap = font.getBestCmap()
    table = font["GSUB"].table.LookupList.Lookup[0].SubTable[0]
    rules = table.ligatures[cmap[ord(":")]]
    advance = font["hmtx"][":terminal:"][0]
    for path in sorted((ROOT / "svg").glob("*.svg")):
        if not re.fullmatch("[a-z][a-z0-9_-]*", path.stem):
            raise ValueError(f"Invalid icon name: {path.stem}")
        name = f":{path.stem}:"
        if name not in font.getGlyphOrder():
            for char in name:
                if ord(char) not in cmap:
                    # Each digit needs its own component to avoid alias collisions.
                    digit = f"digit{char}"
                    font["glyf"][digit] = font["glyf"][cmap[ord("0")]]
                    font["hmtx"][digit] = font["hmtx"][cmap[ord("0")]]
                    for sub in font["cmap"].tables:
                        if sub.isUnicode():
                            sub.cmap[ord(char)] = digit
            rule = Ligature()
            rule.Component = [cmap[ord(c)] for c in name[1:]]
            rule.CompCount = len(name)
            rule.LigGlyph = name
            rules.append(rule)
        glyph = outline(path)
        font["glyf"][name] = glyph
        font["hmtx"][name] = (advance, glyph.xMin)
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def verify(data):
    font = TTFont(io.BytesIO(data))
    names = [g for g in font.getGlyphOrder() if len(g) > 2 and g.startswith(":") and g.endswith(":")]
    plugins = ROOT.parents[2] / ".config/sketchybar/plugins"
    for script in ("icon_map.sh", "media.sh", "rex_agents.py"):
        used = set(re.findall(r'":([a-z0-9_-]+):"', (plugins / script).read_text()))
        missing = {f":{key}:" for key in used} - set(names)
        if missing:
            raise ValueError(f"{script}: missing {sorted(missing)}")
    buffer = hb.Buffer()
    buffer.add_str("".join(names))
    buffer.guess_segment_properties()
    hb.shape(hb.Font(hb.Face(data)), buffer)
    if [font.getGlyphName(g.codepoint) for g in buffer.glyph_infos] != names:
        raise ValueError("Icon ligature shaping failed")
    print(f"Verified {len(names)} icons and plugin mappings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = build()
    verify(data)
    if args.check:
        if OUTPUT.read_bytes() != data:
            raise SystemExit("Rebuild DotfilesIcons.ttf")
    else:
        OUTPUT.write_bytes(data)
    print(f"{OUTPUT.name}: {len(data)} bytes")
