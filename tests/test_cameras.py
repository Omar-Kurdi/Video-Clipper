"""A channel's banner sits at the same place on every angle: it must not make one
angle look like another, and a shot can be made an angle of its own by hand."""
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from shorts import cameras as C  # noqa: E402

GW, GH = 480, 270
failed = 0


def check(name: str, ok: bool) -> None:
    global failed
    failed += not ok
    print("ok  " if ok else "FAIL", name)


def scene(seed: int) -> np.ndarray:
    """A picture with plenty of detail, unlike any other seed's."""
    r = np.random.default_rng(seed)
    img = cv2.resize(r.integers(0, 255, (4, 6, 3), np.uint8), (GW * 2, GH * 2), interpolation=cv2.INTER_CUBIC)
    for _ in range(160):
        x, y = int(r.integers(0, GW * 2)), int(r.integers(0, GH * 2))
        cv2.rectangle(img, (x, y), (x + int(r.integers(8, 50)), y + int(r.integers(8, 50))),
                      tuple(int(v) for v in r.integers(0, 255, 3)), -1)
    return img


def shot(big: np.ndarray, dx: int = 0, banner: bool = True) -> np.ndarray:
    img = cv2.resize(big[20:20 + GH * 3 // 2, 60 + dx:60 + dx + GW * 3 // 2], (GW, GH), interpolation=cv2.INTER_AREA)
    if banner:
        cv2.rectangle(img, (40, 200), (440, 245), (70, 20, 50), -1)
        cv2.putText(img, "Live: the lecture of the week, part 7", (48, 219), 0, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(img, "with our guest from the study centre", (48, 239), 0, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return img


tmp = Path(tempfile.mkdtemp())
data = {"version": 2, "reference": None, "geo": [GW, GH], "cameras": [], "samples": [], "_features": str(tmp / "f.npz")}
np.savez_compressed(tmp / "f.npz")
A, B, X = scene(1), scene(2), scene(3)
for img in (shot(A), shot(B)):
    C.add_angle(data, img)
data["cameras"][1]["manual"] = {"x": 0.2, "y": 0.36}

plain = C._homography(C._features(C._geo_gray(shot(X), GW, GH)), C.locator(data).refs[1])[1]
check(f"the banner alone would match ({plain} points)", plain >= C.LOCATE_INLIERS)
check("a shot no camera has is not taken for one with the same banner", C.locator(data).locate(shot(X)) is None)
check("nor does it get that camera's framing", C.frame_framing(data, shot(X))["mode"] != "manual")
for k, big in enumerate((A, B)):
    got = [C.locator(data).locate(shot(big, dx)) for dx in (0, 24)]
    check(f"camera {k + 1} is still found, still and panned", all(g and g[0]["id"] == k for g in got))
f = C.frame_framing(data, shot(B, 24))
check("a hand-set frame follows the pan", f["mode"] == "manual" and abs(f["x"] - (0.2 - 24 / 1.5 / GW)) < 0.01)
cam = C.add_angle(data, shot(X))
got = C.locator(data).locate(shot(X, 12))
check("made an angle of its own, the shot is found as that one", bool(got) and got[0]["id"] == cam["id"])
check("and the other camera's framing is untouched", data["cameras"][1]["manual"] == {"x": 0.2, "y": 0.36})

print("all passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
