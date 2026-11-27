"""Word times heard again from the audio, where the transcript's are wrong.

The words' times come from Whisper's first listening. Where Whisper garbled a
stretch (one long run of text for many words, or words squeezed into no time),
the words were spread over the wrong time, and the captions there show text the
speaker isn't saying, however they are split. Such stretches are found from the
times alone (`suspects`), heard again by Whisper alone and unprompted (a prompt
with the text makes it repeat the prompt instead of listening), and each
transcript word takes the time of the heard word its letters match
(`tashkeel.align`). The window grows until the words at its edges already
agree with what is heard, so a drift that runs on past the garbled stretch is
fixed too. Times only: the text never changes.
"""
from pathlib import Path

SQUEEZED = 0.1    # seconds a word: two or more words in a row faster than this weren't heard one by one
GARBLED = 3       # this many words in a row sharing one recognition of 3+ words
AGREE = 0.25      # seconds: a word heard this close to its time is already right
GROW = 8          # words added on a side whose edge still disagrees
MAX_GROW = 6      # times a window may grow on each side
MARGIN = 2.0      # seconds of audio heard around the window (the times may be that far off)
CONFIDENT = 0.6   # share of the window's words that must match a heard word, else it's left as it was
SIMILAR = 0.5     # letters alike (0..1) for a word to count as matching the heard one
PAUSE = 0.3       # seconds of silence inside a word: Whisper ran it over the pause before it


def _dur(w: dict) -> float:
    return w["e"] - w["s"]


def suspects(words: list[dict]) -> list[tuple[int, int]]:
    """Stretches of words (i0, i1) whose times weren't heard: two or more
    squeezed words in a row, or several words sharing one garbled recognition."""
    runs: list[tuple[int, int]] = []
    n, i = len(words), 0
    while i < n:
        if _dur(words[i]) < SQUEEZED:
            j = i
            while j < n and _dur(words[j]) < SQUEEZED:
                j += 1
            if j - i >= 2:
                runs.append((i, j))
            i = j
        else:
            i += 1
    i = 0
    while i < n:
        a = words[i].get("asr") or ""
        j = i + 1
        while j < n and (words[j].get("asr") or "") == a:
            j += 1
        if len(a.split()) >= 3 and j - i >= GARBLED:
            runs.append((i, j))
        i = j
    runs.sort()
    merged: list[tuple[int, int]] = []
    for a, b in runs:  # close ones are heard together
        if merged and a <= merged[-1][1] + 3:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def _in_speech(speech: list[list[float]], t: float) -> int | None:
    for k, (a, b) in enumerate(speech):
        if a <= t <= b:
            return k
        if a > t:
            return None
    return None


def _to_speech(new: list[dict], speech: list[list[float]]) -> None:
    """Whisper often starts a word in the silence before it: a start in silence
    moves to where the speech resumes, an end in silence back to where it stopped,
    and a word stretched over a pause (PAUSE or longer) is said after it."""
    if not speech:
        return
    import bisect

    starts = [a for a, _ in speech]
    for w in new:
        after = [b0 for (_, a1), (b0, _) in zip(speech, speech[1:])
                 if b0 - a1 >= PAUSE and w["s"] < a1 and b0 < w["e"]]
        if after:
            w["s"] = round(after[-1], 3)
        if _in_speech(speech, w["s"]) is None:
            k = bisect.bisect_right(starts, w["s"])
            if k < len(speech) and speech[k][0] < w["e"]:
                w["s"] = round(speech[k][0], 3)
        if _in_speech(speech, w["e"]) is None:
            k = bisect.bisect_right(starts, w["e"]) - 1
            if k >= 0 and speech[k][1] > w["s"]:
                w["e"] = round(speech[k][1], 3)
    for p, w in zip(new, new[1:]):  # in order, never overlapping
        if w["s"] < p["e"]:
            w["s"] = min(p["e"], w["e"])


def _speech(audio, a: float, b: float) -> list[list[float]]:
    """Where the speaker talks between a and b, as finely as the captions look
    for pauses (pipeline._spoken_inputs)."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    clip = audio[int(a * 16000):int(b * 16000)]
    opts = VadOptions(threshold=0.5, min_speech_duration_ms=120, min_silence_duration_ms=120, speech_pad_ms=0)
    return [[a + t["start"] / 16000, a + t["end"] / 16000] for t in get_speech_timestamps(clip, opts)]


def _hear(model, audio, a: float, b: float, language: str) -> list[dict]:
    clip = audio[int(a * 16000):int(b * 16000)]
    segs, _ = model.transcribe(clip, language=language, word_timestamps=True, vad_filter=False,
                               condition_on_previous_text=False)
    return [{"w": w.word.strip(), "s": round(a + w.start, 3), "e": round(a + w.end, 3)}
            for s in segs for w in s.words or [] if w.word.strip()]


def _matched(ours: str, heard: str) -> bool:
    import difflib

    from .sources import norm

    x, y = norm(ours), norm(heard)
    return bool(x and y) and difflib.SequenceMatcher(None, x, y, autojunk=False).ratio() >= SIMILAR


def _window(model, audio, words, i0, i1, language):
    """Hear words i0..i1 again, growing the window while its edges disagree.
    Returns (i0, i1, new times) or None when too little of it was recognised."""
    from .tashkeel import align

    grown = [0, 0]
    while True:
        ws = words[i0:i1]
        a, b = max(0.0, ws[0]["s"] - MARGIN), min(len(audio) / 16000, ws[-1]["e"] + MARGIN)
        heard = _hear(model, audio, a, b, language)
        new = align(heard, " ".join(w["w"] for w in ws)) if heard else []
        if len(new) != len(ws):
            return None
        ok = [i for i, (w, n) in enumerate(zip(ws, new)) if n.get("asr") and _matched(w["w"], n["asr"])]
        if len(ok) < CONFIDENT * len(ws):
            return None
        left = abs(new[ok[0]]["s"] - ws[ok[0]]["s"]) > AGREE
        right = abs(new[ok[-1]]["s"] - ws[ok[-1]]["s"]) > AGREE
        grow_l = left and i0 > 0 and grown[0] < MAX_GROW
        grow_r = right and i1 < len(words) and grown[1] < MAX_GROW
        if not (grow_l or grow_r):
            break
        if grow_l:
            i0, grown[0] = max(0, i0 - GROW), grown[0] + 1
        if grow_r:
            i1, grown[1] = min(len(words), i1 + GROW), grown[1] + 1
    # only between words heard at their own time: outside them the old times were right
    ok_set = set(ok)
    lo = next((i for i in ok if abs(new[i]["s"] - ws[i]["s"]) <= AGREE), 0)
    hi = next((i for i in reversed(ok) if abs(new[i]["s"] - ws[i]["s"]) <= AGREE), len(ws) - 1)
    if hi <= lo:
        lo, hi = 0, len(ws) - 1
    out = [{"s": n["s"], "e": n["e"], "heard": i in ok_set} for i, n in enumerate(new)]
    _to_speech(out, _speech(audio, a, b))
    return i0 + lo, i0 + hi + 1, out[lo:hi + 1]


def retime(video: Path, data: dict, audio=None, model_name: str = "large-v3", on_progress=None) -> dict:
    """Re-time the suspect stretches of `data` (changed in place). Returns
    {"changed": [(i, old_s, old_e, new_s, new_e)], "skipped": [(i0, i1)], "checked": n}."""
    from .transcribe import _audio, _model, release_whisper
    from .util import default_device

    words = data["words"]
    runs = suspects(words)
    out = {"changed": [], "skipped": [], "checked": len(runs)}
    if not runs:
        return out
    audio = _audio(video) if audio is None else audio
    language = data.get("language") or "ar"
    text_before = [w["w"] for w in words]
    model = _model(model_name, default_device())
    done_to = -1
    try:
        for n, (i0, i1) in enumerate(runs):
            if on_progress:
                on_progress(n / len(runs))
            if i1 <= done_to:  # already inside a grown window
                continue
            got = _window(model, audio, words, max(i0, done_to), i1, language)
            if got is None:
                out["skipped"].append((i0, i1))
                continue
            a, b, new = got
            for k, t in zip(range(a, b), new):
                w = words[k]
                if abs(t["s"] - w["s"]) > 0.05 or abs(t["e"] - w["e"]) > 0.05:
                    out["changed"].append((k, w["s"], w["e"], t["s"], t["e"]))
                    w["s"], w["e"] = t["s"], t["e"]
            done_to = b
    finally:
        release_whisper()
    assert [w["w"] for w in words] == text_before  # times only
    data["retimed"] = True
    if on_progress:
        on_progress(1.0)
    return out
