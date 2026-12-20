from __future__ import annotations

import json
import os
import platform
import sys
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from producer_capacity_binding_unit_tests_fixture import CapacityBindingUnitTestsFixture


class CapacityBindingUnitTestsMissingBindingRejectsEvenCases(CapacityBindingUnitTestsFixture):
    def test_missing_binding_rejects_even_github_actions_before_output_or_cargo(self) -> None:
        output = self.root / "tmp/evidence"
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}), \
                patch.object(platform, "system", return_value="Darwin"), \
                patch.object(platform, "machine", return_value="arm64"), \
                patch.object(typed_producer, "source", return_value={"head": "unit source"}), \
                patch.object(typed_producer, "_measurement_command") as run:
            with self.assertRaisesRegex(ValueError, "capacity binding input required"):
                typed_producer.produce(self.root, output, _allow_legacy_diagnostic=True)
            run.assert_called_once_with(["just", "runtime-bundle-check"], cwd=self.root,
                                        role="preflight", log_directory=output.parent / f"{output.name}.lifecycle")
            self.assertFalse(output.exists())

    def test_fixed_state_and_reference_shapes_reject_without_recalibration(self) -> None:
        cases: list[tuple[str, object]] = [("baseline_bytes", True), ("baseline_bytes", "2363047936"),
                                         ("baseline_bytes", 1), ("factor", False), ("factor", 3),
                                         ("metric_version", True), ("target", str(self.root / "other"))]
        original = dict(self.saved)
        for field, value in cases:
            self.saved = {**original, field: value}
            self.rebind()
            before = self.state.read_bytes()
            with self.subTest(field=field, value=value), self.assertRaises((ValueError, RuntimeError)):
                self.binding()
            self.assertEqual(self.state.read_bytes(), before)
        self.saved = original
        self.rebind()
        for count in (0, 39, 41):
            self.write_registry(self.references, physical_count=count)
            self.rebind()
            with self.assertRaises(ValueError):
                self.binding()
        self.write_registry(self.references)
        self.rebind()
        self.registry.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "SHA256 differs"):
            self.binding()

    def test_both_arms_use_guard_state_target_profile_and_reference_union(self) -> None:
        additional = self.root / "additional-ref"
        additional.write_bytes(b"additional")
        self.environment["CARGO_CAPACITY_PROTECTED_REFS"] = json.dumps([str(additional), self.references[0]["path"]])
        for arm in ("baseline", "candidate"):
            self.metadata = self.arm_metadata(arm)
            self.invoke(arm)
        self.assertEqual(len(self.commands), 12)
        for index, arm in enumerate(("baseline", "candidate")):
            argv = self.commands[index * 6 + 3]
            self.assertEqual(argv[:2], [sys.executable, str(self.root / "scripts/build/cargo_capacity_guard.py")])
            self.assertEqual(argv[argv.index("--expected-state-sha256") + 1], gate.sha256(self.state))
            self.assertEqual(argv[argv.index("--state") + 1], str(self.state))
            self.assertEqual(argv[argv.index("--retain-profile") + 1], str(self.target / "release"))
            self.assertEqual(argv[-2:], ["--features", arm])
            refs = [argv[index + 1] for index, value in enumerate(argv) if value == "--protected-ref"]
            self.assertEqual(len(refs), 41)
            self.assertIn(str(additional), refs)
            self.assertEqual(argv[argv.index("--target-dir") + 1], str(self.target))
        self.assertTrue(all(env["CARGO_TARGET_DIR"] == str(self.target) for env in self.environments))

    def test_invalid_reference_rows_and_environment_union_reject_before_cargo(self) -> None:
        cases: list[tuple[str, object]] = [("path", "relative"), ("path", str(self.root / "missing")),
                                         ("sha256", "0" * 64), ("sha256", True), ("size", True)]
        for field, value in cases:
            records = [{**self.references[0], field: value}, *self.references[1:]]
            self.write_registry(records)
            self.rebind()
            with self.subTest(field=field), self.assertRaises((ValueError, RuntimeError, OSError)):
                self.binding()
        self.write_registry(self.references)
        self.rebind()
        for value in ("{", "[]", json.dumps([17]), json.dumps([str(self.root / "missing")])):
            self.environment["CARGO_CAPACITY_PROTECTED_REFS"] = value
            with self.subTest(environment=value), self.assertRaises((ValueError, RuntimeError)):
                self.invoke()
            self.assertFalse(self.commands)
