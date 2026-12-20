from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from local_review_lock import review_lock
from local_review_state import ReviewError


class ProcessLockTest(unittest.TestCase):
    def test_review_lock_reuses_existing_empty_persistent_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            lock = Path(temporary) / "review.lock"
            lock.write_bytes(b"")
            original_stat = lock.stat()
            with review_lock(lock):
                self.assertTrue(lock.is_file())
            self.assertTrue(lock.is_file())
            self.assertEqual(lock.stat().st_size, 0)
            if os.name == "posix":
                self.assertEqual(lock.stat().st_ino, original_stat.st_ino)
            with review_lock(lock):
                self.assertTrue(lock.is_file())

    def test_review_lock_excludes_live_child_and_recovers_after_process_death(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            lock = root / "review.lock"
            lock.write_bytes(b"")
            original_inode = lock.stat().st_ino
            child_environment = os.environ.copy()
            child_environment["PYTHONPATH"] = str(Path(__file__).parent)
            child_code = (
                "import sys, time\n"
                "from pathlib import Path\n"
                "from local_review_lock import review_lock\n"
                "with review_lock(Path(sys.argv[1])):\n"
                "    Path(sys.argv[2]).write_text('ready')\n"
                "    time.sleep(3600)\n"
            )
            terminations = ((signal.SIGTERM, "SIGTERM"), (signal.SIGKILL, "SIGKILL")) \
                if os.name == "posix" else ((None, "terminate"),)
            for child_signal, label in terminations:
                with self.subTest(termination=label):
                    ready = root / f"{label}.ready"
                    child = subprocess.Popen(
                        [sys.executable, "-c", child_code, str(lock), str(ready)],
                        cwd=Path(__file__).parent,
                        env=child_environment,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                    )
                    try:
                        deadline = time.monotonic() + 10
                        while not ready.exists():
                            if child.poll() is not None:
                                _stdout, stderr = child.communicate()
                                self.fail(f"lock child exited before acquiring lock: {stderr}")
                            if time.monotonic() >= deadline:
                                self.fail("lock child did not signal acquisition before deadline")
                            time.sleep(0.01)
                        with self.assertRaisesRegex(ReviewError, "another local review is active"):
                            with review_lock(lock):
                                pass
                        if child_signal is None:
                            child.terminate()
                        else:
                            os.kill(child.pid, child_signal)
                        child.wait(timeout=10)
                        if child_signal is not None:
                            self.assertEqual(child.returncode, -child_signal)
                        self.assertTrue(lock.is_file())
                        if os.name == "posix":
                            self.assertEqual(lock.stat().st_ino, original_inode)
                        with review_lock(lock):
                            self.assertTrue(lock.is_file())
                    finally:
                        if child.poll() is None:
                            child.kill()
                            child.wait(timeout=10)
                        if child.stdout is not None:
                            child.stdout.close()
                        if child.stderr is not None:
                            child.stderr.close()
