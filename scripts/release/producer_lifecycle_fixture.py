from __future__ import annotations

import os
import sys
import subprocess
import signal
import time
from pathlib import Path
from types import FrameType


def _lifecycle_fixture(mode: str) -> int:
    if mode not in {"exit", "nonzero", "wait", "ignore", "parent", "interrupt-parent-on-term"}:
        raise ValueError("unknown lifecycle fixture mode")
    os.write(1, b"fixture stdout\n")
    os.write(2, b"fixture stderr\n")
    if mode == "parent":
        child = subprocess.Popen([sys.executable, str(Path(__file__).with_name("produce_html_performance_evidence_test.py").resolve()), "--lifecycle-fixture", "wait"])
        os.write(1, f"child={child.pid}\n".encode())
    elif mode in {"wait", "ignore"}:
        if mode == "ignore":
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        time.sleep(30)
    elif mode == "interrupt-parent-on-term":
        def interrupt_parent(signum: int, frame: FrameType | None) -> None:
            del signum, frame
            os.kill(os.getppid(), signal.SIGINT)
            raise SystemExit(0)

        signal.signal(signal.SIGTERM, interrupt_parent)
        os.kill(os.getppid(), signal.SIGINT)
        time.sleep(30)
    return 7 if mode == "nonzero" else 0
