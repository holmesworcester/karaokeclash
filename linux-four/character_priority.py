"""Leave the integrated GPU power headroom while a live character is running."""

from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import select
import subprocess
import sys


# The library transcriber and Radeon share a power budget. Even low-priority
# CPU jobs can slow a 29 ms voice prediction past its 40 ms deadline.
_uid = os.getuid()
MIDI_QUOTA = (Path(f"/sys/fs/cgroup/user.slice/user-{_uid}.slice/user@{_uid}.service")
              / "app.slice/karaoke-backing-midi.service/cpu.max")
LIVE_QUOTA = b"5000 5000"  # One CPU, with a short period to avoid long bursts.


def watch_quota(path, pipe):
    """Follow service restarts until the worker closes its pipe, even on desk crashes."""
    while not select.select([pipe], [], [], 0)[0]:
        try:
            with path.open("r+") as quota:
                fd = quota.fileno()
                # Serialize cleanup with a second character starting immediately.
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                original = os.pread(fd, 128, 0).strip()
                if original.startswith(b"max "):
                    os.pwrite(fd, LIVE_QUOTA + b"\n", 0)
                    try:
                        while os.path.samefile(fd, path):
                            if select.select([pipe], [], [], .5)[0]:
                                return
                    finally:
                        # Restore only our own change on the original service.
                        if os.pread(fd, 128, 0).strip() == LIVE_QUOTA:
                            os.pwrite(fd, original + b"\n", 0)
        except OSError:
            # The timer may start or finish the service during a performance.
            pass
        if select.select([pipe], [], [], .5)[0]:
            return


@contextmanager
def live_priority():
    # The service is optional. Keep the guard outside the GUI process so a
    # closed pipe also releases the limit on an abnormal desk exit.
    guard = None
    if MIDI_QUOTA.parent.parent.is_dir():
        try:
            guard = subprocess.Popen([sys.executable, "-I", "-S", __file__, str(MIDI_QUOTA)],
                                     stdin=subprocess.PIPE, start_new_session=True, env={})
        except OSError:
            pass
    try:
        yield
    finally:
        if guard is not None:
            try:
                guard.stdin.close()
            except OSError:
                pass
            try:
                guard.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                guard.terminate()
                try:
                    guard.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    guard.kill()


if __name__ == "__main__":
    watch_quota(Path(sys.argv[1]), sys.stdin)
