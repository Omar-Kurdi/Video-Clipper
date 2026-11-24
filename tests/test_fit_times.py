"""Sentence times fitted to their words (no video, no models).

    python tests/test_fit_times.py
"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shorts.transcribe import fit_times  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        failures.append(name)


def w(word, s, e):
    return {"w": word, "s": s, "e": e}


# a word re-timed past its sentence's end (the reader repeated it): playing the sentence cut it off
data = {"words": [w("يسمى", 255.59, 256.55), w("التعشير", 256.55, 257.51), w("التعشير", 257.51, 258.99),
                  w("التعشير", 259.07, 260.03), w("هو", 260.03, 260.21)],
        "segments": [{"s": 255.59, "e": 257.51, "w0": 0, "w1": 3}, {"s": 259.07, "e": 260.21, "w0": 3, "w1": 5}]}
fit_times(data)
check("a sentence ends with its last word", data["segments"][0]["e"] == 258.99, data["segments"][0])
check("a sentence starts with its first word", data["segments"][1]["s"] == 259.07, data["segments"][1])

# Whisper squeezed the last words to nothing, right where a word was missed
data = {"words": [w("صلى", 350.21, 350.49), w("الله", 350.49, 350.59), w("عليه", 350.59, 350.59),
                  w("وسلم", 350.59, 350.59), w("المدينة", 350.59, 350.59), w("وعك", 351.0, 351.13)],
        "segments": [{"s": 348.1, "e": 350.59, "w0": 0, "w1": 5}, {"s": 350.59, "e": 351.13, "w0": 5, "w1": 6}]}
fit_times(data)
ws = data["words"]
check("squeezed words get time", all(x["e"] - x["s"] >= 0.08 for x in ws[1:5]), [(x["w"], x["s"], x["e"]) for x in ws])
check("in order, not past the next sentence's first word",
      all(a["e"] <= b["s"] + 1e-6 for a, b in zip(ws, ws[1:])) and ws[4]["e"] <= 351.0, [(x["s"], x["e"]) for x in ws])
check("the words before keep their start", ws[0]["s"] == 350.21 and ws[1]["s"] == 350.49, ws[:2])

# a garbled stretch: Whisper's times run backwards
data = {"words": [w("امام", 1730.51, 1730.57), w("قال", 1737.45, 1737.39), w("خباب", 1737.39, 1737.32),
                  w("قتل", 1737.21, 1737.14), w("لم", 1738.13, 1738.43)],
        "segments": [{"s": 1730.0, "e": 1737.4, "w0": 0, "w1": 3}, {"s": 1737.2, "e": 1738.43, "w0": 3, "w1": 5}]}
fit_times(data)
ws = data["words"]
check("words timed backwards go between their neighbours",
      all(x["e"] > x["s"] for x in ws) and all(a["e"] <= b["s"] + 1e-6 for a, b in zip(ws, ws[1:])),
      [(x["s"], x["e"]) for x in ws])

# well-timed words are left alone, and running it again changes nothing
data = {"words": [w("بسم", 3.0, 3.4), w("الله", 3.4, 3.8), w("الحمد", 4.6, 5.0), w("لله", 5.0, 5.3)],
        "segments": [{"s": 2.99, "e": 3.8, "w0": 0, "w1": 2}, {"s": 4.55, "e": 5.3, "w0": 2, "w1": 4}]}
before = copy.deepcopy(data["words"])
fit_times(data)
check("good timings untouched", data["words"] == before, data["words"])
again = copy.deepcopy(data)
fit_times(again)
check("safe to run again", again == data)

print("all passed" if not failures else f"{len(failures)} failed")
sys.exit(1 if failures else 0)
