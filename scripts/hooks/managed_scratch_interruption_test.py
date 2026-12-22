from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import managed_output_contract as contract
import managed_validation_output as managed
from managed_output_fixture import ManagedOutputFixture


class ManagedScratchInterruptionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = ManagedOutputFixture(self)

    def test_successful_scratch_is_removed_with_its_marker(self) -> None:
        output = self.fixture.root / "tmp/validation-scratch/probe"
        self.assertEqual(self.fixture.execute("scratch", output, "from pathlib import Path; Path('tmp/validation-scratch/probe').mkdir()"), 0)
        self.assertFalse(output.exists())
        self.assertFalse((output.parent / ".probe.managed.json").exists())

    def test_scratch_cargo_removes_build_output_but_preserves_external_log(self) -> None:
        for status in (0, 7):
            with self.subTest(status=status):
                output = self.fixture.root / f"tmp/validation-scratch/cargo-{status}"
                log = self.fixture.root / f"result-{status}.txt"
                command = [
                    sys.executable, "-c",
                    "import os, pathlib, sys; target = pathlib.Path(os.environ['CARGO_TARGET_DIR']); "
                    "build = pathlib.Path(os.environ['CARGO_BUILD_BUILD_DIR']); "
                    "assert build.parent == target; build.mkdir(parents=True); "
                    "(build / 'artifact').touch(); pathlib.Path(sys.argv[1]).touch(); "
                    "raise SystemExit(int(sys.argv[2]))",
                    str(log), str(status),
                ]
                self.assertEqual(managed.run_managed(
                    "scratch", output, command, self.fixture.root, scratch_cargo=True,
                ), status)
                self.assertFalse(output.exists())
                self.assertTrue(log.is_file())

    def test_scratch_cargo_rejects_target_directory_override(self) -> None:
        output = self.fixture.root / "tmp/validation-scratch/probe"
        with self.assertRaisesRegex(ValueError, "owns the target directory"):
            managed.run_managed("scratch", output, ["cargo", "build", "--target-dir", "other"],
                                self.fixture.root, scratch_cargo=True)
        self.assertFalse(output.exists())

    @unittest.skipIf(os.name == "nt", "POSIX process group signal semantics")
    def test_scratch_cargo_recovers_after_detached_child_releases_lease(self) -> None:
        self.assert_detached_child_is_protected(True)

    @unittest.skipIf(os.name == "nt", "POSIX process group signal semantics")
    def test_interrupted_scratch_cargo_protects_detached_child_without_lease(self) -> None:
        self.assert_detached_child_is_protected(False)

    @unittest.skipIf(os.name == "nt", "POSIX process group signal semantics")
    def test_scratch_cargo_terminates_child_when_marker_write_fails(self) -> None:
        output = self.fixture.root / "tmp/validation-scratch/failed-marker"
        ready, received, release = (self.fixture.root / name for name in ("ready", "received", "release"))
        code = (
            "import signal,sys,time; from pathlib import Path; "
            "ready,received,release=map(Path,sys.argv[1:]);\n"
            "def stop(signum,frame):\n received.write_text(str(signum))\n raise SystemExit(0)\n"
            "signal.signal(signal.SIGTERM,stop); ready.touch(); deadline=time.monotonic()+9\n"
            "while not release.exists() and time.monotonic()<deadline: time.sleep(.01)"
        )
        write_marker = contract._write_marker
        first_write = True

        def fail_first_write(path: Path, info: dict[str, object]) -> None:
            nonlocal first_write
            if first_write:
                first_write = False
                deadline = time.monotonic() + 4
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                raise OSError("test marker write failure")
            write_marker(path, info)

        try:
            with patch.object(contract, "_write_marker", side_effect=fail_first_write):
                code_result = managed.run_managed(
                    "scratch", output, [sys.executable, "-c", code, *map(str, (ready, received, release))],
                    self.fixture.root, scratch_cargo=True,
                )
            self.assertTrue(received.exists())
            self.assertEqual(received.read_text(), str(signal.SIGTERM.value))
            self.assertEqual(code_result, 127)
        finally:
            release.touch()

    def assert_detached_child_is_protected(self, inherit_lease: bool) -> None:
        output = self.fixture.root / "tmp/validation-scratch/detached"
        ready = self.fixture.root / "ready"
        release = self.fixture.root / "release"
        result = self.fixture.root / "result"
        child_code = (
            "import sys,time; from pathlib import Path; output,ready,release,result=map(Path,sys.argv[1:]); "
            "ready.touch(); deadline=time.monotonic()+4\n"
            "while not release.exists() and time.monotonic()<deadline: time.sleep(.01)\n"
            "result.write_text(str(output.is_dir()))"
        )
        parent_code = (
            "import os,subprocess,sys,time; from pathlib import Path; "
            "output,ready,release,result=map(Path,sys.argv[1:5]); output.mkdir(); "
            "lease=output.parent/('.'+output.name+'.managed.lease'); inode=lease.stat().st_ino; "
            "fds=[]\n"
            "for fd in range(3,128):\n"
            " try:\n  if os.fstat(fd).st_ino==inode: fds.append(fd)\n"
            " except OSError: pass\n"
            "assert len(fds)==1\n"
            "subprocess.Popen([sys.executable,'-c',sys.argv[5],*sys.argv[1:5]], "
            "start_new_session=True,pass_fds=tuple(fds) if sys.argv[6]=='True' else ()); "
            "deadline=time.monotonic()+4\n"
            "while not ready.exists() and time.monotonic()<deadline: time.sleep(.01)\n"
            "assert ready.exists()\n"
            "if sys.argv[6]=='False': time.sleep(4)"
        )
        parent = [sys.executable, "-c", parent_code, *map(str, (output, ready, release, result)),
                  child_code, str(inherit_lease)]
        launch = (
            "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
            "from managed_validation_output import run_managed; "
            "raise SystemExit(run_managed('scratch',Path(sys.argv[3]),sys.argv[4:],Path(sys.argv[2]),scratch_cargo=True))"
        )
        argv = [sys.executable, "-c", launch, str(Path(managed.__file__).parent),
                str(self.fixture.root), str(output), *parent]
        with subprocess.Popen(argv) as launcher:
            deadline = time.monotonic() + 4
            while not ready.exists() and launcher.poll() is None and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            if not inherit_lease:
                launcher.send_signal(signal.SIGINT)
            self.assertEqual(launcher.wait(timeout=10), 0 if inherit_lease else 130)
        self.assertTrue(output.is_dir())
        successor = output.with_name("successor")
        command = [sys.executable, "-c", "import os; from pathlib import Path; Path(os.environ['CARGO_TARGET_DIR']).mkdir()"]
        self.assertEqual(managed.run_managed("scratch", successor, command, self.fixture.root, scratch_cargo=True), 0)
        self.assertTrue(output.is_dir())
        release.touch()
        deadline = time.monotonic() + 4
        while output.exists() and time.monotonic() < deadline:
            if result.is_file():
                self.assertEqual(managed.run_managed("scratch", successor, command, self.fixture.root, scratch_cargo=True), 0)
            time.sleep(.01)
        self.assertEqual(result.read_text(), "True")
        self.assertFalse(output.exists())
        self.assertFalse(contract._lease(output).exists())

    @unittest.skipIf(os.name == "nt", "POSIX process group signal semantics")
    def test_interruption_cleans_output(self) -> None:
        script = (
            "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
            "from managed_validation_output import run_managed; "
            "raise SystemExit(run_managed('html-fidelity', Path(sys.argv[2]), sys.argv[4:], Path(sys.argv[3])))"
        )
        child_code = "import pathlib,sys,time; pathlib.Path(sys.argv[1]).mkdir(); time.sleep(30)"
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=sig):
                output = self.fixture.output("html-fidelity", f"run-{sig.value}")
                argv = [sys.executable, "-c", script, str(Path(managed.__file__).parent),
                        str(output), str(self.fixture.root), sys.executable, "-c", child_code, str(output)]
                process = subprocess.Popen(argv, cwd=self.fixture.root)
                try:
                    deadline = time.monotonic() + 5
                    while not output.exists() and process.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.01)
                    self.assertTrue(output.is_dir())
                    process.send_signal(sig)
                    self.assertEqual(process.wait(timeout=10), 128 + sig.value)
                    self.assertFalse(output.exists())
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
