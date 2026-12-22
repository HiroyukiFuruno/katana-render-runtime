from __future__ import annotations

from contextlib import ExitStack
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest

import managed_output_contract as contract
import managed_validation_output as managed
from managed_output_fixture import ManagedOutputFixture
from managed_scratch_orphan_fixture import unrelated_orphan, wait_for_group_exit


class ManagedScratchSurvivorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = ManagedOutputFixture(self)

    @unittest.skipUnless(os.name == "posix", "POSIX process-group and lease semantics")
    def test_normal_child_exit_preserves_then_recovers_surviving_process_group(self) -> None:
        self.assert_survivor_recovery(detached=False)

    @unittest.skipUnless(os.name == "posix", "POSIX separate session and lease semantics")
    def test_normal_child_exit_protects_detached_survivor_without_lease(self) -> None:
        self.assert_survivor_recovery(detached=True)

    @unittest.skipUnless(os.name == "posix", "POSIX separate session without lease")
    def test_normal_child_exit_protects_detached_survivor_in_other_directory(self) -> None:
        self.assert_survivor_recovery(detached=True, outside=True)

    @unittest.skipUnless(os.name == "posix", "POSIX orphan before interruption")
    def test_sigterm_after_intermediary_exit_keeps_detached_grandchild(self) -> None:
        self.assert_survivor_recovery(detached=True, interrupt=True)

    @unittest.skipUnless(os.name == "posix", "POSIX process handoff semantics")
    def test_normal_exit_keeps_forked_survivor_generation(self) -> None:
        self.assert_survivor_recovery(detached=True, handoff=True)

    @unittest.skipUnless(os.name == "posix", "POSIX process handoff semantics")
    def test_sigterm_keeps_forked_survivor_generation(self) -> None:
        self.assert_survivor_recovery(detached=True, interrupt=True, handoff=True)

    @unittest.skipUnless(os.name == "posix", "POSIX double fork between cleanups")
    def test_intermediate_generation_exits_before_cleanup(self) -> None:
        self.assert_survivor_recovery(detached=True, handoff=True, double=True)

    @unittest.skipUnless(sys.platform == "darwin", "macOS original parent identity")
    def test_unrelated_orphan_does_not_prevent_final_cleanup_after_handoff(self) -> None:
        with ExitStack() as concurrent:
            self.assert_survivor_recovery(detached=True, handoff=True, concurrent=concurrent)

    @unittest.skipUnless(sys.platform == "darwin", "macOS original parent identity")
    def test_unrelated_orphan_does_not_block_cleanup_if_started_before_interrupt(self) -> None:
        with ExitStack() as concurrent:
            self.assert_survivor_recovery(detached=True, handoff=True, concurrent=concurrent, interrupt=True)

    def assert_survivor_recovery(self, *, detached: bool, outside: bool = False,
                                 interrupt: bool = False, handoff: bool = False,
                                 concurrent: ExitStack | None = None, double: bool = False) -> None:
        output = self.fixture.root / "tmp/validation-scratch/survivor"
        ready = self.fixture.root / "survivor-ready"
        release = self.fixture.root / "survivor-release"
        finished = self.fixture.root / "survivor-finished"

        survivor_code = (
            "import os,sys,time\n"
            "from pathlib import Path\n"
            "ready,release,finished=map(Path,sys.argv[1:])\n"
            "ready.write_text(str(os.getpgrp()))\n"
            "deadline=time.monotonic()+8\n"
            "while not release.exists() and time.monotonic()<deadline:\n"
            "    time.sleep(.01)\n"
            "target=Path(os.environ['CARGO_TARGET_DIR'])\n"
            "finished.write_text(str(release.exists() and target.is_dir()))\n"
        )
        handoff_files = [self.fixture.root / name for name in ("a-ready", "handoff", "b-ready")]
        if handoff:
            ready = handoff_files[0]
            survivor_code = (
                "import os,sys,time\n"
                "from pathlib import Path\n"
                "ready,go,bready,release,finished=map(Path,sys.argv[1:])\n"
                "ready.write_text(str(os.getpgrp()))\n"
                "deadline=time.monotonic()+8\n"
                "while not go.exists() and time.monotonic()<deadline: time.sleep(.01)\n"
                "if not go.exists(): os._exit(2)\n"
                "if os.fork(): os._exit(0)\n"
                f"if {double} and os.fork(): os._exit(0)\n"
                "os.setsid(); bready.write_text(str(os.getpgrp()))\n"
                "deadline=time.monotonic()+8\n"
                "while not release.exists() and time.monotonic()<deadline: time.sleep(.01)\n"
                "target=Path(os.environ['CARGO_TARGET_DIR'])/'seed'; target.write_text(target.read_text()+'B')\n"
                "finished.write_text(target.read_text())\n"
            )
        done = self.fixture.root / "intermediary-done"
        parent_code = (
            "import subprocess,sys,time\n"
            "from pathlib import Path\n"
            "output,ready,release,finished=map(Path,sys.argv[1:5])\n"
            "output.mkdir()\n"
            "subprocess.Popen([sys.executable,'-c',sys.argv[5],*(sys.argv[8:] or sys.argv[2:5])], "
            "cwd=sys.argv[7], close_fds=True, start_new_session=sys.argv[6]=='True', "
            "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
            "deadline=time.monotonic()+5\n"
            "while not ready.exists() and time.monotonic()<deadline:\n"
            "    time.sleep(.01)\n"
            "if not ready.exists(): raise RuntimeError('survivor did not become ready')\n"
        )
        # このfixtureは自作の一時出力だけを使い、既存の出力やCargo成果物に触れない。
        survivor_args = [ready, release, finished]
        if handoff:
            survivor_args = [*handoff_files, release, finished]
        parent = [sys.executable, "-c", parent_code, *map(str, (output, ready, release, finished)),
                  survivor_code, str(detached), str(self.fixture.root.parent if outside else self.fixture.root),
                  *map(str, survivor_args if handoff else ())]
        if interrupt:
            # 中継の終了を確定してから割り込む。検証対象はリースを継承しない別セッション。
            bridge = (
                "import subprocess,sys,time; from pathlib import Path; "
                "subprocess.run(sys.argv[2:],check=True); Path(sys.argv[1]).touch(); time.sleep(10)"
            )
            parent = [sys.executable, "-c", bridge, str(done), *parent]
        launch = (
            "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
            "from managed_validation_output import run_managed; "
            "raise SystemExit(run_managed('scratch',Path(sys.argv[3]),sys.argv[4:],Path(sys.argv[2]),scratch_cargo=True))"
        )
        argv = [sys.executable, "-c", launch, str(Path(managed.__file__).parent),
                str(self.fixture.root), str(output), *parent]

        process = subprocess.Popen(argv, cwd=self.fixture.root)
        try:
            deadline = time.monotonic() + 5
            while not (done if interrupt else ready).exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.is_file())
            if interrupt:
                self.assertTrue(done.is_file())
                if concurrent:
                    foreign_group = concurrent.enter_context(unrelated_orphan(self.fixture.root))
                process.send_signal(signal.SIGTERM)
            self.assertEqual(process.wait(timeout=10), 143 if interrupt else (0 if detached else 2))
            if concurrent and not interrupt:
                foreign_group = concurrent.enter_context(unrelated_orphan(self.fixture.root))
            if handoff:
                (output / "seed").write_text("seed")
                handoff_files[1].touch()
                deadline = time.monotonic() + 5
                while not handoff_files[2].exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(handoff_files[2].is_file())
                wait_for_group_exit(int(ready.read_text()))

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
                wait_for_group_exit(int(ready.read_text()))
            if handoff and handoff_files[2].is_file():
                wait_for_group_exit(int(handoff_files[2].read_text()))
        self.assertEqual(finished.read_text(), "seedB" if handoff else "True")
        self.run_successor("after")
        if handoff:
            self.run_successor("again")
        if concurrent:
            os.killpg(foreign_group, 0)
        self.assertFalse(output.exists())
        self.assertFalse(marker.exists())
        self.assertFalse(lease.exists())

    def run_successor(self, name: str) -> None:
        successor = self.fixture.root / "tmp/validation-scratch" / name
        command = [sys.executable, "-c", "import sys; from pathlib import Path; Path(sys.argv[1]).mkdir()",
                   str(successor)]
        result = managed.run_managed("scratch", successor, command, self.fixture.root, scratch_cargo=True)
        self.assertEqual(result, 0)
        self.assertFalse(successor.exists())


if __name__ == "__main__":
    unittest.main()
