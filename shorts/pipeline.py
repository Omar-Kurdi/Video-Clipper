"""The whole lecture -> short pipeline as one reusable call (CLI and web app)."""
import json
import math
import shutil
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from .captions import Overlay, Style, _rows, chunk, lines_of, load_style, map_words, style_from_dict
from .cut import joins, render_cut
from .plan import CutSettings, Segment, output_frames, plan
from .reframe import ReframeSettings, crop_path, ease_crop_across
from .render import LOUDNESS, render_vertical
from .transcribe import load_words, transcribe_ranges, words_path
from .util import gpu_encoder, probe

Progress = Callable[[str, float], None]  # (stage, 0..1 overall)

# rough share of total time per stage, for one overall progress bar
_STAGES = {"transcribe": (0.0, 0.15), "plan": (0.15, 0.2), "cut": (0.2, 0.35),
           "reframe": (0.35, 0.55), "render": (0.55, 1.0)}


@dataclass
class ShortOptions:
    ranges: list[tuple[float, float]]
    title: str | None = None
    style: str = "pill"              # preset name or path to a style .json
    style_data: dict | None = None   # inline style (same shape as the .json), wins over `style`
    font: str | None = None
    min_gap: float = 0.40
    transition: str = "morph"        # morph | fade | cut
    transition_frames: int = 4
    zoom: float = 1.0
    grade: bool = False
    speed: float = 1.0               # export speed (voice pitch is kept)
    harakat: str = "all"             # tashkeel in captions: all | quran (Quran only) | none
    caption_lang: str = "original"   # "original", or a translation's language code ("en", "ar")
    quran_tag: bool = True           # show the surah and ayah while a Quran verse is quoted
    follow: str = "main"             # framing: hold the "main" speaker, or cut to whoever is "talking"
    captions: bool = True
    language: str | None = "ar"
    model: str = "large-v3"
    device: str | None = None        # None: the GPU when there is one, else the CPU
    identity: dict | None = None     # camera analysis (cameras.json): lecturer + per-camera framing
    caption_edits: dict | None = None  # the user's caption splits/joins/timing, see caption_chunks
    even_volume: bool = True         # level the audio to the platforms' loudness (render.LOUDNESS)
    fit_to: float | None = None      # target length in seconds: cut shorter pauses, then speed up
    caption_lang2: str | None = None # a second caption line under the first, in this language
    extra: dict = field(default_factory=dict)


def _stage(progress: Progress | None, name: str):
    lo, hi = _STAGES[name]

    def cb(frac: float) -> None:
        if progress:
            progress(name, lo + (hi - lo) * max(0.0, min(1.0, frac)))
    cb(0.0)
    return cb


def resolve_style(o: ShortOptions) -> Style:
    style = style_from_dict(o.style_data) if o.style_data else load_style(o.style)
    if o.font:
        style = replace(style, captions=replace(style.captions, font=o.font),
                        title=replace(style.title, font=o.font))
    return style


def caption_words(words: list[dict], harakat: str) -> list[dict]:
    """Words as they should appear in captions (tashkeel kept, Quran-only, or removed)."""
    if harakat == "all":
        return words
    import re

    strip = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")
    return [w if (harakat == "quran" and w.get("quran")) else {**w, "w": strip.sub("", w["w"])} for w in words]


def in_ranges(words: list[dict], ranges) -> list[dict]:
    """The words whose middle is inside a chosen range. The cut pads each range
    a little, and a word just before the range would otherwise get a caption."""
    return [w for w in words if any(a <= (w["s"] + w["e"]) / 2 < b for a, b in ranges)]


def _spoken_inputs(video: Path, o: ShortOptions, segs, fps):
    """What spoken_chunks needs from the audio and the transcript:
    pause_of(a, b), the silence between two words in seconds (a cut counts as
    a long one: a new caption there, unless the speaker only hesitated after
    في، لم، أن…), and hard(a, b), a new line of the transcript starts at b.

    Pauses come from the audio, finer than the cut looks for them, not from
    word timings: the recognisers often stretch a word over the silence next
    to it. A word belongs to the stretch of speech it overlaps most."""
    from .plan import CutSettings, speech_spans

    cs = CutSettings(min_gap=0.12)
    speech = sorted(sp for a, b in o.ranges for sp in speech_spans(video, max(0.0, a - 0.1), b + 0.15, cs))
    pieces = [(float(s.f0 / fps), float(s.f1 / fps)) for s in segs]

    def which(spans, a, b):
        if not spans:
            return 0
        over = [min(e, b) - max(s, a) for s, e in spans]
        k = max(range(len(spans)), key=over.__getitem__)
        if over[k] > 0:
            return k
        mid = (a + b) / 2
        return min(range(len(spans)), key=lambda i: max(spans[i][0] - mid, mid - spans[i][1], 0))

    def pause_of(a, b) -> float:
        if len(a) < 6 or len(b) < 6:
            return max(0.0, b[1] - a[2])
        k1, k2 = which(speech, a[4], a[5]), which(speech, b[4], b[5])
        silence = max(0.0, speech[k2][0] - speech[k1][1]) if k2 > k1 else 0.0
        if which(pieces, a[4], a[5]) != which(pieces, b[4], b[5]):
            return max(silence, 1.0)
        return silence

    line_starts = set()
    if o.caption_lang == "original" and words_path(video).exists():
        data = json.loads(words_path(video).read_text(encoding="utf-8"))
        line_starts = {g["w0"] for g in data.get("segments", [])}
    return pause_of, (lambda a, b: len(b) > 3 and b[3] in line_starts)


def caption_chunks(o: ShortOptions, words: list[dict], segs, fps, d: int, ts,
                   video: Path | None = None) -> list[list]:
    """The captions exactly as the render burns them in: the transcript words
    of the chosen ranges, grouped into captions, with the user's edits.
    `o.caption_edits`: {"starts": [t], "joins": [t], "times": {"t": [a, b]}},
    words named by their start in the lecture (see captions.word_key); a
    caption whose first word is in "times" is shown from a to b (lecture time)."""
    from .captions import to_output, word_key

    ed = o.caption_edits or {}
    src = caption_words(in_ranges([{**w, "_i": k} for k, w in enumerate(words)], o.ranges), o.harakat)
    chunks = chunk(map_words(src, segs, fps, d, keep_all=True), ts,
                   starts={round(t, 2) for t in ed.get("starts", [])},
                   joins={round(t, 2) for t in ed.get("joins", [])},
                   **(dict(zip(("pause_of", "hard"), _spoken_inputs(video, o, segs, fps)))
                      if video and ts.split == "pauses" else {}))
    times = {round(float(k), 2): v for k, v in (ed.get("times") or {}).items()}
    for n, c in enumerate(chunks):
        span = times.get(word_key(c[0]))
        if not span:
            continue
        a, b = to_output(span[0], segs, fps, d), to_output(span[1], segs, fps, d)
        if b <= a:
            continue
        c0, c1 = c[0][1], max(c[-1][2], c[0][1] + 1e-3)
        f = lambda t: a + (t - c0) * (b - a) / (c1 - c0)
        chunks[n] = [(w[0], f(w[1]), f(w[2]), *w[3:]) for w in c]
    chunks.sort(key=lambda c: c[0][1])
    return chunks


def sub_chunks(video: Path, o: ShortOptions, segs, fps, d: int, ts) -> list[list]:
    """The second caption line (o.caption_lang2, a saved translation), timed
    with the sentences it translates; [] when there is none to show."""
    from .captions import sub_style

    if not (o.captions and o.caption_lang2 and o.caption_lang == "original"):
        return []
    words = in_ranges(translated_words(video, o.caption_lang2), o.ranges)
    return chunk(map_words(words, segs, fps, d, keep_all=True), sub_style(ts))


def translated_words(video: Path, lang: str) -> list[dict]:
    """Caption words from a saved translation of the full transcript."""
    from .translate import load, timed_words

    tr = load(video, lang)
    if tr is None or not words_path(video).exists():
        raise ValueError(f"no {lang} translation of this lecture yet")
    return timed_words(json.loads(words_path(video).read_text(encoding="utf-8")), tr)


def quran_tags(words: list[dict], segs, fps, d: int, lang: str = "ar") -> list[tuple[float, float, str]]:
    """(start, end, label) in output time for every quoted ayah in the short."""
    from .sources import quran_label

    tags: list[tuple[float, float, str]] = []
    i = 0
    while i < len(words):
        # one tag per ayah, following the recitation
        ref = words[i].get("ayah") or words[i].get("quran")
        j = i
        while j < len(words) and (words[j].get("ayah") or words[j].get("quran")) == ref:
            j += 1
        if ref:
            m = map_words(words[i:j], segs, fps, d)
            if m:
                label = quran_label(ref, lang)
                a, b = min(w[1] for w in m), max(w[2] for w in m)
                if tags and tags[-1][2] == label and a - tags[-1][1] < 1.0:
                    a = tags.pop()[0]
                tags.append((a, b, label))
        i = j
    return tags


def get_words(video: Path, o: ShortOptions, progress: Progress | None = None) -> list[dict]:
    """Full transcript if there is one; else (for captions) just the ranges."""
    if words_path(video).exists():
        return load_words(video)
    if not o.captions:
        return []
    cb = _stage(progress, "transcribe")
    words = transcribe_ranges(video, o.ranges, model=o.model, language=o.language, device=o.device)
    cb(1.0)
    return words


FIT_GAPS = (0.35, 0.30, 0.25, 0.20, 0.15)  # shorter pauses tried, longest first
MAX_FIT_SPEED = 1.5                        # faster than this and speech is hard to follow
FIT_MARGIN = 0.5                           # seconds kept free: YouTube's own encode runs a little longer and it
                                           # rounds up, so a file of exactly 3:00 is listed as 3:01, too long for a Short


def fit(video: Path, o: ShortOptions, words: list[dict]) -> tuple[ShortOptions, dict | None]:
    """With `o.fit_to`: the options that bring the short to that length. Cut
    pauses down to shorter ones first (only silence goes, never speech), then
    speed up with the voice's pitch kept, up to MAX_FIT_SPEED. The short ends
    FIT_MARGIN before the target, never after it. Returns the
    options to render with and what was done (None without a target)."""
    if not o.fit_to or not o.ranges:
        return o, None
    target = float(o.fit_to)
    aim = target - FIT_MARGIN
    base = o.speed or 1.0
    gap, dur = o.min_gap, None
    for g in (o.min_gap, *[g for g in FIT_GAPS if g < o.min_gap]):
        info, segs, _ = plan_short(video, replace(o, min_gap=g), words)
        d = float(output_frames(segs, o.transition_frames) / info.fps)
        if dur is None or d < dur - 0.05:  # a shorter threshold only counts if it shortens the short
            gap, dur = g, d
        if dur / base <= aim:
            break
    # rounded up: rounded down, the short would run over
    speed = base if dur / base <= aim else max(base, min(MAX_FIT_SPEED, math.ceil(dur / aim * 1000) / 1000))
    final = dur / speed
    return replace(o, min_gap=gap, speed=round(speed, 3)), {
        "target": target, "min_gap": gap, "speed": round(speed, 3), "final": round(final, 2),
        "fits": final <= aim + 0.05, "before": round(dur / base, 2)}


def plan_short(video: Path, o: ShortOptions, words: list[dict]):
    info = probe(video)
    cs = CutSettings(min_gap=o.min_gap, fade_frames=o.transition_frames)
    segs, firsts = plan(video, o.ranges, words, info.fps, info.duration, cs)
    return info, segs, firsts


def estimate(video: Path, o: ShortOptions, words: list[dict] | None = None) -> dict:
    """Cheap preview of what the cut will do (no rendering)."""
    o, fitted = fit(video, o, words if words is not None else [])
    info, segs, _ = plan_short(video, o, words if words is not None else [])
    n_out = output_frames(segs, o.transition_frames)
    return {"selected": sum(b - a for a, b in o.ranges),
            "duration": float(n_out / info.fps),
            "cuts": len(segs) - 1, "fit": fitted,
            "segments": [[float(s.f0 / info.fps), float(s.f1 / info.fps)] for s in segs]}


def caption_list(video: Path, o: ShortOptions) -> dict:
    """What the render would show, caption by caption (no rendering): for the
    editor's caption list and track. Times: "s"/"e" in the finished short,
    "src" in the lecture."""
    if not words_path(video).exists():
        return {"captions": [], "editable": False}
    words = load_words(video)
    if o.caption_lang != "original":
        words = translated_words(video, o.caption_lang)
    o, _ = fit(video, o, load_words(video))
    info, segs, _ = plan_short(video, o, load_words(video))
    ts = resolve_style(o).captions
    chunks = caption_chunks(o, words, segs, info.fps, o.transition_frames, ts, video)
    try:
        sub = sub_chunks(video, o, segs, info.fps, o.transition_frames, resolve_style(o).captions)
    except ValueError:  # no translation yet
        sub = []
    sp = o.speed or 1.0
    times = {round(float(k), 2): v for k, v in ((o.caption_edits or {}).get("times") or {}).items()}
    return {"editable": o.caption_lang == "original",
            "captions": [{"s": round(c[0][1] / sp, 2), "e": round(c[-1][2] / sp, 2),
                          "src": times.get(round(c[0][4], 2)) or [round(min(w[4] for w in c), 2), round(max(w[5] for w in c), 2)],
                          "timed": round(c[0][4], 2) in times,
                          "key": round(c[0][4], 2),
                          "words": [{"w": w[0], "i": w[3], "t": round(w[4], 2), "e": round(w[5], 2),
                                     "raw": words[w[3]]["w"] if w[3] is not None else w[0]} for w in c],
                          # words per line where the render wraps it (the preview draws the same lines)
                          **({"rows": [len(r) for r in _rows(tuple(w[0] for w in c), ts, 960)]} if lines_of(ts) > 1 else {})}
                         for c in chunks],
            "sub": [{"s": round(c[0][1] / sp, 2), "e": round(c[-1][2] / sp, 2),
                     "src": [round(min(w[4] for w in c), 2), round(max(w[5] for w in c), 2)],
                     "text": " ".join(w[0] for w in c)} for c in sub]}


def make_short(video: Path, out: Path, o: ShortOptions, progress: Progress | None = None,
               keep_temp: bool = False, log: Callable[[str], None] = print,
               report: Path | None = None) -> dict:
    """Render the short. `report` (optional) receives the exact plan used —
    segments, transitions and the crop of every frame — for verification."""
    words = get_words(video, o, progress)
    if o.captions and o.caption_lang != "original":
        words = translated_words(video, o.caption_lang)
    # cut exactly as the editor previewed it: the plan only uses the lecture's
    # full transcript (as the estimate/preview does), never range-only words
    plan_words = load_words(video) if words_path(video).exists() else []
    cb = _stage(progress, "plan")
    o, fitted = fit(video, o, plan_words)
    if fitted:
        log(f"fit into {fitted['target']:.0f}s: pauses over {fitted['min_gap']:.2f}s cut, "
            f"{fitted['speed']:.2f}x speed, {fitted['final']:.1f}s")
    info, segs, firsts = plan_short(video, o, plan_words)
    fps, d = info.fps, o.transition_frames
    n_out = output_frames(segs, d)
    log(f"{len(segs)} segments, {len(segs) - 1} cuts, {float(n_out / fps):.1f}s output; "
        + ("encoding on the GPU (NVENC)" if gpu_encoder() else "GPU encoder unavailable, encoding on the CPU (slower)"))
    cb(1.0)

    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="shorts-", dir=out.parent))
    try:
        (work / "segments.json").write_text(json.dumps(
            [{"src_start": float(s.f0 / fps), "src_end": float(s.f1 / fps)} for s in segs], indent=1))
        cut = work / "cut.mkv"
        cb = _stage(progress, "cut")
        render_cut(video, segs, fps, d, cut, work, on_progress=cb)
        cb(1.0)

        js = joins(segs, d)
        range_joins = [js[i - 1].cut for i in firsts[1:]]
        cb = _stage(progress, "reframe")
        path = crop_path(cut, ReframeSettings(zoom=o.zoom, follow=o.follow), forced=range_joins,
                         on_frame=lambda i: cb(i / n_out), identity=o.identity)

        # same camera -> synthesized transition; camera change -> clean hard cut
        windows, hard = {}, 0
        for j in js:
            if (o.transition == "cut"
                    or any(j.start <= c <= j.start + d for c in path.camera_changes)
                    or path.looks_different(j.start - 1, j.start + d)):
                hard += 1
                continue
            windows[j.start] = o.transition
            ease_crop_across(path, j.start, d)
        log(f"transitions: {len(windows)} {o.transition}, {hard} hard cuts")

        overlay = None
        tags = quran_tags(plan_words, segs, fps, d, "ar" if o.caption_lang in ("original", "ar") else o.caption_lang) \
            if o.quran_tag and o.captions else []  # the tag belongs with the captions
        if o.captions or o.title or tags:
            style = resolve_style(o)
            chunks = caption_chunks(o, words, segs, fps, d, style.captions, video) if o.captions else []
            sub = sub_chunks(video, o, segs, fps, d, style.captions)
            overlay = Overlay(chunks, style, o.title, tags, sub)

        cb = _stage(progress, "render")
        render_vertical(cut, path, fps, windows, d, overlay, out, o.grade,
                        on_frame=lambda i: cb(i / n_out), speed=o.speed,
                        loudness=LOUDNESS if o.even_volume else None)
        cb(1.0)
        if report is not None:
            report.write_text(json.dumps({
                "fps": [fps.numerator, fps.denominator], "fade": d,
                "segments": [[s.f0, s.f1] for s in segs],
                "windows": {str(k): v for k, v in windows.items()},
                "xs": path.xs.tolist(), "ys": path.ys.tolist(),
                "cws": path.cws.tolist(), "chs": path.chs.tolist(),
            }))
        return {"duration": float(n_out / fps) / o.speed, "cuts": len(segs) - 1,
                "hard_cuts": hard, "camera_changes": len(path.camera_changes)}
    finally:
        if keep_temp:
            log(f"intermediates kept in {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)


__all__ = ["ShortOptions", "make_short", "estimate", "get_words", "resolve_style", "Segment"]
