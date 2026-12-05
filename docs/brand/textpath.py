"""Text set as SVG paths, so brand files show the right letters without the fonts installed.

    text_path("Video Clipper", "ReemKufi.ttf", size=40, wght=600) -> (svg path d, advance width)

Text is shaped with HarfBuzz (kerning, ligatures, Arabic joining and
right-to-left order) and drawn with fontTools. The fonts are fetched by
build.py into ./fonts (see FONTS there).
"""
import os
from functools import lru_cache

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")


@lru_cache(None)
def _fonts(file: str, wght: int):
    path = os.path.join(FONT_DIR, file)
    tt = TTFont(path)
    loc = {}
    if "fvar" in tt:
        loc = {a.axisTag: (wght if a.axisTag == "wght" else a.defaultValue) for a in tt["fvar"].axes}
        tt = instancer.instantiateVariableFont(tt, loc)
    face = hb.Face(open(path, "rb").read())
    font = hb.Font(face)
    if loc:
        font.set_variations(loc)
    return tt, font


def _num(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def text_path(text: str, file: str, size: float, wght: int = 400, x: float = 0, y: float = 0,
              tracking: float = 0, rtl: bool | None = None):
    """Path data for `text` with its baseline starting at (x, y); returns (d, advance width).
    tracking is in em; Arabic (any letter in U+0600–U+06FF) is set right to left."""
    tt, font = _fonts(file, wght)
    upm = tt["head"].unitsPerEm
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    if rtl is not None:
        buf.direction = "rtl" if rtl else "ltr"
    hb.shape(font, buf, {"kern": True, "liga": True})
    s = size / upm
    order, gs = tt.getGlyphOrder(), tt.getGlyphSet()
    out, pen_x = [], 0.0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        sp = SVGPathPen(gs, ntos=_num)
        gx, gy = x + (pen_x + pos.x_offset) * s, y - pos.y_offset * s
        gs[order[info.codepoint]].draw(TransformPen(sp, (s, 0, 0, -s, gx, gy)))
        out.append(sp.getCommands())
        pen_x += pos.x_advance + tracking * upm
    return " ".join(c for c in out if c), pen_x * s


def width(text: str, file: str, size: float, wght: int = 400, tracking: float = 0) -> float:
    return text_path(text, file, size, wght, tracking=tracking)[1]


def metrics(file: str, size: float, wght: int = 400):
    """Cap height and x-height at `size`."""
    tt, _ = _fonts(file, wght)
    s = size / tt["head"].unitsPerEm
    return tt["OS/2"].sCapHeight * s, tt["OS/2"].sxHeight * s
