"""Who may use the machine now: the desk first, then one GPU import step at a time.

Plan: GPU-IMPORT.md, step 2. Two lock files, no saved state: a crash releases both."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import subprocess
import time

DEFAULT_LOCK_DIR = Path(
    os.environ.get(
        "KARAOKE_GPU_TURN_DIR",
        str(Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke")) / "private/gpu-turn"),
    )
)

_GPU_PROBE_CACHE: dict[str, bool] = {}


def _dir(folder: Path | None) -> Path:
    p = Path(folder) if folder is not None else DEFAULT_LOCK_DIR
    p.mkdir(parents=True, exist_ok=True)
    return p


def hold_for_desk(folder: Path | None = None):
    """Called once by the desk. Returns the open file whose shared lock lasts as long as the desk does."""
    lock_path = _dir(folder) / "desk.lock"
    fh = lock_path.open("a+")
    fcntl.flock(fh.fileno(), fcntl.LOCK_SH)
    return fh


def desk_is_open(folder: Path | None = None) -> bool:
    """True while any desk holds its lock."""
    lock_path = (Path(folder) if folder is not None else DEFAULT_LOCK_DIR) / "desk.lock"
    if not lock_path.exists():
        return False
    fh = lock_path.open("a+")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        return True
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()
    return False


def wait_for_desk(folder: Path | None = None, seconds: float = 5) -> None:
    """Return once no desk is open. Called before every import step, on the CPU or the GPU."""
    while desk_is_open(folder):
        time.sleep(seconds)


@contextmanager
def gpu_turn(folder: Path | None = None, poll: float = 0.2):
    """Wait for the desk, then for the other import workers, and hold the GPU for the block."""
    root = _dir(folder)
    gpu_lock_path = root / "gpu.lock"
    fh = None
    while True:
        wait_for_desk(root, seconds=poll)
        fh = gpu_lock_path.open("a+")
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        if not desk_is_open(root):
            break
        # A desk opened while we were waiting on gpu.lock — yield immediately!
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        fh.close()
        fh = None
        time.sleep(poll)
    try:
        yield
    finally:
        if fh is not None:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            finally:
                fh.close()


def gpu_python() -> Path | None:
    """The ROCm interpreter, or None when this machine has no usable GPU and the CPU path should run."""
    override = os.environ.get("KARAOKE_GPU_PYTHON")
    if override is not None:
        val = override.strip()
        if not val or val.lower() in ("none", "cpu", "0", "false"):
            return None
        cand = Path(val)
    else:
        data = Path(os.environ.get("KARAOKE_DATA", "/mnt/storage/holmes-karaoke"))
        cand = data / "private/voice-transform/gpu/bin/python3"
    if not cand.is_file():
        return None
    if os.environ.get("KARAOKE_GPU_SKIP_PROBE") == "1":
        return cand
    key = str(cand.resolve())
    if key not in _GPU_PROBE_CACHE:
        try:
            proc = subprocess.run(
                [str(cand), "-c", "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
            )
            _GPU_PROBE_CACHE[key] = proc.returncode == 0
        except Exception:
            _GPU_PROBE_CACHE[key] = False
    return cand if _GPU_PROBE_CACHE[key] else None
