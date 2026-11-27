"""Small helpers: time parsing, ffprobe, subprocess."""
import json
import os
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from fractions import Fraction
from pathlib import Path


def parse_time(s: str) -> float:
    """'75', '1:15', '1:15.5', '01:01:15' -> seconds."""
    parts = [float(p) for p in s.strip().split(":")]
    t = 0.0
    for p in parts:
        t = t * 60 + p
    return t


def parse_range(s: str) -> tuple[float, float]:
    a, b = s.split("-", 1)
    start, end = parse_time(a), parse_time(b)
    if end <= start:
        raise ValueError(f"range end must be after start: {s}")
    return start, end


def fmt_time(t: float) -> str:
    m, s = divmod(round(max(t, 0.0), 1), 60)
    h, m = divmod(int(m), 60)
    return f"{h}:{m:02d}:{s:04.1f}" if h else f"{m:02d}:{s:04.1f}"


@dataclass
class VideoInfo:
    width: int
    height: int
    fps: Fraction
    duration: float


def probe(path: Path) -> VideoInfo:
    st = Path(path).stat()
    return _probe(str(path), st.st_mtime_ns, st.st_size)


@lru_cache(maxsize=64)  # the same file again (the editor asks often): no new ffprobe
def _probe(path: str, _mtime: int, _size: int) -> VideoInfo:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,avg_frame_rate:format=duration",
         "-of", "json", path],
        check=True, capture_output=True, text=True).stdout
    d = json.loads(out)
    st = d["streams"][0]
    return VideoInfo(int(st["width"]), int(st["height"]),
                     Fraction(st["avg_frame_rate"]), float(d["format"]["duration"]))


def run(cmd: list[str], **kw) -> None:
    print("+", " ".join(cmd[:6]), "..." if len(cmd) > 6 else "")
    subprocess.run(cmd, check=True, **kw)


@lru_cache(maxsize=1)
def default_device() -> str:
    """"cuda" when an NVIDIA GPU can run the speech models, else "cpu" (slower)."""
    try:
        import ctranslate2

        return "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
    except Exception:
        return "cpu"


def gpu_full_message() -> str:
    """Why a GPU job ran out of memory, naming the other programs holding it."""
    try:
        used, total = (int(x) for x in subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10).stdout.split("\n")[0].split(","))
        apps = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, timeout=10).stdout.splitlines()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return "The GPU ran out of memory. Close other programs using it and try again."
    others = []
    for line in apps:
        pid, mb = (x.strip() for x in line.split(","))
        if int(pid) == os.getpid() or int(mb) < 300:
            continue
        try:  # "haruna", or for a Python server the folder it runs in: "Python (asr-service)"
            name = Path(Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0].decode(errors="replace")).name
            if name.startswith("python"):
                name = f"Python ({Path(os.readlink(f'/proc/{pid}/cwd')).name})"
        except OSError:
            name = f"process {pid}"
        others.append((int(mb), name))
    names = "; ".join(f"{n} ({mb / 1024:.1f} GB)" for mb, n in sorted(others, reverse=True)[:4])
    return (f"The GPU ran out of memory ({used / 1024:.1f} of {total / 1024:.1f} GB in use)."
            + (f" Also using it: {names}." if names else "") + " Close some of these and try again.")


@lru_cache(maxsize=1)
def gpu_encoder() -> bool:
    """True when ffmpeg can encode H.264 on the NVIDIA GPU (NVENC)."""
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=256x256:d=0.2",
                            "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True, timeout=30)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def encode_args(quality: int) -> list[str]:
    """H.264 encoder settings: NVENC on the GPU, else a light CPU preset that
    leaves cores free. `quality` ~ CRF (lower is better)."""
    if gpu_encoder():
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", str(quality), "-b:v", "0"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(quality), "-threads", "4"]
