from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import managed_validation_output as managed


class ManagedValidationOutputTest(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": "[]"})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        (self.root / "tmp").mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def output(self, family: str, name: str) -> Path:
        return self.root / "tmp" / ("html-fidelity-runs" if family == "html-fidelity" else "") / name

    def execute(self, family: str, output: Path, code: str) -> int:
        return managed.run_managed(family, output, [sys.executable, "-c", code], self.root)

    def test_success_replaces_previous_managed_run(self) -> None:
        old = self.output("drawio-ci", "krr-drawio-ci.old")
        old.parent.mkdir(exist_ok=True)
        old.mkdir()
        old_marker = old.parent / ".krr-drawio-ci.old.managed.json"
        old_marker.write_text(json.dumps({"family": "drawio-ci", "output": str(old), "status": "success"}))
        current = self.output("drawio-ci", "krr-drawio-ci.new")
        self.assertEqual(self.execute("drawio-ci", current, "import pathlib; pathlib.Path('tmp/krr-drawio-ci.new').mkdir()"), 0)
        self.assertFalse(old.exists())
        self.assertTrue(current.exists())

    def test_failure_removes_current_not_unowned(self) -> None:
        current = self.output("drawio-full", "krr-drawio-full.failed")
        unowned = self.root / "tmp" / "krr-drawio-full.unowned"
        unowned.mkdir()
        self.assertEqual(self.execute("drawio-full", current, "import pathlib; pathlib.Path('tmp/krr-drawio-full.failed').mkdir(); raise SystemExit(7)"), 7)
        self.assertFalse(current.exists())
        self.assertTrue(unowned.exists())

    def test_protected_previous_is_not_retired(self) -> None:
        old = self.output("drawio-ci", "krr-drawio-ci.keep")
        old.parent.mkdir(exist_ok=True)
        old.mkdir()
        (old.parent / ".krr-drawio-ci.keep.managed.json").write_text(json.dumps({"family": "drawio-ci", "output": str(old), "status": "success"}))
        current = self.output("drawio-ci", "krr-drawio-ci.next")
        with patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": json.dumps([str(old)])}):
            self.assertEqual(managed.run_managed("drawio-ci", current, [sys.executable, "-c", "import pathlib; pathlib.Path('tmp/krr-drawio-ci.next').mkdir()"], self.root), 0)
        self.assertTrue(old.exists())

    def test_path_safety(self) -> None:
        with self.assertRaises(ValueError):
            managed.validate_output("drawio-full", str(self.root / "tmp" / "elsewhere"), self.root)
        with self.assertRaises(ValueError):
            managed.validate_output("drawio-full", str(self.root / "tmp" / "krr-drawio-full"), self.root)

    def test_stage90_retains_previous_on_diagnostic_or_resume(self) -> None:
        old = self.root / "tmp/html-performance-stage90/old"
        new = old.with_name("new")
        command = [sys.executable, "-c", "from pathlib import Path; Path('tmp/html-performance-stage90/old').mkdir()"]
        self.assertEqual(managed.run_managed("html-stage90", old, command, self.root), 0)
        command = [sys.executable, "-c", "from pathlib import Path; Path('tmp/html-performance-stage90/new').mkdir()"]
        self.assertEqual(managed.run_managed("html-stage90", new, command, self.root, keep_previous=True), 0)
        self.assertTrue(old.is_dir())
        self.assertTrue(new.is_dir())

    def test_retained_bundle_reference_protects_previous_stage(self) -> None:
        old = self.root / "tmp/html-performance-stage90/old"
        new = old.with_name("new")
        first = [sys.executable, "-c", "from pathlib import Path; Path('tmp/html-performance-stage90/old').mkdir()"]
        self.assertEqual(managed.run_managed("html-stage90", old, first, self.root), 0)
        bundle = self.root / "tmp/html-performance-retained/run-a/measurement/bundle/bundle.json"
        bundle.parent.mkdir(parents=True)
        bundle.write_text(json.dumps({"files": [{"originalPath": str(old / "captures/raw.png")}]}))
        second = [sys.executable, "-c", "from pathlib import Path; Path('tmp/html-performance-stage90/new').mkdir()"]
        self.assertEqual(managed.run_managed("html-stage90", new, second, self.root), 0)
        self.assertTrue(old.is_dir())

    def test_scratch_skips_retained_bundles_and_keeps_explicit_reservations(self) -> None:
        bundle = self.root / "tmp/html-performance-retained/run-a/measurement/bundle/bundle.json"
        bundle.parent.mkdir(parents=True)
        bundle.write_text("unfinished bundle")
        output = self.root / "tmp/validation-scratch/reserved"
        script = (
            "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
            "from managed_validation_output import run_managed; "
            "raise SystemExit(run_managed('scratch',Path(sys.argv[3]),sys.argv[4:],Path(sys.argv[2])))"
        )
        argv = [sys.executable, "-B", "-c", script, str(Path(managed.__file__).parent),
                str(self.root), str(output), sys.executable, "-c",
                "from pathlib import Path; Path('tmp/validation-scratch/reserved').mkdir()"]
        with patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": json.dumps([str(output)])}):
            self.assertEqual(subprocess.run(argv, timeout=10, check=False).returncode, 0)
        self.assertTrue(output.is_dir())
        successor = output.with_name("successor")
        self.assertEqual(self.execute("scratch", successor,
            "from pathlib import Path; Path('tmp/validation-scratch/successor').mkdir()"), 0)
        self.assertFalse(output.exists())
        self.assertFalse(successor.exists())
        self.assertEqual(bundle.read_text(), "unfinished bundle")

    def test_malformed_protection_fails_closed_before_execution(self) -> None:
        output = self.output("drawio-ci", "krr-drawio-ci.invalid")
        with patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": "not-json"}):
            with self.assertRaises(ValueError):
                self.execute("drawio-ci", output, "raise SystemExit(0)")
        self.assertFalse(output.exists())

    def test_successful_scratch_is_removed_with_its_marker(self) -> None:
        output = self.root / "tmp/validation-scratch/probe"
        self.assertEqual(self.execute("scratch", output, "from pathlib import Path; Path('tmp/validation-scratch/probe').mkdir()"), 0)
        self.assertFalse(output.exists())
        self.assertFalse((output.parent / ".probe.managed.json").exists())

    def test_scratch_cargo_removes_build_output_but_preserves_external_log(self) -> None:
        for status in (0, 7):
            with self.subTest(status=status):
                output = self.root / f"tmp/validation-scratch/cargo-{status}"
                log = self.root / f"result-{status}.txt"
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
                    "scratch", output, command, self.root, scratch_cargo=True,
                ), status)
                self.assertFalse(output.exists())
                self.assertTrue(log.is_file())

    def test_scratch_cargo_rejects_target_directory_override(self) -> None:
        output = self.root / "tmp/validation-scratch/probe"
        with self.assertRaisesRegex(ValueError, "owns the target directory"):
            managed.run_managed("scratch", output, ["cargo", "build", "--target-dir", "other"],
                                self.root, scratch_cargo=True)
        self.assertFalse(output.exists())

    def test_released_protection_does_not_keep_old_run_forever(self) -> None:
        old = self.output("drawio-ci", "krr-drawio-ci.first")
        new = self.output("drawio-ci", "krr-drawio-ci.second")
        with patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": json.dumps([str(old)])}):
            self.assertEqual(self.execute("drawio-ci", old, "from pathlib import Path; Path('tmp/krr-drawio-ci.first').mkdir()"), 0)
        self.assertEqual(self.execute("drawio-ci", new, "from pathlib import Path; Path('tmp/krr-drawio-ci.second').mkdir()"), 0)
        self.assertFalse(old.exists())
        self.assertFalse((old.parent / ".krr-drawio-ci.first.managed.json").exists())

    def test_failed_stage_preserves_only_resume_pair_until_replacement(self) -> None:
        old = self.root / "tmp/html-performance-stage90/old"
        code = ("from pathlib import Path; p=Path('tmp/html-performance-stage90/old/captures'); "
                "p.mkdir(parents=True); (p/'catalog-stage90-capture-observation.json').write_text('{}'); "
                "(p/'catalog-stage90-captures.json').write_text('{}'); raise SystemExit(7)")
        self.assertEqual(self.execute("html-stage90", old, code), 7)
        self.assertTrue(old.is_dir())
        new = old.with_name("new")
        self.assertEqual(self.execute("html-stage90", new, "from pathlib import Path; Path('tmp/html-performance-stage90/new').mkdir()"), 0)
        self.assertFalse(old.exists())

    @unittest.skipIf(os.name == "nt", "POSIX process group signal semantics")
    def test_scratch_cargo_recovers_after_detached_child_releases_lease(self) -> None:
        self.assert_detached_child_is_protected(True)

    @unittest.skipIf(os.name == "nt", "POSIX process group signal semantics")
    def test_interrupted_scratch_cargo_protects_detached_child_without_lease(self) -> None:
        self.assert_detached_child_is_protected(False)

    @unittest.skipIf(os.name == "nt", "POSIX process group signal semantics")
    def test_scratch_cargo_terminates_child_when_marker_write_fails(self) -> None:
        output = self.root / "tmp/validation-scratch/failed-marker"
        ready, received, release = (self.root / name for name in ("ready", "received", "release"))
        code = (
            "import signal,sys,time; from pathlib import Path; "
            "ready,received,release=map(Path,sys.argv[1:]);\n"
            "def stop(signum,frame):\n received.write_text(str(signum))\n raise SystemExit(0)\n"
            "signal.signal(signal.SIGTERM,stop); ready.touch(); deadline=time.monotonic()+9\n"
            "while not release.exists() and time.monotonic()<deadline: time.sleep(.01)"
        )
        write_marker = managed._write_marker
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
            with patch.object(managed, "_write_marker", side_effect=fail_first_write):
                code_result = managed.run_managed(
                    "scratch", output, [sys.executable, "-c", code, *map(str, (ready, received, release))],
                    self.root, scratch_cargo=True,
                )
            self.assertTrue(received.exists())
            self.assertEqual(received.read_text(), str(signal.SIGTERM.value))
            self.assertEqual(code_result, 127)
        finally:
            release.touch()

    def assert_detached_child_is_protected(self, inherit_lease: bool) -> None:
        output = self.root / "tmp/validation-scratch/detached"
        ready = self.root / "ready"
        release = self.root / "release"
        result = self.root / "result"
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
                str(self.root), str(output), *parent]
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
        self.assertEqual(managed.run_managed("scratch", successor, command, self.root, scratch_cargo=True), 0)
        self.assertTrue(output.is_dir())
        release.touch()
        deadline = time.monotonic() + 4
        while output.exists() and time.monotonic() < deadline:
            if result.is_file():
                self.assertEqual(managed.run_managed("scratch", successor, command, self.root, scratch_cargo=True), 0)
            time.sleep(.01)
        self.assertEqual(result.read_text(), "True")
        self.assertFalse(output.exists())
        self.assertFalse(managed._lease(output).exists())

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
                output = self.output("html-fidelity", f"run-{sig.value}")
                argv = [sys.executable, "-c", script, str(Path(managed.__file__).parent),
                        str(output), str(self.root), sys.executable, "-c", child_code, str(output)]
                process = subprocess.Popen(argv, cwd=self.root)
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
