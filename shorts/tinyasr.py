"""A small, fast Arabic recogniser on the CPU: tinyasr (Apache-2.0,
https://github.com/dkaraush/tinyasr). It checks the words the Cohere models
read (see tashkeel.py), and without a GPU it gives the words itself.

It's a Rust library with no Python package, so a small program around it
(tools/tinyasr, built by its build.sh) comes ready-made for 64-bit x86 Linux.
The model (30 MB) downloads on first use.
"""
import gzip
import hashlib
import os
import platform
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
PROGRAM = ROOT / "bin" / "tinyasr-run-x86_64-linux"
MODELS = ROOT.parent / "models" / "tinyasr"
# the same revision the program is built from (tools/tinyasr/Cargo.toml)
URL = "https://raw.githubusercontent.com/dkaraush/tinyasr/c2e03f26442ab2e4b9e14c3919a85eede2f86d84/models/"
FILES = {  # name -> SHA-256 of the unpacked file
    "ar.tzf": "9d7104277ee5cb5e6e2b66ad135ea1eea841ea43b1eb4108227e1ad47bcfaf41",
    "silero_vad.onnx": "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31",
}


def available() -> bool:
    """Whether the ready-made program runs on this computer."""
    return sys.platform == "linux" and platform.machine() == "x86_64" and PROGRAM.exists()


def _model(name: str) -> Path:
    path = MODELS / name
    if not path.exists():
        print(f"downloading tinyasr's {name}", flush=True)
        MODELS.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(f"{URL}{name}.gz", timeout=60) as r:
            data = gzip.decompress(r.read())
        if hashlib.sha256(data).hexdigest() != FILES[name]:
            raise RuntimeError(f"the download of tinyasr's {name} is damaged")
        part = path.with_name(f"{name}.{os.getpid()}.part")
        part.write_bytes(data)
        part.replace(path)
    return path


def read(clips: list[np.ndarray]) -> list[str]:
    """What it hears in each clip (16 kHz mono), without harakat."""
    if not clips:
        return []
    if not available():
        raise RuntimeError("tinyasr has no program for this kind of computer")
    data = b"".join(len(c).to_bytes(4, "little") + np.asarray(c, "<f4").tobytes() for c in clips)
    threads = min(8, os.cpu_count() or 1)
    p = subprocess.run([PROGRAM, _model("ar.tzf"), _model("silero_vad.onnx"), str(threads)],
                       input=data, capture_output=True)
    if p.returncode:
        raise RuntimeError(f"tinyasr failed ({p.returncode}): {p.stderr.decode(errors='replace').strip()[-300:]}")
    texts = p.stdout.decode("utf-8").split("\n")[:-1]
    if len(texts) != len(clips):
        raise RuntimeError(f"tinyasr read {len(texts)} of {len(clips)} clips")
    return [t.strip() for t in texts]
