"""Media work for the web app: import, analysis for the timeline, live previews."""
import json
import re
import subprocess
import sys
import threading
from functools import lru_cache
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

from shorts.captions import Overlay, chunk, style_from_dict
from shorts.pipeline import caption_words, translated_words
from shorts.reframe import DETECT_WIDTH, _detector, crop_size
from shorts.render import compose
from shorts.transcribe import load_words, words_path
from shorts.util import encode_args

from . import store
from .transcript_edit import add_missing, replace_word, splice

PEAKS_PER_SEC = 20
BROWSER_CODECS = {"h264", "vp8", "vp9", "av1"}
BROWSER_FORMATS = ("mp4", "mov", "webm", "matroska")  # ffprobe format_name fragments


def ffprobe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height,avg_frame_rate:format=duration,format_name",
         "-of", "json", str(path)], check=True, capture_output=True, text=True).stdout
    d = json.loads(out)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    num, den = (int(x) for x in v["avg_frame_rate"].split("/"))
    return {"duration": float(d["format"]["duration"]), "width": v["width"], "height": v["height"],
            "fps": round(num / den, 3) if den else 0, "codec": v["codec_name"],
            "format": d["format"]["format_name"],
            "has_audio": any(s["codec_type"] == "audio" for s in d["streams"])}


# ---------- import ----------

# the app's own yt-dlp, not whichever is first on PATH (a system Python upgrade can break that one)
YT_DLP = [sys.executable, "-m", "yt_dlp"]


def download(url: str, lid: str, report) -> dict:
    d = store.lecture_dir(lid)
    r = subprocess.run([*YT_DLP, "--no-playlist", "--print", "%(title)s", "--skip-download", url],
                       capture_output=True, text=True)
    if r.returncode != 0:
        why = [l for l in r.stderr.splitlines() if l.startswith("ERROR")] or r.stderr.strip().splitlines()[-1:]
        raise RuntimeError(f"yt-dlp: {why[-1] if why else 'failed'}")
    title = r.stdout.strip().splitlines()[-1]
    store.update_lecture(lid, title=title)
    # -N: fragmented formats (HLS/DASH) come down over several connections at once
    proc = subprocess.Popen(
        [*YT_DLP, "--no-playlist", "--newline", "-N", "4", "-f",
         "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*[height<=1080]+ba/b",
         "--merge-output-format", "mp4", "-o", str(d / "source.%(ext)s"), url],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    pct = re.compile(r"\[download\]\s+([\d.]+)%")
    rate = re.compile(r" at\s+~?\s*([\d.]+\s*[KMG]iB/s)(?:\s+ETA\s+([\d:]+))?")
    part, tail = "video", []
    for line in proc.stdout:
        tail = (tail + [line.strip()])[-20:]
        if "Destination:" in line:  # the video comes first, then the audio, each from 0%
            part = "audio" if line.rstrip().endswith((".m4a", ".opus", ".mp3")) else "video"
        m = pct.search(line)
        if m:
            r = rate.search(line)
            speed = r.group(1).replace("iB", "B").replace(" ", "") if r else ""
            eta = f", {r.group(2)} left" if r and r.group(2) else ""
            report(progress=float(m.group(1)) / 100, stage=f"downloading {part}",
                   message=f"{speed}{eta}" if speed else "")
    if proc.wait() != 0:
        why = [l for l in tail if l.startswith("ERROR")]
        raise RuntimeError(f"yt-dlp: {why[-1]}" if why else "yt-dlp failed")
    src = next(p for p in d.glob("source.*") if p.suffix not in (".part", ".ytdl", ".json"))
    store.update_lecture(lid, source=src.name)
    return {"title": title}


# ---------- analysis ----------

def _waveform(src: Path, duration: float) -> list[int]:
    sr = 8000
    hop = sr // PEAKS_PER_SEC
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-ac", "1", "-ar", str(sr),
                             "-f", "s16le", "-"], stdout=subprocess.PIPE)
    peaks, rest = [], np.zeros(0, dtype=np.int16)
    while True:
        buf = proc.stdout.read(hop * 2 * 2000)
        if not buf:
            break
        x = np.concatenate([rest, np.frombuffer(buf, dtype=np.int16)])
        n = len(x) // hop
        if n:
            peaks.append(np.abs(x[:n * hop].reshape(n, hop).astype(np.int32)).max(axis=1))
        rest = x[n * hop:]
    proc.wait()
    p = np.concatenate(peaks) if peaks else np.zeros(1)
    ref = max(1.0, float(np.percentile(p, 99)))
    return [int(v) for v in np.clip(p / ref * 100, 0, 100).round()]


def _speech(src: Path) -> list[list[float]]:
    from faster_whisper.audio import decode_audio
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    audio = decode_audio(str(src), sampling_rate=16000)
    spans = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=150, speech_pad_ms=0,
                                                    min_speech_duration_ms=120))
    return [[round(s["start"] / 16000, 3), round(s["end"] / 16000, 3)] for s in spans]


def analyze(lid: str, report) -> dict:
    src = store.source_path(lid)
    d = store.lecture_dir(lid)
    report(progress=0.02, stage="probing")
    info = ffprobe(src)
    store.update_lecture(lid, **info)

    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{info['duration'] * 0.1:.2f}", "-i", str(src),
                    "-frames:v", "1", "-vf", "scale=480:-2", str(d / "thumb.jpg")], check=True)

    playable = info["codec"] in BROWSER_CODECS and any(f in info["format"] for f in BROWSER_FORMATS)
    if not playable:
        report(progress=0.1, stage="making a browser preview")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", "scale=-2:720",
                        *encode_args(28), "-c:a", "aac", "-b:a", "128k",
                        "-movflags", "+faststart", str(d / "proxy.mp4")], check=True)

    report(progress=0.4, stage="reading the audio")
    (d / "waveform.json").write_text(json.dumps({"rate": PEAKS_PER_SEC,
                                                 "peaks": _waveform(src, info["duration"])}))
    report(progress=0.7, stage="finding pauses")
    (d / "speech.json").write_text(json.dumps(_speech(src)))
    report(progress=0.85, stage="finding the speaker and cameras")
    cameras(lid)
    store.update_lecture(lid, status="ready")
    return info


def cameras_path(lid: str) -> Path:
    return store.lecture_dir(lid) / "source.cameras.json"


def cameras(lid: str, report=None) -> dict:
    """Camera positions + lecturer identity (analysed once, cached)."""
    from shorts.cameras import load_or_analyze

    return load_or_analyze(store.source_path(lid), cameras_path(lid),
                           (lambda f: report(progress=f)) if report else None,
                           thumbs=store.lecture_dir(lid) / "cameras")


def save_cameras(lid: str, data: dict) -> None:
    cameras_path(lid).write_text(json.dumps({k: v for k, v in data.items() if not k.startswith("_")}))


def framing_track(lid: str) -> list[list[float]] | None:
    """[time, x, y, camera, zoom] of the intended framing for every analysed
    sample (manual > lecturer > camera > centre), in that sample's own frame
    coordinates: what the in-browser preview and the frame guide show."""
    from shorts.cameras import to_frame

    p = cameras_path(lid)
    if not p.exists():
        return None
    data = json.loads(p.read_text())
    if data.get("version") != 2:
        return None
    geo = tuple(data["geo"])
    by_id = {c["id"]: c for c in data["cameras"]}
    out = []
    for t, cid, x, y, Hs in data["samples"]:
        cam = by_id.get(cid, {})
        if cam.get("manual") and (Hs or x is None):  # unsure it is this angle: the speaker, as in the render
            mx, my = cam["manual"]["x"], cam["manual"].get("y", 0.36)
            fx, fy = to_frame(Hs, mx, my, geo) if Hs else (mx, my)
        elif x is not None:
            fx, fy = x, y
        elif cam.get("auto"):
            ax, ay = cam["auto"]["x"], cam["auto"]["y"]
            fx, fy = to_frame(Hs, ax, ay, geo) if Hs else (ax, ay)
        else:
            fx, fy = 0.5, 0.4
        out.append([t, round(fx, 4), round(fy, 4), cid, cam.get("zoom")])
    # samples are seconds apart: switch angles where the picture actually cuts,
    # not halfway between two samples (which framed one angle as the other)
    cuts = _cut_times(lid, [(a[0], b[0], a[3], b[3]) for a, b in zip(out, out[1:]) if a[3] != b[3]])
    full = []
    for a, b in zip(out, out[1:] + [None]):
        full.append(a)
        if b is not None and a[3] != b[3]:
            # not searched yet: most cuts are at the later sample (a keyframe)
            tc = cuts.get(f"{a[0]}-{b[0]}", b[0])
            tc = a[0] + 0.1 if tc is None else tc  # never on the earlier angle: it cut right away
            if tc - 0.02 > a[0]:
                full.append([round(tc - 0.02, 3), *a[1:]])
            if tc < b[0]:
                full.append([round(tc, 3), *b[1:]])
    return full


_cutting: set[str] = set()
CUTS_VERSION = 2  # cuts found by an older angle finder are looked for again


def _cut_times(lid: str, pairs: list[tuple[float, float, int, int]]) -> dict[str, float | None]:
    """Where the picture switches between two samples of different angles: the
    frame after the last one the render's own angle finder still puts on the
    earlier angle. Found in the background (a few seconds per hour of video)
    and cached per pair of samples; until then the preview switches halfway."""
    cache = store.lecture_dir(lid) / "cuts.json"
    known = json.loads(cache.read_text()) if cache.exists() else {}
    if known.get("version") != CUTS_VERSION:
        known = {"version": CUTS_VERSION}
    todo = [(a, b, c, d) for a, b, c, d in pairs if f"{a}-{b}" not in known]
    if todo and lid not in _cutting:
        _cutting.add(lid)
        threading.Thread(target=_find_cuts, args=(lid, todo, known, cache), daemon=True).start()
    return known


def _find_cuts(lid: str, todo, known: dict, cache: Path) -> None:
    from shorts.cameras import GEO_W, locator

    try:
        loc = locator(cameras(lid))
        if loc is None:
            return
        meta = store.get_lecture(lid)
        w, h = GEO_W, round(GEO_W * meta["height"] / meta["width"]) // 2 * 2
        src = str(store.source_path(lid))
        for a, b, c0, c1 in todo:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a + 0.05:.3f}", "-i", src,
                                  "-an", "-vf", f"fps=10,scale={w}:{h}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"],
                                 capture_output=True).stdout
            frames = np.frombuffer(raw, np.uint8)[: len(raw) // (w * h * 3) * w * h * 3].reshape(-1, h, w, 3)
            # cuts are mostly at the later sample (a keyframe), so look back from there
            k, run = None, len(frames)
            for j in range(len(frames) - 1, -1, -1):
                found = loc.locate(frames[j])
                cid = found[0]["id"] if found else None
                if cid == c1 and run == j + 1:
                    run = j  # the later angle, unbroken up to the end
                elif cid == c0 or (cid is not None and cid != c1 and run < len(frames)):
                    k = j
                    break
            if k is None and 0 < run < len(frames):
                k = run - 1
            known[f"{a}-{b}"] = None if k is None else round(min(b, a + (k + 1) / 10), 2)
        cache.write_text(json.dumps(known))
    finally:
        _cutting.discard(lid)


def speaker_track(lid: str) -> list[list[float]]:
    """Coarse speaker position for in-browser previews: the main face on every
    keyframe, as [time, x, y] with x/y normalised to the frame. Cached."""
    track = framing_track(lid)
    if track is not None:
        return track
    cache = store.lecture_dir(lid) / "speaker.json"
    if cache.exists():
        return json.loads(cache.read_text())
    meta = store.get_lecture(lid)
    src = store.source_path(lid)
    w = DETECT_WIDTH
    h = round(meta["height"] * w / meta["width"]) // 2 * 2
    proc = subprocess.Popen(
        ["ffmpeg", "-v", "info", "-skip_frame", "nokey", "-i", str(src), "-an",
         "-vf", f"scale={w}:{h},showinfo", "-fps_mode", "passthrough",
         "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    times: list[float] = []

    def read_err():
        for line in proc.stderr:
            m = re.search(rb"pts_time:([\d.]+)", line)
            if m:
                times.append(float(m.group(1)))
    t_err = threading.Thread(target=read_err, daemon=True)
    t_err.start()
    det = _detector(w, h)
    out, prev, k = [], None, 0
    size = w * h * 3
    while True:
        buf = proc.stdout.read(size)
        if len(buf) < size:
            break
        frame = np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 3)
        _, faces = det.detect(frame)
        if faces is not None and len(faces):
            if prev is None:
                f = max(faces, key=lambda f: f[2] * f[3] * f[14])
            else:
                f = min(faces, key=lambda f: abs(f[0] + f[2] / 2 - prev) - f[2])
            prev = f[0] + f[2] / 2
            out.append((k, round(float(prev / w), 4), round(float((f[1] + f[3] / 2) / h), 4)))
        k += 1
    proc.wait()
    t_err.join(timeout=5)
    track = [[round(times[i], 3), x, y] for i, x, y in out if i < len(times)]
    cache.write_text(json.dumps(track))
    return track


def playback_path(lid: str) -> Path:
    proxy = store.lecture_dir(lid) / "proxy.mp4"
    return proxy if proxy.exists() else store.source_path(lid)


def edit_segment(lid: str, k: int, text: str | None) -> dict:
    """Replace the text of sentence k (None = revert to what was recognised).

    Timings are kept: words that stay keep their own, as in edit_words (only
    the changed words share the time of the ones they replace). Sharing the
    whole sentence's time out by length instead lost every word's heard time
    whenever an edit changed the word count. The recognised words are kept so
    the edit can be undone.
    """
    data = transcript(lid)
    if data is None:
        raise KeyError("transcript")
    segs, words = data["segments"], data["words"]
    seg = segs[k]
    old = words[seg["w0"]:seg["w1"]]
    if text is not None and len(text.split()) != len(old) and text.split():
        return edit_words(lid, seg["w0"], seg["w1"], text)
    if text is None:
        new = seg.pop("orig", old)
        seg.pop("edited", None)
    else:
        tokens = text.split()
        if not tokens:
            raise ValueError("a sentence can't be empty")
        seg.setdefault("orig", old)
        if len(tokens) == len(old):
            new = [{k: v for k, v in w.items() if k not in ("flag", "alts", "why", "checked")} | {"w": t}
                   for w, t in zip(old, tokens)]
        else:
            s0, s1 = seg["s"], seg["e"]
            total = sum(len(t) + 1 for t in tokens)
            new, t = [], s0
            for tok in tokens:
                dur = (s1 - s0) * (len(tok) + 1) / total
                new.append({"w": tok, "s": round(t, 3), "e": round(t + dur * 0.92, 3)})
                t += dur
        seg["edited"] = True
    splice(data, k, seg["w0"], seg["w1"], new)
    _save(store.source_path(lid), data)
    return data


def edit_words(lid: str, i0: int, i1: int, text: str) -> dict:
    """Replace the text of words i0..i1-1 (a caption) in the transcript, which
    may cover parts of two sentences. Only the words that changed change: a
    word keeps its timing, and where words were added or removed the new ones
    share the time of the ones they replace (an added word shares a
    neighbour's). Every other word keeps its own timing and marks."""
    import difflib

    data = transcript(lid)
    if data is None:
        raise KeyError("transcript")
    tokens = text.split()
    if not tokens:
        raise ValueError("a caption can't be empty")
    words, segs = data["words"], data["segments"]
    if not 0 <= i0 < i1 <= len(words):
        raise IndexError("words")
    old = [w["w"] for w in words[i0:i1]]
    seg_of = lambda i: next(k for k, g in enumerate(segs) if g["w0"] <= i < g["w1"])  # noqa: E731
    before = {k: [dict(w) for w in words[g["w0"]:g["w1"]]] for k, g in enumerate(segs) if g["w0"] < i1 and g["w1"] > i0}
    plain = lambda w: {k: v for k, v in w.items() if k not in ("flag", "alts", "why", "checked")}  # noqa: E731
    touched = set()
    # the changed stretches, last first, so the indices of earlier ones stay right
    for tag, a0, a1, b0, b1 in reversed(difflib.SequenceMatcher(None, old, tokens, autojunk=False).get_opcodes()):
        if tag == "equal":
            continue
        a, b, new_t = i0 + a0, i0 + a1, tokens[b0:b1]
        if a == b:  # added words share the time of the word before them (or after, at the start)
            if a0 > 0:
                a, new_t = a - 1, [words[a - 1]["w"]] + new_t
            else:
                b, new_t = b + 1, new_t + [words[b]["w"]]
        # the stretch may run over a sentence's end: each sentence gets its share of the new words
        parts, i = [], a
        while i < b:
            k = seg_of(i)
            j = min(b, segs[k]["w1"])
            parts.append((k, i, j))
            i = j
        shares, used, done = [], 0, 0
        for n, (k, i, j) in enumerate(parts):
            done += j - i
            upto = len(new_t) if n == len(parts) - 1 else round(len(new_t) * done / (b - a))
            shares.append(new_t[used:upto])
            used = upto
        for (k, i, j), t in reversed(list(zip(parts, shares))):
            g = segs[k]
            if not t and j - i == g["w1"] - g["w0"]:
                raise ValueError("that would leave a sentence with no words: edit it in the transcript")
            if len(t) == j - i:  # same count: each word keeps its own timing
                rep = [plain(w) | {"w": tok} if w["w"] != tok else w for w, tok in zip(words[i:j], t)]
            else:  # the replaced words' time, shared out by length
                s0, s1 = words[i]["s"], words[j - 1]["e"]
                total = sum(len(x) + 1 for x in t) or 1
                rep, at = [], s0
                for tok in t:
                    dur = (s1 - s0) * (len(tok) + 1) / total
                    rep.append({"w": tok, "s": round(at, 3), "e": round(at + dur * 0.92, 3)})
                    at += dur
            splice(data, k, i, j, rep)
            touched.add(k)
    for k in touched:
        segs[k].setdefault("orig", before[k])
        segs[k]["edited"] = True
    _save(store.source_path(lid), data)
    return data


def edit_word(lid: str, i: int, text: str | None) -> dict:
    """Settle word i: replace it with `text` (one of the other readings), or
    None to keep it as recognised. See transcript_edit.replace_word."""
    data = transcript(lid)
    if data is None:
        raise KeyError("transcript")
    replace_word(data, i, text)
    _save(store.source_path(lid), data)
    return data


def missing_word(lid: str, i: int, add: bool) -> dict:
    """Add or turn down the hadith words suggested after word i."""
    data = transcript(lid)
    if data is None:
        raise KeyError("transcript")
    add_missing(data, i, add)
    _save(store.source_path(lid), data)
    return data


def transcript(lid: str) -> dict | None:
    src = store.source_path(lid)
    if not words_path(src).exists():
        return None
    data = json.loads(words_path(src).read_text(encoding="utf-8"))
    if "segments" not in data:  # older transcripts: rebuild sentences from gaps
        segs, start = [], 0
        ws = data["words"]
        for i in range(1, len(ws) + 1):
            if i == len(ws) or ws[i]["s"] - ws[i - 1]["e"] > 0.6 or i - start >= 14:
                segs.append({"s": ws[start]["s"], "e": ws[i - 1]["e"], "w0": start, "w1": i})
                start = i
        data["segments"] = segs
    from shorts.sources import SOURCES_VERSION

    if data.get("engine") == "tashkeel" and not data.get("untimed_settled"):
        # made before words the tashkeel reader added got a time (or were dropped as repeats): once
        from shorts.transcribe import remap_translations, settle_untimed_words

        data, where, _ = settle_untimed_words(data)
        remap_translations(src, data, where)
        data["sources_version"] = None  # word positions moved: find Quran/hadith again
    if data.get("sources_version") != SOURCES_VERSION:  # find Quran/hadith again with the latest matching
        from shorts.sources import annotate

        if not data.get("title"):
            data["title"] = store.get_lecture(lid).get("title")
        data = annotate(data)
        data["times_fitted"] = False
    if not data.get("times_fitted"):  # made before sentences were fitted to their words' times: once
        _save(src, data)
    return data


def _save(src: Path, data: dict) -> None:
    """Write the transcript, each sentence's times fitted to its words'."""
    from shorts.transcribe import fit_times

    words_path(src).write_text(json.dumps(fit_times(data), ensure_ascii=False), encoding="utf-8")


def retime(lid: str, on_progress=None) -> dict:
    """Word times heard again where the first listening garbled them (see
    shorts.retime), saved; the transcript as it was is kept once in
    source.words.before-retime.json. The shorts' caption splits and joins name
    words by their start, so those follow the words they named."""
    from shorts.retime import retime as hear_again

    src = store.source_path(lid)
    data = transcript(lid)
    if data is None:
        raise KeyError("transcript")
    backup = src.with_name(src.stem + ".words.before-retime.json")
    if not backup.exists():
        backup.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    res = hear_again(src, data, on_progress=on_progress)
    moved = {round(o_s, 2): round(n_s, 2) for _, o_s, _, n_s, _ in res["changed"]}
    res["edits_moved"] = []
    for s in store.list_shorts(lid) if moved else []:
        ed = s.get("caption_edits")
        if not ed:
            continue
        follow = lambda t: moved.get(round(float(t), 2), t)  # noqa: E731
        new = {"starts": [follow(t) for t in ed.get("starts", [])],
               "joins": [follow(t) for t in ed.get("joins", [])],
               "times": {str(follow(k)): v for k, v in (ed.get("times") or {}).items()}}
        if new != {k: ed.get(k, [] if k != "times" else {}) for k in new}:
            res["edits_moved"].append({"short": s["id"], "name": s.get("name"),
                                       "keys": sorted({(t, follow(t)) for t in ed.get("starts", []) + ed.get("joins", [])
                                                       if follow(t) != t})})
            s["caption_edits"] = new
            store.save_short(s)
    _save(src, data)
    return res


def proofread(lid: str, report=None) -> dict:
    """Gemini's readings for the doubtful words, applied and saved."""
    from shorts.proofread import apply, suggest

    data = transcript(lid)
    if data is None:
        raise KeyError("transcript")
    src = store.source_path(lid)
    sug, skipped = suggest(src, data, store.get_lecture(lid).get("title"), on_progress=report)
    changed = apply(data, sug, skipped)
    from shorts.sources import annotate

    data = annotate(data)  # a repaired word can complete a verse or a hadith
    _save(src, data)
    return {"suggestions": len(sug), "changed": changed, "skipped": skipped}


# ---------- live preview of one frame as a short ----------

def _frame_at(src: Path, t: float, w: int, h: int) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.uint8)[: w * h * 3].reshape(h, w, 3).copy()


@lru_cache(maxsize=1)
def _sface():
    from shorts.cameras import _recognizer
    return _recognizer()


def framing_at_frame(lid: str, frame: np.ndarray) -> dict | None:
    """Framing of one frame, decided exactly as the render does."""
    from shorts.cameras import frame_framing

    if not cameras_path(lid).exists():
        return None
    data = cameras(lid)
    H, W = frame.shape[:2]
    return frame_framing(data, frame, _detector(W, H), _sface())


def framing_at(lid: str, t: float) -> dict:
    meta = store.get_lecture(lid)
    frame = _frame_at(store.source_path(lid), t, meta["width"], meta["height"])
    fr = framing_at_frame(lid, frame) or {"camera": None, "mode": "none", "x": 0.5, "y": 0.4, "zoom": None}
    return {"camera": None if fr["camera"] is None else int(fr["camera"]), "mode": fr["mode"],
            "x": round(float(fr["x"]), 4), "y": round(float(fr["y"]), 4),
            "zoom": None if fr["zoom"] is None else float(fr["zoom"])}


def _add_angle(lid: str, data: dict, frame: np.ndarray, t: float) -> dict:
    """The shot on screen at t as a new angle, also for the samples the in-browser
    preview plays from: outwards from t for as long as they show it."""
    from shorts.cameras import add_angle, locator

    cam = add_angle(data, frame, store.lecture_dir(lid) / "cameras")
    loc = locator(data)
    H, W = frame.shape[:2]
    after = [s for s in data["samples"] if s[0] >= t][:12]
    before = [s for s in reversed(data["samples"]) if s[0] < t][:12]
    for side in (before, after):
        for s in side:
            found = loc.locate(_frame_at(store.source_path(lid), s[0], W, H))
            if not found or found[0]["id"] != cam["id"]:
                break
            s[1], s[4] = cam["id"], [round(float(v), 6) for v in found[1].flatten()]
    return cam


def separate_angle(lid: str, t: float) -> dict:
    """The shot on screen at t becomes a camera angle of its own, for when it was
    taken for another one: framed automatically until it is framed by hand."""
    meta = store.get_lecture(lid)
    frame = _frame_at(store.source_path(lid), t, meta["width"], meta["height"])
    data = cameras(lid)
    cam = _add_angle(lid, data, frame, t)
    save_cameras(lid, data)
    return {k: v for k, v in cam.items() if k != "sigs"}


def set_framing_at(lid: str, t: float, x: float) -> dict:
    """Set the manual framing of the camera angle shown at time t from a crop
    centre x in that frame (mapped back to the angle's reference frame)."""
    from shorts.cameras import to_reference

    meta = store.get_lecture(lid)
    frame = _frame_at(store.source_path(lid), t, meta["width"], meta["height"])
    fr = framing_at_frame(lid, frame)
    if fr is None:
        raise ValueError("couldn't tell which camera angle is on screen here")
    data = cameras(lid)
    if fr["camera"] is None:  # a shot the analysis never sampled: it becomes an angle of its own
        cam = _add_angle(lid, data, frame, t)
        fr = {**fr, "camera": cam["id"], "H": np.eye(3)}
    rx, ry = to_reference(fr["H"], x, fr["y"], tuple(data["geo"]))
    cam = next(c for c in data["cameras"] if c["id"] == fr["camera"])
    cam["manual"] = {"x": round(rx, 4), "y": round(ry, 4)}
    save_cameras(lid, data)
    return {k: v for k, v in cam.items() if k != "sigs"}


def _framing_at(lid: str, frame: np.ndarray, W: int, H: int) -> tuple[float, float, float | None]:
    fr = framing_at_frame(lid, frame)
    if fr is not None:
        return fr["x"] * W, fr["y"] * H, fr["zoom"]
    scale = DETECT_WIDTH / W
    _, faces = _detector(DETECT_WIDTH, round(H * scale)).detect(
        cv2.resize(frame, (DETECT_WIDTH, round(H * scale)), interpolation=cv2.INTER_AREA))
    if faces is not None and len(faces):
        f = max(faces, key=lambda f: f[2] * f[3] * f[14])
        return (f[0] + f[2] / 2) / scale, (f[1] + f[3] / 2) / scale, None
    return W / 2, H / 2, None


def preview_frame(lid: str, t: float, style_data: dict, title: str | None, zoom: float,
                  captions: bool, harakat: str = "all", caption_lang: str = "original",
                  quran_tag: bool = True, caption_lang2: str | None = None, shown: dict | None = None) -> bytes:
    """`shown`: the caption (and second line) a short has at t, see app._shown_at.
    Without it the words said around t are captioned, whatever the short holds."""
    meta = store.get_lecture(lid)
    src = store.source_path(lid)
    W, H = meta["width"], meta["height"]
    frame = _frame_at(src, t, W, H)

    cx, cy, cam_zoom = _framing_at(lid, frame, W, H)
    ch, cw = crop_size(W, H, cam_zoom or zoom)
    x = int(np.clip(cx - cw / 2, 0, W - cw))
    y = int(np.clip(cy - 0.36 * ch, 0, H - ch))
    img = compose(frame[y:y + ch, x:x + cw])

    style = style_from_dict(style_data or {})
    chunks = []
    if captions and shown:
        cur = shown["words"]
        # the frame is the one asked for; the caption is drawn as it stands partway through
        t = min(max(t, cur[0][1] + 0.2), max(cur[-1][2], cur[0][1] + 0.2))
        chunks = [cur]
    elif captions:
        words = load_words(src) if words_path(src).exists() else []
        if caption_lang != "original":
            try:
                words = translated_words(src, caption_lang)
            except ValueError:
                words = []
        else:
            words = caption_words(words, harakat)
        near = [(w["w"], w["s"], w["e"]) for w in words if t - 2 <= w["s"] <= t + 4]
        if not near:
            near = [("سولت", t, t + 0.4), ("لكم", t + 0.4, t + 0.7), ("انفسكم.", t + 0.7, t + 1.2)]
        chunks = chunk(near, style.captions)
        # show the chunk being spoken at t (or the first one)
        cur = next((c for c in chunks if c[0][1] <= t <= c[-1][2] + 0.3), chunks[0])
        t = max(t, cur[0][1] + 0.2)
        chunks = [cur]
    tags = []
    if quran_tag and captions and words_path(src).exists():  # the tag belongs with the captions
        from shorts.sources import quran_label

        qw = [w for w in load_words(src) if w.get("quran") and w["s"] - 1 <= t <= w["e"] + 1]
        if qw:
            lang = "ar" if caption_lang in ("original", "ar") else caption_lang
            w = min(qw, key=lambda w: 0 if w["s"] <= t <= w["e"] else min(abs(w["s"] - t), abs(w["e"] - t)))
            tags = [(t - 1, t + 1, quran_label(w.get("ayah") or w["quran"], lang))]
    sub = []
    if captions and shown:
        if shown["sub"]:
            sub = [[(w, t - 1, t + 1) for w in shown["sub"].split()]]
    elif captions and caption_lang2 and caption_lang == "original":
        from shorts.captions import sub_style

        try:
            near = [(w["w"], w["s"], w["e"]) for w in translated_words(src, caption_lang2) if t - 4 <= w["s"] <= t + 4]
        except ValueError:
            near = []
        sub = [c for c in chunk(near, sub_style(style.captions)) if c[0][1] <= t <= c[-1][2] + 0.3][:1]
        if sub:
            sub = [[(w[0], min(w[1], t), max(w[2], t + 0.01)) for w in sub[0]]]
    ov = Overlay(chunks, replace(style, captions=replace(style.captions, fade_ms=0)), title, tags, sub)
    ov.apply(img, t)
    ok, jpg = cv2.imencode(".jpg", cv2.resize(img, (540, 960), interpolation=cv2.INTER_AREA),
                           [cv2.IMWRITE_JPEG_QUALITY, 85])
    return jpg.tobytes()
