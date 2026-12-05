"""Builds the Video Clipper brand files: logo, icons, artwork and the brand book's plates.

    pip install fonttools uharfbuzz pillow     # once (any Python 3.10+)
    python docs/brand/build.py                 # needs rsvg-convert (librsvg) for the PNGs

Every SVG is drawn here from the numbers below, with text outlined, so the
files look the same without the fonts installed. The fonts (all SIL OFL) are
fetched once from github.com/google/fonts into docs/brand/fonts/, which git
ignores. Run it again after changing anything; it rewrites every file.
"""
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# ---------- fonts ----------

GF = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = {
    "ReemKufi.ttf": "reemkufi/ReemKufi%5Bwght%5D.ttf",
    "ReadexPro.ttf": "readexpro/ReadexPro%5BHEXP,wght%5D.ttf",
    "SplineSansMono.ttf": "splinesansmono/SplineSansMono%5Bwght%5D.ttf",
    "NotoNaskhArabic.ttf": "notonaskharabic/NotoNaskhArabic%5Bwght%5D.ttf",
    "NotoSansArabic.ttf": "notosansarabic/NotoSansArabic%5Bwdth,wght%5D.ttf",
    "AmiriQuran.ttf": "amiriquran/AmiriQuran-Regular.ttf",
}


def fetch_fonts():
    d = HERE / "fonts"
    d.mkdir(exist_ok=True)
    for name, path in FONTS.items():
        if not (d / name).exists():
            print("fetching", name)
            urllib.request.urlretrieve(GF + path, d / name)


fetch_fonts()
from textpath import metrics, text_path, width  # noqa: E402  (needs the fonts)

# ---------- colours (web/src/styles.css) ----------

INK = "#16211D"      # --fg (light) and theme-color: the dark green
INK_2 = "#2E3A35"    # --fg-2
MUTED = "#4F5A55"    # --muted
PAPER = "#E6E8E3"    # --bg (light)
SHEET = "#F3F4F0"    # --sheet
LINE = "#C9CDC5"     # --line
RED = "#B8321F"      # --red (light)
NIGHT = "#0F1613"    # --bg (dark)
NIGHT_2 = "#1A2420"  # --panel (dark)
MIST = "#E3E8E4"     # --fg (dark)
MIST_2 = "#93A09A"   # --muted (dark)
EMBER = "#EF5A43"    # --red (dark)
LAPIS = "#2445A0"    # --lapis
OCHRE = "#A87A1E"    # --ochre
GOLD = "#FFD54A"     # caption highlight and Quran tag (shorts/captions.py)
WHITE = "#FFFFFF"

DISPLAY, UI, MONO = "ReemKufi.ttf", "ReadexPro.ttf", "SplineSansMono.ttf"
NASKH, CAPTION_AR, QURAN = "NotoNaskhArabic.ttf", "NotoSansArabic.ttf", "AmiriQuran.ttf"

# ---------- the symbol ----------
# A 9:16 frame and one red line, the part that goes in the short. Drawn on a
# 27 × 48 grid (one unit = 1/27 of the width): frame 4 units thick, outer
# corners radius 5, inner radius 1; the line 15 × 4.5, centred, its middle at
# 65% of the height, about where captions sit.
SW, SH = 27, 48
STROKE, R_OUT, R_IN = 4, 5, 1
BAR = (6, 29, 15, 4.5)  # x, y, w, h


def rrect(x, y, w, h, r):
    return (f"M{x + r} {y}h{w - 2 * r}a{r} {r} 0 0 1 {r} {r}v{h - 2 * r}a{r} {r} 0 0 1 {-r} {r}"
            f"h{-(w - 2 * r)}a{r} {r} 0 0 1 {-r} {-r}v{-(h - 2 * r)}a{r} {r} 0 0 1 {r} {-r}z")


FRAME_D = rrect(0, 0, SW, SH, R_OUT) + rrect(STROKE, STROKE, SW - 2 * STROKE, SH - 2 * STROKE, R_IN)


def symbol(frame, bar, x=0, y=0, h=SH):
    """The symbol at (x, y), h tall, as an SVG group."""
    s = h / SH
    bx, by, bw, bh = BAR
    return (f'<g transform="translate({x:.2f} {y:.2f}) scale({s:.5f})">'
            f'<path fill-rule="evenodd" fill="{frame}" d="{FRAME_D}"/>'
            f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" fill="{bar}"/></g>')


# colourways: (symbol frame, symbol line, words, background or None)
WAYS = {
    "light": (INK, RED, INK, None),
    "dark": (MIST, EMBER, MIST, None),
    "black": (INK, INK, INK, None),       # one colour, dark
    "white": (WHITE, WHITE, WHITE, None),  # one colour, reversed
}
BG_FOR = {"light": SHEET, "dark": INK, "black": SHEET, "white": RED}

# ---------- the wordmark and lockups ----------
# "Video Clipper" in Reem Kufi 600. In a lockup the symbol is twice the cap
# height tall, centred on the capitals; the gap is the symbol's half width.
WORD_W8 = 600


WORD_SPACE = 0.3  # em between the words; Reem Kufi's own space is too tight at display size


def word_width(size):
    return width("Video", DISPLAY, size, WORD_W8) + WORD_SPACE * size + width("Clipper", DISPLAY, size, WORD_W8)


def wordmark(color, x, baseline, size):
    a, aw = text_path("Video", DISPLAY, size, WORD_W8, x, baseline)
    b, _ = text_path("Clipper", DISPLAY, size, WORD_W8, x + aw + WORD_SPACE * size, baseline)
    return f'<path fill="{color}" d="{a} {b}"/>'


def lockup_h(way, size=100, x=0, y=0):
    """Horizontal lockup, words `size` px; returns (svg, w, h). (x, y) is the top left."""
    frame, bar, words, _ = WAYS[way]
    cap, _ = metrics(DISPLAY, size, WORD_W8)
    sh = 2 * cap
    sw = sh * SW / SH
    gap = sw / 2
    ww = word_width(size)
    baseline = y + sh / 2 + cap / 2
    svg = symbol(frame, bar, x, y, sh) + wordmark(words, x + sw + gap, baseline, size)
    return svg, sw + gap + ww, sh


def lockup_v(way, size=100, x=0, y=0):
    """Stacked lockup: symbol above, the two words centred under it. Returns (svg, w, h)."""
    frame, bar, words, _ = WAYS[way]
    cap, _ = metrics(DISPLAY, size, WORD_W8)
    sh = 3 * cap
    sw = sh * SW / SH
    lines = ["Video", "Clipper"]
    ws = [width(t, DISPLAY, size, WORD_W8) for t in lines]
    w = max(ws + [sw])
    lead = size * 1.0
    first = y + sh + cap * 0.9 + cap
    out = [symbol(frame, bar, x + (w - sw) / 2, y, sh)]
    for i, (t, tw) in enumerate(zip(lines, ws)):
        d, _ = text_path(t, DISPLAY, size, WORD_W8, x + (w - tw) / 2, first + i * lead)
        out.append(f'<path fill="{words}" d="{d}"/>')
    descent = size * 0.25  # the p's
    return "".join(out), w, first + lead - y + descent


def doc(w, h, body, bg=None, title=None):
    t = f"<title>{title}</title>" if title else ""
    b = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_r(w)}" height="{_r(h)}" '
            f'viewBox="0 0 {_r(w)} {_r(h)}">{t}{b}{body}</svg>\n')


def _r(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def save(rel, svg, *pngs):
    """Write an SVG, and PNGs of it: each png is (relative path, width px)."""
    p = HERE / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(svg, encoding="utf-8")
    for out, w in pngs:
        o = HERE / out
        o.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["rsvg-convert", "-w", str(w), "-o", str(o), str(p)], check=True)


def bounds(svg):
    """Outline bounds (x0, y0, x1, y1) of an SVG fragment's paths and rects, via rsvg."""
    from PIL import Image
    import io
    png = subprocess.run(["rsvg-convert"], input=doc(4000, 4000, svg).encode(),
                         capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(png)).getchannel("A").getbbox()


def cropped(svg):
    """A document cropped to what is drawn (to the pixel, then 1 px of room)."""
    x0, y0, x1, y1 = bounds(f'<g transform="translate(20 20)">{svg}</g>')
    fx, fy = x0 - 21, y0 - 21  # back to the fragment's own coordinates, 1 px out
    return doc(x1 - x0 + 2, y1 - y0 + 2, f'<g transform="translate({-fx} {-fy})">{svg}</g>', title="Video Clipper")


def build_logo():
    for way in WAYS:
        # symbol
        h = 480
        save(f"logo/symbol-{way}.svg", doc(h * SW / SH, h, symbol(*WAYS[way][:2], 0, 0, h), title="Video Clipper"),
             (f"logo/png/symbol-{way}.png", 270))
        # wordmark alone
        size = 100
        cap, _ = metrics(DISPLAY, size, WORD_W8)
        ww = word_width(size)
        save(f"logo/wordmark-{way}.svg", cropped(wordmark(WAYS[way][2], 0, cap * 1.3, size)),
             (f"logo/png/wordmark-{way}.png", 1200))
        # lockups
        svg, w, hh = lockup_h(way, 100)
        save(f"logo/lockup-horizontal-{way}.svg", cropped(svg),
             (f"logo/png/lockup-horizontal-{way}.png", 1600))
        svg, w, hh = lockup_v(way, 100)
        save(f"logo/lockup-stacked-{way}.svg", cropped(svg),
             (f"logo/png/lockup-stacked-{way}.png", 800))


# ---------- icons ----------
# On a dark green tile. Large sizes use the master drawing at 56% of the tile's
# height (inside the 80% circle a maskable icon keeps). 32 and 16 px are drawn
# on the pixel grid, so their edges stay sharp.

def tile_master(size, radius):
    h = size * 0.56
    w = h * SW / SH
    return (f'<rect width="{size}" height="{size}" rx="{radius}" fill="{INK}"/>'
            + symbol(MIST, EMBER, (size - w) / 2, (size - h) / 2, h))


def tile_32(radius=6):
    # frame 14 × 24 at (9, 4), 2 px thick; line 8 × 3, its middle at 65%
    return (f'<rect width="32" height="32" rx="{radius}" fill="{INK}"/>'
            f'<path fill-rule="evenodd" fill="{MIST}" d="{rrect(9, 4, 14, 24, 3)}{rrect(11, 6, 10, 20, 1)}"/>'
            f'<rect x="12" y="18" width="8" height="3" fill="{EMBER}"/>')


def tile_16(radius=3):
    # frame 8 × 14 at (4, 1), 1 px thick; line 4 × 2
    return (f'<rect width="16" height="16" rx="{radius}" fill="{INK}"/>'
            f'<path fill-rule="evenodd" fill="{MIST}" d="{rrect(4, 1, 8, 14, 1.5)}{rrect(5, 2, 6, 12, 0.5)}"/>'
            f'<rect x="6" y="9" width="4" height="2" fill="{EMBER}"/>')


def build_icons():
    save("icons/favicon.svg", doc(32, 32, tile_32()), ("icons/favicon-32.png", 32))
    save("icons/favicon-48.svg", doc(48, 48, tile_master(48, 9)), ("icons/favicon-48.png", 48))
    save("icons/favicon-16.svg", doc(16, 16, tile_16()), ("icons/favicon-16.png", 16))
    save("icons/app-icon.svg", doc(512, 512, tile_master(512, 112)), ("icons/icon-512.png", 512), ("icons/icon-192.png", 192))
    # full bleed: iOS and Android round the corners themselves
    save("icons/app-icon-square.svg", doc(512, 512, tile_master(512, 0)),
         ("icons/apple-touch-icon.png", 180), ("icons/icon-maskable-512.png", 512))
    try:
        from PIL import Image
        imgs = [Image.open(HERE / f"icons/favicon-{s}.png").convert("RGBA") for s in (16, 32, 48)]
        imgs[2].save(HERE / "icons/favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=imgs[:2])
    except ImportError:
        print("Pillow missing: favicon.ico not made")


# ---------- artwork ----------
# The illustration is the welcome page's HeroArt (web/src/Landing.tsx): flat
# shapes, no outlines, two people at a table in a 16:9 source, the red 9:16
# frame on the one talking, and the short it becomes with its caption.

VERSE = "إِنَّ ٱللَّهَ مَعَ ٱلصَّٰبِرِينَ"  # as on the welcome page
VERSE_TAG = "Al-Baqarah 153"


def person(x, shirt, talking, k=1.0):
    mouth = (f'<path d="M{x - 12} 152 q12 {13 if talking else 4} 24 0" stroke="#5A2E22" stroke-width="4" '
             f'fill="{"#5A2E22" if talking else "none"}" stroke-linecap="round"/>')
    return (f'<ellipse cx="{x}" cy="262" rx="62" ry="84" fill="{shirt}"/><circle cx="{x}" cy="132" r="36" fill="#C99A7A"/>'
            f'<path d="M{x - 37} 122 q37 -46 74 0" fill="#2A2522"/>{mouth}')


def source_scene():
    """The 16:9 source, 480 × 270."""
    return ('<rect width="480" height="270" fill="#1D2723"/><rect width="480" height="150" fill="#24312C"/>'
            '<rect x="300" y="26" width="120" height="84" fill="#2E3E37"/>'
            '<rect x="20" y="200" width="440" height="70" rx="18" fill="#2F4A44"/>'
            + person(140, "#E9E2D6", False) + person(336, "#7A2731", True))


_clip = [0]


def clip(x, y, w, h, body, r=0):
    _clip[0] += 1
    i = f"c{_clip[0]}"
    return (f'<clipPath id="{i}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}"/></clipPath>'
            f'<g clip-path="url(#{i})">{body}</g>')


def caption(text, cx, cy, size, *, box=True):
    """A caption as the renderer draws one by default: Noto Sans Arabic Bold, white,
    on a 60% black box (shorts/captions.py, preset "box")."""
    d, w = text_path(text, CAPTION_AR, size, 700)
    px, py = size * 0.45, size * 0.28
    bh = size * 1.7
    out = ""
    if box:
        out += (f'<rect x="{cx - w / 2 - px:.1f}" y="{cy - bh / 2 - py:.1f}" width="{w + 2 * px:.1f}" height="{bh + 2 * py:.1f}" '
                f'rx="{size * 0.22:.1f}" fill="#000" fill-opacity="0.6"/>')
    d, _ = text_path(text, CAPTION_AR, size, 700, cx - w / 2, cy + size * 0.3)
    return out + f'<path fill="#fff" d="{d}"/>'


def tag(text, cx, baseline, size):
    d, w = text_path(text, UI, size, 500)
    d, _ = text_path(text, UI, size, 500, cx - w / 2, baseline)
    return f'<path fill="{GOLD}" d="{d}"/>'


def hero(x, y, w):
    """Source → short, `w` wide (about 1.25 : 1 at w; height returned)."""
    s = w / 640
    src_w = 480
    fx = 0.70 * src_w
    fw = 0.316 * src_w * (270 / 270)  # the 9:16 window: 270 × 9/16 = 152
    fw = 270 * 9 / 16
    out = [clip(0, 0, src_w, 270, source_scene(), 10)]
    # dim outside the window, then the red frame and its tag
    out.append(f'<path fill="#0A0E0C" fill-opacity="0.45" fill-rule="evenodd" d="M0 0h{src_w}v270H0z M{fx - fw / 2} 0h{fw}v270h{-fw}z"/>')
    out.append(f'<rect x="{fx - fw / 2 + 1.5}" y="1.5" width="{fw - 3}" height="267" fill="none" stroke="{EMBER}" stroke-width="3"/>')
    td, tw = text_path("9:16", MONO, 12, 500)
    out.append(f'<rect x="{fx - fw / 2 + 7}" y="7" width="{tw + 10}" height="17" rx="2" fill="{EMBER}"/>')
    out.append(label("9:16", fx - fw / 2 + 12, 20, WHITE, 12, MONO, 500))
    out.append(label("16:9 source", 12, 20, "#C2CBC6", 12, UI, 400))
    # the short: 9:16 card, below right, overlapping the source
    cw, ch = 190, 190 * 16 / 9
    cx0, cy0 = 640 - cw, 270 - ch * 0.62
    short = ('<rect width="108" height="192" fill="#1D2723"/><rect width="108" height="100" fill="#24312C"/>'
             '<ellipse cx="54" cy="176" rx="42" ry="58" fill="#7A2731"/><circle cx="54" cy="86" r="24" fill="#C99A7A"/>'
             '<path d="M30 79 q24 -32 48 0" fill="#2A2522"/>'
             '<path d="M46 98 q8 9 16 0" stroke="#5A2E22" stroke-width="3" fill="#5A2E22" stroke-linecap="round"/>')
    k = cw / 108
    out.append(f'<rect x="{cx0 + 6}" y="{cy0 + 18}" width="{cw}" height="{ch}" rx="12" fill="#000" fill-opacity="0.35"/>')
    out.append(clip(cx0, cy0, cw, ch, f'<g transform="translate({cx0} {cy0}) scale({k:.4f})">{short}</g>', 12))
    out.append(tag(VERSE_TAG, cx0 + cw / 2, cy0 + ch * 0.74, 11))
    out.append(caption(VERSE, cx0 + cw / 2, cy0 + ch * 0.83, 15))
    out.append(f'<rect x="{cx0 + 1.5}" y="{cy0 + 1.5}" width="{cw - 3}" height="{ch - 3}" rx="11" fill="none" stroke="{EMBER}" stroke-width="3"/>')
    h = cy0 + ch
    return f'<g transform="translate({x:.1f} {y:.1f}) scale({s:.4f})">{"".join(out)}</g>', h * s


def para(lines, x, y, size, color, font=UI, w8=400, lead=1.4):
    return "".join(label(t, x, y + i * size * lead, color, size, font, w8) for i, t in enumerate(lines))


def headline(x, y, size, color, accent):
    """The welcome page's headline, 'finish' in red as there."""
    a, aw = text_path("Long talks in.", DISPLAY, size, 600, x, y)
    b, bw = text_path("Shorts people ", DISPLAY, size, 600, x, y + size * 1.15)
    c, cw = text_path("finish", DISPLAY, size, 600, x + bw, y + size * 1.15)
    e, _ = text_path(", out.", DISPLAY, size, 600, x + bw + cw, y + size * 1.15)
    return f'<path fill="{color}" d="{a} {b} {e}"/><path fill="{accent}" d="{c}"/>'


def social(w, h):
    """OG / social preview: lockup, headline, one line; the illustration on the right."""
    pad = h * 0.1
    lk, lw, lh = lockup_h("dark", h * 0.06, pad, pad)
    aw = w * 0.42
    art, ah = hero(0, 0, aw)
    body = [lk, headline(pad, h * 0.42, h * 0.068, MIST, EMBER),
            para(["Pauses cut smoothly, the frame follows the speaker,", "captions timed word by word, right to left for Arabic."],
                 pad, h * 0.66, h * 0.031, MIST_2),
            label("video.furqanlabs.com", pad, h - pad, MIST_2, h * 0.026, MONO),
            f'<g transform="translate({w - pad - aw:.1f} {(h - ah) / 2:.1f})">{art}</g>']
    return doc(w, h, "".join(body), INK)


def readme_banner(w=1280, h=320):
    pad = 56
    lk, lw, lh = lockup_h("light", 54, pad, 0)
    art, ah = hero(0, 0, 400)
    body = [f'<g transform="translate(0 {h * 0.36 - lh / 2:.1f})">{lk}</g>',
            para(["Long talks in, 9:16 shorts out: pauses cut smoothly, the frame", "follows the speaker, captions timed word by word."],
                 pad, h * 0.66, 19, MUTED),
            f'<g transform="translate({w - pad - 400} {(h - ah) / 2:.1f})">{art}</g>']
    return doc(w, h, "".join(body), SHEET)


def profile(size=800):
    """Profile picture: shown as a circle, so the symbol sits well inside it."""
    sh = size * 0.5
    sw = sh * SW / SH
    return doc(size, size, symbol(MIST, EMBER, (size - sw) / 2, (size - sh) / 2, sh), INK)


def channel_banner(w=2560, h=1440):
    """YouTube: 2560 × 1440; every device shows the centred 1546 × 423, TVs show all of it."""
    sx, sy = (w - 1546) / 2, (h - 423) / 2
    out = []
    # a field of 9:16 frames, the source's crop windows; one red one
    fh, fw = 300, 300 * 9 / 16
    for row in range(-1, 5):
        for col in range(-1, 16):
            x = col * (fw + 60) + (row % 2) * (fw + 60) / 2
            y = row * (fh + 60) + 20
            if x + fw > sx - 40 and x < sx + 1546 + 40 and y + fh > sy - 40 and y < sy + 423 + 40:
                continue
            out.append(f'<path fill-rule="evenodd" fill="#24302B" d="{rrect(x, y, fw, fh, 14)}{rrect(x + 10, y + 10, fw - 20, fh - 20, 4)}"/>')
    lk, lw, lh = lockup_h("dark", 110, 0, 0)
    out.append(f'<g transform="translate({sx + 40:.1f} {sy + 70:.1f})">{lk}</g>')
    out.append(label("Shorts from long talks, captioned word by word.", sx + 40, sy + 70 + lh + 80, MIST_2, 38, UI, 400))
    art, ah = hero(0, 0, 470)
    out.append(f'<g transform="translate({sx + 1546 - 470 - 20:.1f} {sy + (423 - ah) / 2:.1f})">{art}</g>')
    return doc(w, h, "".join(out), INK)


def build_artwork():
    save("artwork/og-image.svg", social(1200, 630), ("artwork/og-image.png", 1200))
    save("artwork/github-social-preview.svg", social(1280, 640), ("artwork/github-social-preview.png", 1280))
    save("artwork/readme-banner.svg", readme_banner(), ("artwork/readme-banner.png", 1280))
    save("artwork/profile-picture.svg", profile(), ("artwork/profile-picture.png", 800))
    save("artwork/youtube-banner.svg", channel_banner(), ("artwork/youtube-banner.png", 2560))


# ---------- plates for the brand book ----------

def label(text, x, y, color=MUTED, size=13, font=MONO, w8=400):
    d, _ = text_path(text, font, size, w8, x, y)
    return f'<path fill="{color}" d="{d}"/>'


def plate(name, w, h, body, bg=PAPER, scale=2):
    save(f"plates/{name}.svg", doc(w, h, body, bg), (f"plates/{name}.png", int(w * scale)))


def plate_logo_set():
    W, out, y = 1200, [], 0
    # row 1: horizontal lockup in the four colourways
    cw, ch = 600, 170
    for i, way in enumerate(WAYS):
        x0, y0 = (i % 2) * cw, (i // 2) * ch
        out.append(f'<rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" fill="{BG_FOR[way]}"/>')
        svg, w, h = lockup_h(way, 54)
        out.append(f'<g transform="translate({x0 + (cw - w) / 2:.1f} {y0 + (ch - h) / 2:.1f})">{svg}</g>')
        out.append(label(way, x0 + 16, y0 + ch - 14, MIST_2 if way in ("dark", "white") else MUTED, 11))
    y = 2 * ch
    # row 2: stacked lockups and symbols
    cw2, ch2 = 300, 260
    for i, way in enumerate(WAYS):
        x0 = i * cw2
        out.append(f'<rect x="{x0}" y="{y}" width="{cw2}" height="{ch2}" fill="{BG_FOR[way]}"/>')
        svg, w, h = lockup_v(way, 34)
        out.append(f'<g transform="translate({x0 + (cw2 - w) / 2:.1f} {y + (ch2 - h) / 2:.1f})">{svg}</g>')
    y += ch2
    # row 3: icons at size
    out.append(f'<rect x="0" y="{y}" width="{W}" height="180" fill="{WHITE}"/>')
    x = 40
    for s in (128, 64):
        out.append(f'<g transform="translate({x} {y + 140 - s})"><g transform="scale({s / 512})">{tile_master(512, 112)}</g></g>')
        out.append(label(f"app {s}", x, y + 162, size=11)); x += s + 40
    out.append(f'<g transform="translate({x} {y + 108})">{tile_32()}</g>'); out.append(label("32", x, y + 162, size=11)); x += 72
    out.append(f'<g transform="translate({x} {y + 124})">{tile_16()}</g>'); out.append(label("16", x, y + 162, size=11)); x += 64
    for s in (64, 32, 16):
        out.append(symbol(INK, RED, x, y + 140 - s, s)); out.append(label(f"{s}", x, y + 162, size=11)); x += s * SW / SH + 40
    # the favicons enlarged, pixel for pixel
    out.append(f'<g transform="translate({x + 20} {y + 12}) scale(4)" shape-rendering="crispEdges">{tile_32()}</g>')
    out.append(label("32 px, x4", x + 20, y + 162, size=11)); x += 128 + 40
    out.append(f'<g transform="translate({x + 20} {y + 76}) scale(4)" shape-rendering="crispEdges">{tile_16()}</g>')
    out.append(label("16 px, x4", x + 20, y + 162, size=11))
    plate("logo-set", W, y + 180, "".join(out))


def plate_construction():
    u = 10  # px per grid unit
    ox, oy = 80, 60
    out = []
    for i in range(SW + 1):
        out.append(f'<line x1="{ox + i * u}" y1="{oy}" x2="{ox + i * u}" y2="{oy + SH * u}" stroke="{LINE}" stroke-width="{1 if i % 3 else 1.6}"/>')
    for j in range(SH + 1):
        out.append(f'<line x1="{ox}" y1="{oy + j * u}" x2="{ox + SW * u}" y2="{oy + j * u}" stroke="{LINE}" stroke-width="{1 if j % 3 else 1.6}"/>')
    out.append(f'<g opacity="0.92">{symbol(INK, RED, ox, oy, SH * u)}</g>')
    bx, by, bw, bh = BAR
    ax = ox + SW * u + 40
    notes = [
        (oy + 10, "27 × 48 units: 9:16"),
        (oy + 40, "frame: 4 units thick"),
        (oy + 70, "corners: radius 5 outside, 1 inside"),
        (oy + by * u + 2, f"line: {bw:g} × {bh:g} units, 6 from each side"),
        (oy + by * u + 32, "its middle at 65% of the height,"),
        (oy + by * u + 56, "in the lower part, where captions go"),
    ]
    for y, t in notes:
        out.append(label(t, ax, y + 10, INK_2, 15, UI))
    out.append(f'<line x1="{ox + (bx + bw) * u + 6}" y1="{oy + (by + bh / 2) * u}" x2="{ax - 8}" y2="{oy + (by + bh / 2) * u}" stroke="{RED}" stroke-width="1.5"/>')
    plate("construction", 720, SH * u + 2 * oy, "".join(out), SHEET)


def plate_clear_space():
    out = []
    # horizontal lockup with its clear space: the symbol's width on every side
    size = 60
    svg, w, h = lockup_h("light", size)
    cap, _ = metrics(DISPLAY, size, WORD_W8)
    sw = 2 * cap * SW / SH
    x0, y0 = 60 + sw, 50 + sw
    out.append(f'<rect x="{x0 - sw}" y="{y0 - sw}" width="{w + 2 * sw}" height="{h + 2 * sw}" fill="{RED}" fill-opacity="0.08" stroke="{RED}" stroke-dasharray="6 5"/>')
    out.append(f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="none" stroke="{LINE}"/>')
    out.append(f'<g transform="translate({x0} {y0})">{svg}</g>')
    # a ghost symbol in each margin, the unit of the clear space
    out.append(f'<g opacity="0.25">{symbol(RED, RED, x0 - sw, y0, h)}{symbol(RED, RED, x0 + w, y0, h)}</g>')
    out.append(label("clear space: the symbol's width, on every side", x0 - sw, y0 + h + sw + 30, INK_2, 15, UI))
    # minimum sizes
    mx = x0 + w + sw + 90
    out.append(label("smallest", mx, 74, INK_2, 15, UI, 500))
    yy = 100
    for name, fn, hpx, note in (("horizontal", lockup_h, 24, "24 px tall · 8 mm in print"),
                                ("stacked", lockup_v, 64, "64 px tall · 20 mm"),
                                ("symbol", None, 16, "16 px · use the pixel favicon below 24")):
        if fn:
            capk = (hpx / 2) if fn is lockup_h else hpx / (3 + 0.9 + 1 + 1.3)
            sz = capk / (metrics(DISPLAY, 100, WORD_W8)[0] / 100)
            svg, ww, hh = fn("light", sz)
            out.append(f'<g transform="translate({mx} {yy})">{svg}</g>')
        else:
            out.append(symbol(INK, RED, mx, yy, hpx)); hh = hpx
        out.append(label(note, mx, yy + hh + 20, MUTED, 12))
        yy += hh + 56
    plate("clear-space", max(mx + 260, 0), max(yy, y0 + h + sw + 60), "".join(out), SHEET)


def plate_donts():
    cells = []
    size = 28
    svg, w, h = lockup_h("light", size)
    cap, _ = metrics(DISPLAY, size, WORD_W8)
    sh = 2 * cap
    sw = sh * SW / SH
    ww = word_width(size)
    words = wordmark(INK, sw + sw / 2, sh / 2 + cap / 2, size)
    D = [
        ("Don't stretch or squash it", f'<g transform="translate({w * 0.03:.1f} {h * 0.1:.1f}) scale(0.8 0.8)"><g transform="scale(1.3 1)">{svg}</g></g>', None),
        ("Don't recolour the line", symbol(INK, GOLD, 0, 0, sh) + words, None),
        ("Don't rotate or tilt it", f'<g transform="rotate(-8 {w / 2} {h / 2})">{svg}</g>', None),
        ("Don't add shadows or outlines",
         f'<g transform="translate(4 5)" opacity="0.35">{svg}</g>{lockup_h("light", size)[0]}', None),
        ("Don't move the symbol", wordmark(INK, 0, sh / 2 + cap / 2, size) + symbol(INK, RED, ww + sw / 2, 0, sh), None),
        ("Don't set the words in another font",
         symbol(INK, RED, 0, 0, sh) + label("Video Clipper", sw * 1.5, sh / 2 + cap / 2, INK, size * 0.92, UI, 300), None),
        ("Don't put it on a busy picture", f'<g transform="translate(-20 -26)">{source_scene()}</g>{lockup_h("dark", size)[0]}', "clip"),
        ("Don't use low contrast", lockup_h("dark", size)[0], SHEET),
    ]
    cw, ch, out = 300, 170, []
    for i, (t, body, bg) in enumerate(D):
        x0, y0 = (i % 4) * (cw + 16), (i // 4) * (ch + 16)
        inner = f'<g transform="translate({(cw - w) / 2:.1f} {(ch - 40 - h) / 2 + 6:.1f})">{body}</g>'
        if bg == "clip":
            inner = clip(0, 0, cw, ch - 40, f'<g transform="scale(0.9)">{source_scene()}</g>' + f'<g transform="translate({(cw - w) / 2:.1f} {(ch - 40 - h) / 2:.1f})">{lockup_h("dark", size)[0]}</g>')
        out.append(f'<g transform="translate({x0} {y0})"><rect width="{cw}" height="{ch}" rx="8" fill="{bg if bg and bg != "clip" else WHITE}" stroke="{LINE}"/>'
                   f'{inner}<path d="M14 {ch - 28}l10 10m0 -10l-10 10" stroke="{RED}" stroke-width="2.2"/>'
                   f'{label(t, 32, ch - 15, INK_2, 13, UI)}</g>')
    plate("donts", 4 * cw + 3 * 16, 2 * ch + 16, "".join(out), PAPER)


def _lum(hexc):
    c = [int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


PALETTE = [
    # name, hex, token, use, text colour on it
    ("Ink", INK, "--fg · theme-color", "words, the frame, dark backgrounds", MIST),
    ("Paper", PAPER, "--bg", "page background", INK),
    ("Sheet", SHEET, "--sheet", "panels, cards", INK),
    ("Clip red", RED, "--red", "the line; one accent per view", WHITE),
    ("Night", NIGHT, "--bg (dark)", "dark page background", MIST),
    ("Mist", MIST, "--fg (dark)", "words on dark", INK),
    ("Ember", EMBER, "--red (dark)", "the line on dark", "#1A0703"),
    ("Muted", MUTED, "--muted", "secondary text", WHITE),
    ("Lapis", LAPIS, "--lapis · --focus", "links, focus, Quran words", WHITE),
    ("Ochre", OCHRE, "--ochre", "warnings, doubtful words", WHITE),
    ("Caption gold", GOLD, "captions.py", "spoken word, surah tag: on video only", INK),
    ("Line", LINE, "--line", "rules and borders", INK),
]


def plate_palette():
    cw, ch, out = 280, 150, []
    for i, (name, hx, tok, use, fg) in enumerate(PALETTE):
        x0, y0 = (i % 4) * (cw + 14), (i // 4) * (ch + 14)
        on = WHITE if contrast(hx, WHITE) > contrast(hx, INK) else INK
        out.append(f'<g transform="translate({x0} {y0})"><rect width="{cw}" height="{ch}" rx="8" fill="{hx}" stroke="{LINE}"/>'
                   f'{label(name, 16, 34, fg, 19, UI, 500)}{label(hx, 16, 60, fg, 14)}'
                   f'{label(tok, 16, 100, fg, 11)}{label(use, 16, 120, fg, 11, UI)}'
                   f'{label(f"{contrast(hx, fg):.1f}:1", cw - 58, 34, fg, 11)}</g>')
    plate("palette", 4 * cw + 3 * 14, 3 * ch + 2 * 14, "".join(out), PAPER)


def plate_type():
    rows = [
        ("Reem Kufi 600", "display: the wordmark, page headings", DISPLAY, 600, "Long talks in. Shorts out.", 44, None),
        ("Readex Pro 300–600", "everything else: UI, body, buttons", UI, 400, "Select sentences in the transcript, or take a suggested moment.", 22, None),
        ("Spline Sans Mono 400", "timecodes, sizes, file names", MONO, 400, "00:41:07.20 – 00:42:15.08 · 9:16 · 1080 × 1920", 20, None),
        ("Noto Naskh Arabic 400–700", "Arabic text in the app: titles, transcript", NASKH, 600, "ا ب ت ث ج ح خ د ذ ر ز س ش ص ض ط ظ ع غ ف ق ك ل م ن ه و ي", 28, True),
        ("Amiri Quran", "Quran verses, only when quoted", QURAN, 400, VERSE, 34, True),
        ("Noto Sans Arabic Bold", "captions burned into shorts", CAPTION_AR, 700, VERSE, 30, True),
    ]
    W, out, y = 1200, [], 30
    for name, use, f, w8, sample, sz, rtl in rows:
        out.append(label(name, 30, y + 20, INK, 15, UI, 500))
        out.append(label(use, 30, y + 42, MUTED, 12, UI))
        d, tw = text_path(sample, f, sz, w8)
        x = (W - 30 - tw) if rtl else 330
        d, _ = text_path(sample, f, sz, w8, x, y + 24 + sz * 0.35)
        out.append(f'<path fill="{INK}" d="{d}"/>')
        y += max(70, sz * 2.1)
        out.append(f'<line x1="30" x2="{W - 30}" y1="{y - 8}" y2="{y - 8}" stroke="{LINE}"/>')
    plate("type", W, y + 10, "".join(out), SHEET)


def short_frame(x, y, h, body, accent=True):
    w = h * 9 / 16
    bg = (f'<g transform="scale({w / 108:.4f})"><rect width="108" height="192" fill="#1D2723"/><rect width="108" height="100" fill="#24312C"/>'
          '<ellipse cx="54" cy="176" rx="42" ry="58" fill="#7A2731"/><circle cx="54" cy="86" r="24" fill="#C99A7A"/>'
          '<path d="M30 79 q24 -32 48 0" fill="#2A2522"/></g>')
    return (f'<g transform="translate({x} {y})">' + clip(0, 0, w, h, bg + body, 14)
            + (f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="13" fill="none" stroke="{LINE if not accent else EMBER}" stroke-width="2"/>') + '</g>')


def pill(words, spoken, cx, cy, size):
    """The 'pill' preset: rounded box, the word being spoken in gold. Arabic, right to left."""
    gap = size * 0.3
    ws = [text_path(t, CAPTION_AR, size, 700)[1] for t in words]
    tot = sum(ws) + gap * (len(ws) - 1)
    px, bh = size * 0.62, size * 1.9
    out = [f'<rect x="{cx - tot / 2 - px:.1f}" y="{cy - bh / 2:.1f}" width="{tot + 2 * px:.1f}" height="{bh:.1f}" rx="{bh / 2:.1f}" fill="#000" fill-opacity="0.72"/>']
    x = cx + tot / 2
    for i, (t, tw) in enumerate(zip(words, ws)):
        x -= tw
        d, _ = text_path(t, CAPTION_AR, size, 700, x, cy + size * 0.3)
        out.append(f'<path fill="{GOLD if i == spoken else WHITE}" d="{d}"/>')
        x -= gap
    return "".join(out)


def plate_captions():
    H = 480
    w = H * 9 / 16
    out = []
    # 1 the default: box, white, as spoken; the surah tag above it while a verse is quoted
    out.append(short_frame(0, 0, H, tag(VERSE_TAG, w / 2, H * 0.83 - 44, 15) + caption(VERSE, w / 2, H * 0.83, 22)))
    # 2 pill, the spoken word in gold
    out.append(short_frame(w + 40, 0, H, pill(VERSE.split(" "), 1, w / 2, H * 0.83, 20)))
    names = ["box, the default: surah tag above", "pill: the spoken word in gold"]
    for i, n in enumerate(names):
        out.append(label(n, i * (w + 40), H + 28, INK_2, 13, UI))
    plate("captions", 2 * w + 40, H + 44, "".join(out), SHEET)


def build_plates():
    plate_logo_set()
    plate_construction()
    plate_clear_space()
    plate_donts()
    plate_palette()
    plate_type()
    plate_captions()


if __name__ == "__main__":
    os.chdir(HERE)
    parts = sys.argv[1:] or ["logo", "icons", "artwork", "plates"]
    for p in parts:
        globals()[f"build_{p}"]()
    print("done:", ", ".join(parts))
