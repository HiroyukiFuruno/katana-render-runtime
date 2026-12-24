from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import managed_output_contract as contract
import managed_validation_output as managed
from managed_output_fixture import ManagedOutputFixture


class ManagedValidationOutputTest(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = ManagedOutputFixture(self)

    def test_success_replaces_previous_managed_run(self) -> None:
        old = self.fixture.output("drawio-ci", "krr-drawio-ci.old")
        old.parent.mkdir(exist_ok=True)
        old.mkdir()
        old_marker = old.parent / ".krr-drawio-ci.old.managed.json"
        old_marker.write_text(json.dumps({"family": "drawio-ci", "output": str(old), "status": "success"}))
        current = self.fixture.output("drawio-ci", "krr-drawio-ci.new")
        self.assertEqual(self.fixture.execute("drawio-ci", current, "import pathlib; pathlib.Path('tmp/krr-drawio-ci.new').mkdir()"), 0)
        self.assertFalse(old.exists())
        self.assertTrue(current.exists())

    def test_failure_removes_current_not_unowned(self) -> None:
        current = self.fixture.output("drawio-full", "krr-drawio-full.failed")
        unowned = self.fixture.root / "tmp" / "krr-drawio-full.unowned"
        unowned.mkdir()
        self.assertEqual(self.fixture.execute("drawio-full", current, "import pathlib; pathlib.Path('tmp/krr-drawio-full.failed').mkdir(); raise SystemExit(7)"), 7)
        self.assertFalse(current.exists())
        self.assertTrue(unowned.exists())

    def test_protected_previous_is_not_retired(self) -> None:
        old = self.fixture.output("drawio-ci", "krr-drawio-ci.keep")
        old.parent.mkdir(exist_ok=True)
        old.mkdir()
        (old.parent / ".krr-drawio-ci.keep.managed.json").write_text(json.dumps({"family": "drawio-ci", "output": str(old), "status": "success"}))
        current = self.fixture.output("drawio-ci", "krr-drawio-ci.next")
        with patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": json.dumps([str(old)])}):
            self.assertEqual(managed.run_managed("drawio-ci", current, [sys.executable, "-c", "import pathlib; pathlib.Path('tmp/krr-drawio-ci.next').mkdir()"], self.fixture.root), 0)
        self.assertTrue(old.exists())

    def test_path_safety(self) -> None:
        with self.assertRaises(ValueError):
            contract.validate_output("drawio-full", str(self.fixture.root / "tmp" / "elsewhere"), self.fixture.root)
        with self.assertRaises(ValueError):
            contract.validate_output("drawio-full", str(self.fixture.root / "tmp" / "krr-drawio-full"), self.fixture.root)

    def test_stage90_retains_previous_on_diagnostic_or_resume(self) -> None:
        old = self.fixture.root / "tmp/html-performance-stage90/old"
        new = old.with_name("new")
        command = [sys.executable, "-c", "from pathlib import Path; Path('tmp/html-performance-stage90/old').mkdir()"]
        self.assertEqual(managed.run_managed("html-stage90", old, command, self.fixture.root), 0)
        command = [sys.executable, "-c", "from pathlib import Path; Path('tmp/html-performance-stage90/new').mkdir()"]
        self.assertEqual(managed.run_managed("html-stage90", new, command, self.fixture.root, keep_previous=True), 0)
        self.assertTrue(old.is_dir())
        self.assertTrue(new.is_dir())

    def test_retained_bundle_reference_protects_previous_stage(self) -> None:
        old = self.fixture.root / "tmp/html-performance-stage90/old"
        new = old.with_name("new")
        first = [sys.executable, "-c", "from pathlib import Path; Path('tmp/html-performance-stage90/old').mkdir()"]
        self.assertEqual(managed.run_managed("html-stage90", old, first, self.fixture.root), 0)
        bundle = self.fixture.root / "tmp/html-performance-retained/run-a/measurement/bundle/bundle.json"
        bundle.parent.mkdir(parents=True)
        bundle.write_text(json.dumps({"files": [{"originalPath": str(old / "captures/raw.png")}]}))
        second = [sys.executable, "-c", "from pathlib import Path; Path('tmp/html-performance-stage90/new').mkdir()"]
        self.assertEqual(managed.run_managed("html-stage90", new, second, self.fixture.root), 0)
        self.assertTrue(old.is_dir())

    def test_scratch_skips_retained_bundles_and_keeps_explicit_reservations(self) -> None:
        bundle = self.fixture.root / "tmp/html-performance-retained/run-a/measurement/bundle/bundle.json"
        bundle.parent.mkdir(parents=True)
        bundle.write_text("unfinished bundle")
        output = self.fixture.root / "tmp/validation-scratch/reserved"
        script = (
            "import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
            "from managed_validation_output import run_managed; "
            "raise SystemExit(run_managed('scratch',Path(sys.argv[3]),sys.argv[4:],Path(sys.argv[2])))"
        )
        argv = [sys.executable, "-B", "-c", script, str(Path(managed.__file__).parent),
                str(self.fixture.root), str(output), sys.executable, "-c",
                "from pathlib import Path; Path('tmp/validation-scratch/reserved').mkdir()"]
        with patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": json.dumps([str(output)])}):
            self.assertEqual(subprocess.run(argv, timeout=10, check=False).returncode, 0)
        self.assertTrue(output.is_dir())
        successor = output.with_name("successor")
        self.assertEqual(self.fixture.execute("scratch", successor,
            "from pathlib import Path; Path('tmp/validation-scratch/successor').mkdir()"), 0)
        self.assertFalse(output.exists())
        self.assertFalse(successor.exists())
        self.assertEqual(bundle.read_text(), "unfinished bundle")

    def test_malformed_protection_fails_closed_before_execution(self) -> None:
        output = self.fixture.output("drawio-ci", "krr-drawio-ci.invalid")
        with patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": "not-json"}):
            with self.assertRaises(ValueError):
                self.fixture.execute("drawio-ci", output, "raise SystemExit(0)")
        self.assertFalse(output.exists())

    def test_released_protection_does_not_keep_old_run_forever(self) -> None:
        old = self.fixture.output("drawio-ci", "krr-drawio-ci.first")
        new = self.fixture.output("drawio-ci", "krr-drawio-ci.second")
        with patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": json.dumps([str(old)])}):
            self.assertEqual(self.fixture.execute("drawio-ci", old, "from pathlib import Path; Path('tmp/krr-drawio-ci.first').mkdir()"), 0)
        self.assertEqual(self.fixture.execute("drawio-ci", new, "from pathlib import Path; Path('tmp/krr-drawio-ci.second').mkdir()"), 0)
        self.assertFalse(old.exists())
        self.assertFalse((old.parent / ".krr-drawio-ci.first.managed.json").exists())

    def test_failed_stage_preserves_only_resume_pair_until_replacement(self) -> None:
        old = self.fixture.root / "tmp/html-performance-stage90/old"
        code = ("from pathlib import Path; p=Path('tmp/html-performance-stage90/old/captures'); "
                "p.mkdir(parents=True); (p/'catalog-stage90-capture-observation.json').write_text('{}'); "
                "(p/'catalog-stage90-captures.json').write_text('{}'); raise SystemExit(7)")
        self.assertEqual(self.fixture.execute("html-stage90", old, code), 7)
        self.assertTrue(old.is_dir())
        new = old.with_name("new")
        self.assertEqual(self.fixture.execute("html-stage90", new, "from pathlib import Path; Path('tmp/html-performance-stage90/new').mkdir()"), 0)
        self.assertFalse(old.exists())


if __name__ == "__main__":
    unittest.main()
