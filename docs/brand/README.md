# Video Clipper brand

How Video Clipper looks and sounds: the logo, colours, type, captions,
artwork and words. Everything here is built from what the app already uses
(`web/src/styles.css`, `web/index.html`, `shorts/captions.py`). Video Clipper
is part of [FurqanLabs](https://furqanlabs.com).

All files are made by [`build.py`](build.py) (see [Files](#files)). Use the
SVGs where you can and the PNGs where an SVG won't do.

## The logo

![The logo in its four colourways, the stacked lockups, the app icon and the symbol at 64, 32 and 16 px](plates/logo-set.png)

**The symbol** is a 9:16 frame with one red line in it: the part of a long
talk that goes in the short. The frame is the shape of every short Video
Clipper makes; the line sits low in it, where captions go.

**The wordmark** is "Video Clipper" in Reem Kufi SemiBold (600), the app's
display face, with a little more space between the words than the font's own.
It is always in Latin letters, in this one font, and never translated.

**Lockups**

| | |
|---|---|
| Horizontal (the default) | [`logo/lockup-horizontal-*.svg`](logo/) The symbol is twice the capital height, centred on the capitals; the gap is half the symbol's width. |
| Stacked (for square spaces) | [`logo/lockup-stacked-*.svg`](logo/) The symbol above, "Video" and "Clipper" on two lines under it. |
| Symbol alone | [`logo/symbol-*.svg`](logo/) Where the name is already written next to it, or there is no room. |
| Wordmark alone | [`logo/wordmark-*.svg`](logo/) Rarely; prefer a lockup. |

**Colourways**: each comes as `-light`, `-dark`, `-black` and `-white`.

- **light**: ink words and frame, clip red line, on Paper or Sheet. The default.
- **dark**: Mist words and frame, Ember line, on Ink or Night.
- **black**: all Ink, for one-colour print and stamps.
- **white**: all white, on Clip red or on a photo dark enough to read it.

The line is red or the same colour as the frame. Nothing else.

### Construction

![The symbol on its 27 by 48 grid](plates/construction.png)

The symbol is drawn on a grid 27 units wide and 48 high (9:16). The frame
is 4 units thick, its corners have a radius of 5 outside and 1 inside. The
line is 15 by 4.5 units, 6 units in from each side, its middle at 65% of
the height.

This mark is the one in `web/src/Mark.tsx` redrawn: that one is a 2:3 frame
(16 × 24) with a thinner line; this one is a true 9:16 with a heavier frame
so it holds up at small sizes.

### Clear space and smallest size

![Clear space of one symbol width around the lockup; the smallest sizes](plates/clear-space.png)

Keep the symbol's width clear on every side of a lockup: no text, edges or
other logos inside it.

| | Smallest on screen | Smallest in print |
|---|---|---|
| Horizontal lockup | 24 px tall | 8 mm tall |
| Stacked lockup | 64 px tall | 20 mm tall |
| Symbol | 16 px tall | 5 mm tall |

Below 24 px use the favicon files, which are drawn pixel by pixel.

### Don't

![Eight ways not to use the logo](plates/donts.png)

- Don't stretch, squash, rotate or tilt it.
- Don't recolour the line (no gold, no blue) or the frame.
- Don't add shadows, outlines, glows or gradients.
- Don't move the symbol to the right of the words or above one word.
- Don't set the words in another font, or retype them.
- Don't put it on a busy picture or on a colour it barely shows on. Use the
  white version on a darkened photo, or put it on Ink.

## Icons

| File | Use |
|---|---|
| [`icons/favicon.svg`](icons/favicon.svg), [`favicon.ico`](icons/favicon.ico) (16, 32, 48) | Browser tab. The 32 and 16 px drawings sit on the pixel grid. |
| [`icons/apple-touch-icon.png`](icons/apple-touch-icon.png) (180) | iOS home screen. Square; iOS rounds it. |
| [`icons/icon-192.png`](icons/icon-192.png), [`icon-512.png`](icons/icon-512.png) | Web app manifest, `"purpose": "any"`. |
| [`icons/icon-maskable-512.png`](icons/icon-maskable-512.png) | Manifest, `"purpose": "maskable"`. The symbol stays inside the middle 80%. |

Every icon is the dark green tile (Ink, the app's `theme-color`) with the
symbol in Mist and Ember, so it shows on light and dark tab bars alike.

## Colour

![The palette with hex values, CSS tokens, uses and contrast ratios](plates/palette.png)

The numbers on each swatch are its contrast with the text on it.

| Name | Hex | Token | Use |
|---|---|---|---|
| Ink | `#16211D` | `--fg`, `theme-color` | Words, the frame, dark backgrounds |
| Paper | `#E6E8E3` | `--bg` | Page background |
| Sheet | `#F3F4F0` | `--sheet` | Panels, cards |
| Clip red | `#B8321F` | `--red` | The line; the one accent in a view |
| Night | `#0F1613` | `--bg` (dark) | Dark page background |
| Mist | `#E3E8E4` | `--fg` (dark) | Words on dark |
| Ember | `#EF5A43` | `--red` (dark) | The line and the accent on dark |
| Muted | `#4F5A55` | `--muted` | Secondary text |
| Lapis | `#2445A0` | `--lapis`, `--focus` | Links, focus rings, Quran words in the transcript, a frame placed by hand |
| Ochre | `#A87A1E` | `--ochre` | Warnings, doubtful words. Text in it uses `--ochre-text` `#7A5410`. |
| Caption gold | `#FFD54A` | `shorts/captions.py` | The spoken word and the surah tag, on video only |
| Line | `#C9CDC5` | `--line` | Rules and borders |

Mostly Ink and Paper (or Night and Mist), with red used once: for the line,
the main button, or the one word that matters. Red is not for errors (those
are `--err` `#7A2214`, darker and always with words). Gold belongs to
captions on video; don't use it in the app or in print.

## Type

![The six faces with what each is for](plates/type.png)

| Face | Weights | For |
|---|---|---|
| **Reem Kufi** | 500, 600 | The wordmark and headings |
| **Readex Pro** | 300–600 | Everything else: body, buttons, labels |
| **Spline Sans Mono** | 400, 500 | Timecodes, sizes, file names, code |
| **Noto Naskh Arabic** | 400–700 | Arabic in the app: titles, transcript |
| **Amiri Quran** | 400 | Quran verses, only when quoted |
| **Noto Sans Arabic** | 700 | Captions burned into the shorts |

All are free (SIL Open Font License) from Google Fonts. Headings are in
sentence case.

## Arabic and right to left

- Arabic text runs right to left, in its own block with `dir="rtl"` and
  `lang="ar"`; mixed lists use `dir="auto"`. Latin words and numbers inside
  stay left to right.
- Arabic gets one of the Arabic faces above, never Reem Kufi's Latin or a
  Latin fallback. Set it at least as large as the Latin around it (library
  titles: Naskh 600 at 19 px beside Readex Pro at 18 px).
- Quran verses are set in Amiri Quran where the app shows them as verses, and quoted exactly, with
  their harakat, from a checked source. Name the surah and ayah next to them
  ("Al-Baqarah 153"), in Latin letters as the app does.
- The logo does not flip in right-to-left layouts. The symbol stays to the
  left of the words.
- There is no Arabic name. "Video Clipper" stays in Latin letters on Arabic
  pages too.

## Captions

![The default caption with its surah tag, and the pill caption with the spoken word in gold](plates/captions.png)

Captions are what people see most, so they come first in every short:

- **Box, the default**: Noto Sans Arabic Bold, white, on a black box at 60%,
  corners rounded, centred at 83% of the height. Split as spoken: a caption
  ends where the speaker pauses.
- **Pill**: a fully rounded box at 72%, the word being spoken in Caption gold.
- While a verse is quoted, a small gold line above the caption names the
  surah and ayah.
- Keep captions inside the frame's safe area, clear of each app's buttons
  and bar. The editor shows the TikTok safe area on the preview.

Other looks (outline, phrase, minimal) are in `shorts/captions.py`; a
channel can set its own colours in a style file (`styles/example.json`).

## Illustration

![Social image: the logo, the headline and the illustration of a source and its short](artwork/og-image.png)

The illustration is the welcome page's: flat shapes with no outlines, in
the greens of the palette, people drawn as a circle head, a cap of hair and
an oval body. It always shows the same idea: a wide 16:9 source, the red
9:16 frame on the person talking, and the short that comes out, with its
caption. Ember marks the frame and the short; nothing else is red.

Don't use stock photos of phones, play buttons, film strips or scissors. Show
the real thing: a talk, a frame, a caption.

## Voice

Write the way the README and the app do: plain, concrete sentences that
say what happens.

- Say what the thing does, with the numbers. "An hour takes about 20
  minutes on a 16-thread CPU", not "blazing fast".
- One idea per sentence. Short words. Active verbs.
- Name things by what the user sees: "the transcript", "the 9:16 frame",
  "Render". Not "AI-powered content engine".
- Say what went wrong and what to do next. "Import failed. Remove it and add
  the video again."
- No exclamation marks, no hype ("revolutionary", "magic", "effortless"), no
  emoji in product text.
- Respectful with religious material: Quran verses are quoted exactly and
  named; a speaker is named as the talk names them.

| Instead of | Write |
|---|---|
| Supercharge your content with AI clipping! | Turn a long talk into 9:16 shorts. |
| Our smart engine detects silence | Pauses are found from the audio and cut smoothly. |
| Oops! Something went wrong | Import failed. Remove it and add the video again. |
| Auto-magic captions | Captions timed word by word, right to left for Arabic. |

**Lines to reuse**

- Name with tagline: *Video Clipper · Shorts from long talks*
- Headline: *Long talks in. Shorts people finish, out.*
- One line: *Turn lectures, sermons and podcasts into 9:16 shorts: pauses cut
  smoothly, the frame follows the speaker, captions timed word by word, right
  to left for Arabic.*

## Artwork

| File | Size | Where |
|---|---|---|
| [`artwork/og-image.png`](artwork/og-image.png) | 1200 × 630 | Link previews (`og:image`) for video.furqanlabs.com |
| [`artwork/github-social-preview.png`](artwork/github-social-preview.png) | 1280 × 640 | GitHub repository settings → Social preview |
| [`artwork/readme-banner.png`](artwork/readme-banner.png) | 1280 × 320 | Top of the README |
| [`artwork/profile-picture.png`](artwork/profile-picture.png) | 800 × 800 | YouTube and TikTok profile picture (shown as a circle) |
| [`artwork/youtube-banner.png`](artwork/youtube-banner.png) | 2560 × 1440 | YouTube channel banner; the name and illustration sit in the 1546 × 423 every device shows |

![README banner](artwork/readme-banner.png)

![YouTube channel banner](artwork/youtube-banner.png)

<img src="artwork/profile-picture.png" width="160" alt="Profile picture: the symbol on Ink">

## Files

```
docs/brand/
  README.md        this book
  build.py         makes every file below
  textpath.py      sets text as outlines (HarfBuzz shaping, so Arabic joins)
  logo/            symbol, wordmark, horizontal and stacked lockups × light, dark, black, white (SVG; PNGs in logo/png)
  icons/           favicon.svg/.ico/PNGs, apple-touch-icon, manifest icons
  artwork/         social image, GitHub preview, README banner, profile picture, YouTube banner (SVG + PNG)
  plates/          the pictures in this book
```

To change something, edit the numbers in `build.py` and run it again:

```bash
pip install fonttools uharfbuzz pillow
```

```bash
python docs/brand/build.py
```

It needs `rsvg-convert` (librsvg) for the PNGs. The fonts are fetched once
from [github.com/google/fonts](https://github.com/google/fonts) into
`docs/brand/fonts/`, which git ignores. Text in the SVGs is outlined, so
they look right without the fonts installed.
