"""検証とは別の親から清掃中も残るプロセスを起動する。"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import time


def wait_for_group_exit(group: int) -> None:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.killpg(group, 0)
        except ProcessLookupError:
            return
        except PermissionError:
            # macOSでは終了処理中のグループへの照会が一時的に拒否される。
            pass
        time.sleep(.01)
    raise AssertionError("survivor process group still running")


@contextmanager
def unrelated_orphan(root: Path) -> Iterator[int]:
    ready, release = root / "foreign-group", root / "foreign-release"
    code = """
import os, sys, time
from pathlib import Path
ready, release = map(Path, sys.argv[1:])
if os.fork():
    os._exit(0)
os.setsid()
deadline = time.monotonic() + 10
while os.getppid() != 1 and time.monotonic() < deadline:
    time.sleep(.01)
if os.getppid() == 1:
    ready.write_text(str(os.getpgrp()))
while not release.exists() and time.monotonic() < deadline:
    time.sleep(.01)
"""
    try:
        subprocess.run([sys.executable, "-c", code, str(ready), str(release)],
                       check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=5)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if ready.exists() and (raw := ready.read_text()).isdigit():
                yield int(raw)
                return
            time.sleep(.01)
        raise AssertionError("independent orphan did not start")
    finally:
        release.touch()
        if ready.is_file() and (raw := ready.read_text()).isdigit():
            wait_for_group_exit(int(raw))
