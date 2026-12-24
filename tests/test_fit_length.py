"""Fit into a length: the short never runs over it (no video, no models).

    python tests/test_fit_length.py
"""
import math
import sys
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shorts import pipeline  # noqa: E402
from shorts.pipeline import MAX_FIT_SPEED, ShortOptions, fit  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        failures.append(name)


def fitted(frames: int, target: float, speed: float = 1.0):
    """A cut of `frames` at 25 fps, whatever the pauses."""
    pipeline.plan_short = lambda video, o, words: (SimpleNamespace(fps=Fraction(25)), [], [])
    pipeline.output_frames = lambda segs, d: frames
    o, f = fit(Path("x"), ShortOptions(ranges=[(0.0, 1.0)], fit_to=target, speed=speed), [])
    return o, f, frames / 25 / o.speed


over = []
for target in (15, 60, 170, 180):
    for frames in range(int(target * 25 * 0.9), int((target - 0.5) * 25 * MAX_FIT_SPEED), 7):
        o, f, length = fitted(frames, target)
        # YouTube's encode adds up to about 0.05 s, then it rounds up to a whole second
        if math.ceil(length + 0.1) > target or not f["fits"]:
            over.append((target, frames, round(length, 3)))
check("a fitted short is never listed longer than its target", not over, over[:5])

o, f, length = fitted(180 * 25, 180)
check("exactly 3:00 is brought just under", length <= 179.5 and length > 179, length)
o, f, length = fitted(100 * 25, 180)
check("a short that's already shorter is left alone", o.speed == 1.0 and length == 100, (o.speed, length))
o, f, length = fitted(200 * 25, 180, speed=2.0)
check("a faster export speed is kept", o.speed == 2.0 and f["fits"], o.speed)
o, f, length = fitted(400 * 25, 180)
check("too long to fit says so", o.speed == MAX_FIT_SPEED and not f["fits"], f)

print("all passed" if not failures else f"{len(failures)} failed")
sys.exit(1 if failures else 0)
