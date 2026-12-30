"""Which words the second readings mark as doubtful, and tinyasr's part in it.
No GPU needed; the tinyasr check downloads its model (30 MB) the first time.

    python tests/test_vote.py
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shorts import tashkeel, tinyasr  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        failures.append(name)


def words(text: str) -> list[dict]:
    return [{"w": w, "s": float(i), "e": i + 1.0} for i, w in enumerate(text.split())]


def doubted(ws: list[dict]) -> list[str]:
    return [w["w"] for w in ws if w.get("flag") == "doubt"]


whisper = "قال مالك في الموطا هذا"
out = tashkeel._merge(words(whisper), "قال مالك في الموطأ هذه", "قال مالك في الموطأ هذه", "قال مالك في الموطأ هذا")
check("Whisper and tinyasr against it: doubtful, though the Tashkeel model agrees", doubted(out) == ["هذه"], out)
check("the word itself stays, theirs is offered", out[-1]["w"] == "هذه" and out[-1]["alts"] == ["هذا"], out[-1])

out = tashkeel._merge(words(whisper), "قال مالك في الموطأ هذه", "قال مالك في الموطأ هذه", "")
check("without tinyasr the Tashkeel model has its say", doubted(out) == [], out)

out = tashkeel._merge(words("قال مالك في الموطأ"), "قال الإمام مالك في الموطأ", "", "قال مالك في الموطأ")
check("a word neither of them heard is doubtful", doubted(out) == ["الإمام"], out)

out = tashkeel._merge(words(whisper), "قال مالك في الموطأ هذه", "", "")
check("without a GPU, Whisper checks tinyasr's words", doubted(out) == ["هذه"], out)

if tinyasr.available():
    silence, empty = np.zeros(16000, np.float32), np.zeros(0, np.float32)
    check("one text for each clip", tinyasr.read([silence, empty, silence]) == ["", "", ""])
    check("no clips, no texts", tinyasr.read([]) == [])
have, tinyasr.available = tinyasr.available, lambda: False
check("no program for this computer: no second opinion, no failure", tashkeel._vote_texts([np.zeros(16000, np.float32)]) == [""])
tinyasr.available = have

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(bool(failures))
