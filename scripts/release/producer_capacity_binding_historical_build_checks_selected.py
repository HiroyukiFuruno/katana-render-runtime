from __future__ import annotations

import copy
import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch
from collections.abc import Sequence
import produce_html_performance_evidence as typed_producer
import html_performance_reference as reference
import html_performance_source_materialization as source_materialization
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_capacity_binding_unit_tests_fixture import CapacityBindingUnitTestsFixture


class CapacityBindingUnitTestsHistoricalBuildChecksSelectedCases(CapacityBindingUnitTestsFixture):
    def test_historical_build_checks_selected_and_current_locks_before_metadata(self) -> None:
        history = self.root / "tmp/reference"
        records: gate.SourceRecords = {}
        for relative in (gate.HARNESS_ROOT + "Cargo.toml", gate.HARNESS_ROOT + "Cargo.lock",
                         gate.HARNESS_ROOT + "src/main.rs", "Cargo.toml",
                         "crates/katana-render-runtime/Cargo.toml"):
            path = history / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((self.root / relative).read_bytes())
            if relative.endswith("Cargo.lock"):
                path.write_bytes(path.read_bytes() + b"\n# historical\n")
            records[relative] = (gate.sha256(path), path.stat().st_size)
        old = (history / gate.HARNESS_ROOT / "Cargo.lock").read_bytes()
        selection = reference.ActiveReference("selected", "a" * 40, "b" * 64, "c" * 64,
                                              {"lockSha256": gate.sha256(history / gate.HARNESS_ROOT / "Cargo.lock")})
        def query(root: Path, args: Sequence[str], input_bytes: bytes | None, text: bool) -> str:
            self.assertEqual((root, tuple(args), input_bytes, text),
                             (self.root, ("show", selection.source_head + ":" + gate.HARNESS_ROOT + "Cargo.lock"), None, True))
            return old.decode()
        with patch.dict(os.environ, self.environment, clear=True), \
             patch.object(shutil, "which", return_value=str(self.cargo)), \
             patch_evidence(gate, "LOCK_SHA", self.lock_sha), \
             patch.object(source_materialization, "verify_selected_source", return_value=records), \
             patch.object(typed_producer, "_measurement_command", side_effect=RuntimeError("metadata reached")) as command:
            def build(selected: reference.ActiveReference) -> None:
                typed_producer.guarded_arm_build(self.root, history / gate.HARNESS_ROOT, "candidate", self.binding(),
                    self.source_records, self.root / "tmp/builds/baseline", historical_source=(history, selected), git_query=query)
            with self.assertRaisesRegex(RuntimeError, "metadata reached"):
                build(selection)
            command.reset_mock()
            with self.assertRaisesRegex(ValueError, "historical lock pin differs"):
                build(selection._replace(build_pins={"lockSha256": "0" * 64}))
            command.assert_not_called()
            (history / gate.HARNESS_ROOT / "Cargo.lock").write_bytes(old + b"tampered")
            records[gate.HARNESS_ROOT + "Cargo.lock"] = (gate.sha256(history / gate.HARNESS_ROOT / "Cargo.lock"), len(old) + 8)
            with self.assertRaisesRegex(ValueError, "common lock pin differs"):
                build(selection)
            command.assert_not_called()
            (self.harness / "Cargo.lock").write_bytes(old)
            with self.assertRaisesRegex(ValueError, "common lock pin differs"):
                typed_producer.guarded_arm_build(self.root, self.harness, "candidate", self.binding(),
                    self.source_records, self.root / "tmp/builds/current")
            command.assert_not_called()

    def test_selected_configuration_and_environment_drift_reject_before_guard(self) -> None:
        selected = self.harness / ".cargo/config.toml"
        selected.parent.mkdir()
        for content in ('[build]\ntarget="other"', 'include="other.toml"', '[unstable]\nx=true'):
            selected.write_text(content)
            with self.subTest(content=content), self.assertRaises(RuntimeError):
                self.invoke()
            self.assertFalse(self.commands)
        selected.write_text("[build]\n")
        with self.assertRaises((ValueError, RuntimeError)):
            self.invoke(mutation=lambda: selected.write_text('[build]\ntarget="changed"'))
        self.assertEqual(len(self.commands), 1)
        self.commands.clear()
        selected.write_text("[build]\n")
        for name, value in (("CARGO_BUILD_TARGET", "other"), ("CARGO_CAPACITY_FACTOR", "3")):
            self.environment[name] = value
            with self.subTest(environment=name), self.assertRaises((ValueError, RuntimeError)):
                self.invoke()
            self.assertFalse(self.commands)
            self.environment.pop(name)

    def test_guard_failure_and_registry_change_propagate_before_next_stage(self) -> None:
        with self.assertRaises(subprocess.CalledProcessError) as rejected:
            self.invoke(guard_exit=2)
        self.assertEqual(rejected.exception.returncode, 2)
        self.assertEqual(len(self.commands), 4)
        self.commands.clear()
        with self.assertRaisesRegex(ValueError, "SHA256 differs"):
            self.invoke(mutation=lambda: self.registry.write_bytes(b"changed registry"))
        self.assertEqual(len(self.commands), 3)

    def test_canonical_build_admission_retains_pins_and_stops_cargo_when_rejected(self) -> None:
        canonical = self.root / "tmp/.cargo-capacity-guard-v2.json"
        canonical.parent.mkdir(exist_ok=True)
        canonical.write_bytes(self.state.read_bytes())
        self.state = canonical
        self.rebind()
        with self.assertRaises(subprocess.CalledProcessError) as rejected:
            self.invoke(admission_exit=1)
        self.assertEqual(rejected.exception.returncode, 1)
        self.assertEqual(len(self.commands), 4)
        rejected_admission = self.commands.pop()
        self.assertFalse((self.root / "tmp/builds/baseline").exists())
        self.commands.clear()
        self.invoke()
        admission, build = self.commands[3:5]
        expected = build[:build.index("--")]
        expected[expected.index("--target-dir")] = "--target"
        self.assertEqual(admission, [*expected, "--require-capacity"])
        self.assertEqual(admission, rejected_admission)

    def test_resolved_metadata_rejects_wrong_arm_origin_version_targets_and_shapes(self) -> None:
        for arm in ("baseline", "candidate"):
            good = self.arm_metadata(arm)
            self.expected(arm)
            cases: list[tuple[tuple[str | int, ...], object]] = [
                (("version",), True), (("version",), "1"), (("workspace_members",), []),
                (("resolve", "root"), "other"), (("resolve", "nodes", 0, "features"), ["other"]),
                (("resolve", "nodes", 0, "deps", 0, "name"), "candidate" if arm == "baseline" else "baseline"),
                (("resolve", "nodes", 0, "deps", 0, "pkg"), "unknown"),
                (("packages", 0, "version"), "0.2.0"), (("packages", 0, "source"), "git+other"),
                (("packages", 1, "version"), "9.0.0"), (("packages", 1, "source"), "git+other"),
                (("packages", 1, "manifest_path"), str(self.root / "Cargo.toml")),
                (("packages", 1, "targets", 0, "kind"), ["bin"]),
                (("packages", 1, "targets", 0, "src_path"), str(self.harness / "src/main.rs")),
                (("resolve", "nodes", 1, "features"), [False]),
            ]
            for keys, replacement in cases:
                changed = copy.deepcopy(good)
                current: object = changed
                for key in keys[:-1]:
                    current = (gate._array(current, "unit path")[key] if isinstance(key, int)
                               else gate._object(current, "unit path")[key])
                key = keys[-1]
                if isinstance(key, int):
                    gate._array(current, "unit path")[key] = replacement
                else:
                    gate._object(current, "unit path")[key] = replacement
                with self.subTest(arm=arm, keys=keys), patch_evidence(gate, "LOCK_SHA", self.lock_sha), self.assertRaises((ValueError, KeyError)):
                    typed_producer.expected_build(self.root, self.harness, arm, changed, self.environment)
