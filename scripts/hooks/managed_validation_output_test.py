from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import managed_validation_output as managed
from local_review_state import ReviewError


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

    def test_stage90_capture_rejects_while_performance_producer_holds_ownership(self) -> None:
        release_scripts = Path(__file__).resolve().parents[1] / "release"
        with patch.object(sys, "path", [str(release_scripts), *sys.path]):
            from produce_html_performance_evidence import candidate_build_locks

        output = self.root / "tmp/html-performance-stage90/capture"
        code = "from pathlib import Path; Path('tmp/html-performance-stage90/capture').mkdir()"
        with candidate_build_locks(self.root):
            with self.assertRaisesRegex(ReviewError, "another local review is active"):
                self.execute("html-stage90", output, code)
            self.assertFalse(output.exists())
        self.assertEqual(self.execute("html-stage90", output, code), 0)
        self.assertTrue(output.is_dir())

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
    def test_interruption_cleans_output(self) -> None:
        output = self.output("html-fidelity", "run-1")
        output.parent.mkdir()
        child_code = "import pathlib,time; pathlib.Path('tmp/html-fidelity-runs/run-1').mkdir(); time.sleep(30)"
        script = (
            f"import sys; sys.path.insert(0, {str(Path(managed.__file__).parent)!r}); import managed_validation_output as m; "
            f"from pathlib import Path; raise SystemExit(m.run_managed('html-fidelity', Path({str(output)!r}), "
            f"[sys.executable, '-c', {child_code!r}], Path({str(self.root)!r})))"
        )
        process = subprocess.Popen([sys.executable, "-c", script], cwd=self.root)
        marker = output.parent / ".run-1.managed.json"
        deadline = time.monotonic() + 5
        while (not marker.exists() or not output.exists()) and time.monotonic() < deadline:
            time.sleep(0.01)
        process.terminate()
        self.assertEqual(process.wait(timeout=10), 143)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
