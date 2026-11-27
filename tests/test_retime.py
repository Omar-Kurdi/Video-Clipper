"""Finding garbled word times, and keeping re-timed words in the speech (no audio, no models).

    python tests/test_retime.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shorts.retime import _to_speech, suspects  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        failures.append(name)


def w(text, s, e, asr=None):
    return {"w": text, "s": s, "e": e, **({"asr": asr} if asr is not None else {})}


# five words squeezed into half a second, between well-timed ones
words = [w("ثوب", 0.0, 0.5), w("ثم", 1.0, 1.08), w("هذا", 1.08, 1.12), w("الثوب", 1.12, 1.2),
         w("لا", 1.2, 1.25), w("يصلح", 1.25, 1.3), w("كفنا", 2.5, 3.0)]
check("squeezed words are found", suspects(words) == [(1, 6)], suspects(words))

# several words sharing one garbled recognition
g = "لكن لكن عرفوا قدرها لعيشوا أمام"
words = [w("هؤلاء", 0, 0.5, "هؤلاء")] + [w(x, 0.5 + k * 0.3, 0.8 + k * 0.3, g) for k, x in enumerate("لكن عرفوا قدرها العيش".split())] \
    + [w("قال", 2.0, 2.4, "قال")]
check("a garbled recognition shared by several words is found", suspects(words) == [(1, 5)], suspects(words))

# well-timed words, and one short particle alone, aren't suspect
words = [w("في", 0, 0.08), w("المدينة", 0.1, 0.6), w("قال", 0.7, 1.0)]
check("one short word alone isn't suspect", suspects(words) == [], suspects(words))

# a word Whisper stretched over the pause before it starts after the pause
speech = [[0.0, 1.0], [2.2, 3.0]]
new = [{"s": 0.2, "e": 0.9}, {"s": 0.9, "e": 2.5}, {"s": 2.5, "e": 2.9}]
_to_speech(new, speech)
check("a word over a pause starts after it", new[1]["s"] == 2.2, new)
new = [{"s": 1.3, "e": 2.6}]
_to_speech(new, speech)
check("a start in silence moves to where speech resumes", new[0]["s"] == 2.2, new)

print("all passed" if not failures else f"{len(failures)} failed")
sys.exit(1 if failures else 0)
