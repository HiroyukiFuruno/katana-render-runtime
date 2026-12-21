from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import time
import unittest

import managed_output_contract as contract
import managed_validation_output as managed
from managed_output_fixture import ManagedOutputFixture


class ManagedScratchSurvivorTest(ManagedOutputFixture):
    @unittest.skipUnless(os.name == "posix", "POSIX process-group and lease semantics")
    def test_normal_child_exit_preserves_then_recovers_surviving_process_group(self) -> None:
        output = self.root / "tmp/validation-scratch/survivor"
        ready = self.root / "survivor-ready"
        release = self.root / "survivor-release"
        finished = self.root / "survivor-finished"

        survivor_code = (
            "import os,sys,time\n"
            "from pathlib import Path\n"
            "ready,release,finished=map(Path,sys.argv[1:])\n"
            "ready.write_text(str(os.getpgrp()))\n"
            "deadline=time.monotonic()+8\n"
            "while not release.exists() and time.monotonic()<deadline:\n"
            "    time.sleep(.01)\n"
            "finished.write_text(str(release.exists()))\n"
        )
        parent_code = (
            "import subprocess,sys,time\n"
            "from pathlib import Path\n"
            "output,ready,release,finished=map(Path,sys.argv[1:5])\n"
            "output.mkdir()\n"
            "subprocess.Popen([sys.executable,'-c',sys.argv[5],*sys.argv[2:5]], close_fds=True)\n"
            "deadline=time.monotonic()+5\n"
            "while not ready.exists() and time.monotonic()<deadline:\n"
            "    time.sleep(.01)\n"
            "if not ready.exists(): raise RuntimeError('survivor did not become ready')\n"
        )
        # このfixtureは自作の一時出力だけを使い、既存の出力やCargo成果物に触れない。
        parent = [sys.executable, "-c", parent_code, *map(str, (output, ready, release, finished)), survivor_code]
        launch = (
            "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
            "from managed_validation_output import run_managed; "
            "raise SystemExit(run_managed('scratch',Path(sys.argv[3]),sys.argv[4:],Path(sys.argv[2]),scratch_cargo=True))"
        )
        argv = [sys.executable, "-c", launch, str(Path(managed.__file__).parent),
                str(self.root), str(output), *parent]

        process = subprocess.Popen(argv, cwd=self.root)
        try:
            deadline = time.monotonic() + 5
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.is_file())
            self.assertEqual(process.wait(timeout=10), 2)

            marker = contract._marker(output)
            lease = contract._lease(output)
            self.assertTrue(output.is_dir())
            self.assertTrue(marker.is_file())
            self.assertTrue(lease.is_file())

            self.run_successor("during")
            self.assertTrue(output.is_dir())
        finally:
            release.touch()
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
            if ready.is_file():
                self.wait_for_group_exit(int(ready.read_text()))
        self.assertEqual(finished.read_text(), "True")
        self.run_successor("after")
        self.assertFalse(output.exists())
        self.assertFalse(marker.exists())
        self.assertFalse(lease.exists())

    def wait_for_group_exit(self, group: int) -> None:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.killpg(group, 0)
            except ProcessLookupError:
                return
            time.sleep(.01)
        self.fail("survivor process group still running")

    def run_successor(self, name: str) -> None:
        successor = self.root / "tmp/validation-scratch" / name
        command = [sys.executable, "-c", "import sys; from pathlib import Path; Path(sys.argv[1]).mkdir()",
                   str(successor)]
        result = managed.run_managed("scratch", successor, command, self.root, scratch_cargo=True)
        self.assertEqual(result, 0)
        self.assertFalse(successor.exists())


if __name__ == "__main__":
    unittest.main()
