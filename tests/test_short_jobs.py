"""Posting, rendering and deleting shorts, and imports cut off by a restart
(its own empty data folder; no video, no models, nothing uploaded).

    python tests/test_short_jobs.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DATA = Path(tempfile.mkdtemp(prefix="shorts-test-"))
os.environ["SHORTS_DATA"] = str(DATA)  # before the server is imported: never the real library
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from server import app as A  # noqa: E402
from server import store  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        failures.append(name)


def wait(jid: str) -> dict:
    for _ in range(200):
        j = A.jobs.get(jid)
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.02)
    return j


assert store.DATA == DATA
cut_off = [store.new_lecture("half", "source.mp4", "ar") for _ in range(2)]
store.update_lecture(cut_off[1]["id"], status="analyzing")
lec = store.new_lecture("talk", "source.mp4", "ar")
lid = lec["id"]
store.update_lecture(lid, status="ready")
d = store.lecture_dir(lid)
transcript = {"language": "ar", "words": [{"w": "قال", "s": 1.0, "e": 1.5}, {"w": "بعيد", "s": 90.0, "e": 91.0}],
              "segments": [{"s": 1.0, "e": 1.5, "w0": 0, "w1": 1}, {"s": 90.0, "e": 91.0, "w0": 1, "w1": 2}]}
cams = {"version": 2, "cameras": [{"id": 0, "manual": None, "zoom": None}, {"id": 1, "manual": None, "zoom": None}],
        "samples": [[2.0, 0, .5, .4, 1], [90.0, 1, .5, .4, 1]]}


def write(name: str, data: dict) -> None:
    (d / name).write_text(json.dumps(data, ensure_ascii=False))


write("source.words.json", transcript)
write("source.cameras.json", cams)

gate, started, uploads = threading.Event(), threading.Event(), []


def fake_render(src, out, *a, **k):
    started.set()
    gate.wait(5)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"video")
    return {"duration": 1.0, "cuts": 0, "hard_cuts": 0}


def fake_upload(*a, **k):
    uploads.append(1)
    gate.wait(5)
    return {"id": "x", "url": "https://example.invalid/x"}


A.make_short, A.publish.upload = fake_render, fake_upload
A.media.cameras = lambda *a, **k: {}
A.media.transcript = lambda *a, **k: transcript

with TestClient(A.app) as c:
    # imports cut off by a restart
    got = [c.get(f"/api/lectures/{m['id']}").json()["status"] for m in cut_off]
    check("an import cut off by a restart is marked failed", got == ["error", "error"], got)
    check("a finished one is left alone", c.get(f"/api/lectures/{lid}").json()["status"] == "ready")
    (store.lecture_dir(cut_off[1]["id"]) / "source.mp4").write_bytes(b"x")
    check("and it can be tried again", c.post(f"/api/lectures/{cut_off[1]['id']}/retry").status_code == 200)

    base = f"/api/lectures/{lid}/shorts"
    s = c.post(base, json={"ranges": [[0, 5]], "style": "pill"}).json()
    one = f"{base}/{s['id']}"
    settings = {k: v for k, v in s.items() if k in A.ShortIn.model_fields}

    # deleting while it renders
    j = c.post(f"{one}/render").json()
    started.wait(5)
    check("a short can't be deleted while it renders", c.delete(one).status_code == 409)
    gate.set()
    check("the render finishes", wait(j["id"])["status"] == "done", A.jobs.get(j["id"])["message"])

    # changed since it was rendered
    stale = lambda: c.get(one).json()["stale"]  # noqa: E731
    put = lambda **kw: c.put(one, json={**settings, **kw})  # noqa: E731
    check("a fresh render is up to date", stale() is False)
    put(name="Another name", post={"title": "t", "description": "", "hashtags": []})
    check("a new name or post text isn't a change to the video", stale() is False)
    put(zoom=1.2)
    check("a changed setting is", stale() is True)
    put()
    check("and putting it back clears it", stale() is False)
    edits = store.get_short(lid, s["id"])
    store.save_short({**edits, "caption_edits": {"starts": [1.0], "joins": [], "times": {}}})
    check("a caption split is a change", stale() is True)
    store.save_short({**edits, "caption_edits": {"starts": [], "joins": [], "times": {}}})
    check("undone, it isn't", stale() is False)
    for k, (what, want) in enumerate([("a word in the clip", True), ("a word elsewhere", False)]):
        t = json.loads(json.dumps(transcript))
        t["words"][k]["w"] = "كلمة أخرى"
        write("source.words.json", t)
        check(f"{what} corrected: {'a change' if want else 'no change'}", stale() is want)
        write("source.words.json", transcript)
    for k, (what, want) in enumerate([("a camera in the clip", True), ("a camera elsewhere", False)]):
        m = json.loads(json.dumps(cams))
        m["cameras"][k]["manual"] = {"x": 0.2, "y": 0.3}
        write("source.cameras.json", m)
        check(f"{what} framed by hand: {'a change' if want else 'no change'}", stale() is want)
        write("source.cameras.json", cams)
    old = store.get_short(lid, s["id"])
    store.save_short({**old, "zoom": 1.4, "last_render": {"duration": 1.0, "at": 1.0}})
    check("a render from before this was kept isn't flagged", stale() is False)
    store.save_short(old)

    # posting
    gate.clear()
    with ThreadPoolExecutor(8) as pool:  # at the same instant, as a double click is
        ids = set(pool.map(lambda _: c.post(f"{one}/publish/youtube", json={"privacy": "private"}).json()["id"], range(8)))
    gate.set()
    for i in ids:
        wait(i)
    check("clicks at the same instant post once", len(ids) == 1 and len(uploads) == 1, (ids, len(uploads)))
    again = c.post(f"{one}/publish/youtube", json={"privacy": "private"}).json()["id"]
    wait(again)
    check("it can be posted again later", len(uploads) == 2, len(uploads))
    check("and deleted once nothing runs", c.delete(one).status_code == 200 and not store.render_path(lid, s["id"]).exists())

shutil.rmtree(DATA, ignore_errors=True)
print("all passed" if not failures else f"{len(failures)} failed")
sys.exit(1 if failures else 0)
