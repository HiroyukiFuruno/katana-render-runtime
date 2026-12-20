from __future__ import annotations
import json
import os

from pathlib import Path
from unittest.mock import patch
import native_cli_build_bindings as bindings
import cargo_capacity_guard_native_cli_observation as guard
import produce_native_cli_build_receipt as producer
from native_build_cases_fixture import AdmissionFixture


class Inputs(AdmissionFixture):
    def test_build_admission_binds_proxy_and_exact_build_flags(self) -> None:
        environment = {"PATH": os.environ["PATH"]}
        with patch.object(guard, "validate_request", return_value=None) as validate:
            producer.validate_build_admission(self.root, environment)
        validate.assert_called_once_with(
            self.root,
            [str(self.rtk), "proxy", "cargo", *guard.BUILD_FLAGS],
            environment,
        )

    def test_control_is_loaded_from_the_repository_inventory(self) -> None:
        manifest_path = Path(bindings.__file__).with_name("native-cli-managed-control-inputs.json")
        manifest = json.loads(manifest_path.read_text())
        self.assertEqual(manifest["schema"], "krr-native-cli-managed-control-inputs-v1")
        self.assertEqual(bindings.CONTROL, tuple(manifest["control"]))
        self.assertEqual(len(bindings.CONTROL), 27)
        self.assertIn(str(manifest_path.relative_to(Path(__file__).parents[2])), bindings.CONTROL)

    def test_control_manifest_rejects_noncanonical_inventory(self) -> None:
        manifest_path = Path(bindings.__file__).with_name("native-cli-managed-control-inputs.json")
        valid = json.loads(manifest_path.read_text())
        cases = {
            "unknown": {**valid, "unexpected": True},
            "schema": {**valid, "schema": "other"},
            "empty": {**valid, "control": []},
            "duplicate": {**valid, "control": [*valid["control"][:-1], valid["control"][0]]},
            "absolute": {**valid, "control": ["/tmp/escape", *valid["control"][1:]]},
            "traversal": {**valid, "control": ["scripts/../escape", *valid["control"][1:]]},
            "windows drive": {**valid, "control": ["C:/escape", *valid["control"][1:]]},
            "backslash": {**valid, "control": ["scripts\\escape", *valid["control"][1:]]},
            "missing self": {**valid, "control": [
                *(name for name in valid["control"] if name != bindings.CONTROL_MANIFEST_NAME),
                "scripts/mermaid/other.json",
            ]},
        }
        for name, value in cases.items():
            with self.subTest(case=name), self.assertRaises(RuntimeError):
                bindings.parse_control_manifest(value)

    def test_independently_admitted_current_bytes(self) -> None:
        bindings.admit_source(self.expected, self.records)
        self.source.write_text("fn main() { panic!(); }\n")
        with self.assertRaisesRegex(RuntimeError, "independent expected source differs"):
            bindings.admit_source(self.expected, [guard.file_record(self.source)])

    def test_missing_and_additional_current_source_are_rejected(self) -> None:
        added = self.root / "added.rs"
        added.write_text("new source\n")
        for records in ([], [*self.records, guard.file_record(added)]):
            with self.subTest(records=len(records)), self.assertRaises(RuntimeError):
                bindings.admit_source(self.expected, records)

    def test_manifest_extra_key_and_forged_digest_are_rejected(self) -> None:
        for key, value in (("extra", True), ("digest", "0" * 64)):
            expected = {**self.expected, key: value}
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                bindings.admit_source(expected, self.records)

    def test_fixed_capacity_registry_preserves_role_order_and_identity(self) -> None:
        registry, refs, other = self._capacity_registry()
        result = bindings.capacity_admission(self.root, registry)
        self.assertEqual(result["refs"], refs)
        self.assertEqual(result["environmentValue"], json.dumps([str(self.source), str(other)], separators=(",", ":")))
        other.write_text("changed protected bytes")
        with self.assertRaisesRegex(RuntimeError, "pinned file changed"):
            bindings.capacity_admission(self.root, registry)

    def test_capacity_admission_cli_reuses_full_physical_identity_checks(self) -> None:
        registry, _refs, _other = self._capacity_registry()
        success = self._run_capacity_cli(registry)
        self.assertEqual(success.returncode, 0, success.stderr)
        self.assertEqual(json.loads(success.stdout), bindings.capacity_admission(self.root, registry))
        invalid_rows = []
        masked = json.loads(registry.read_text())
        masked["refs"][0]["mode"] &= 0o7777
        invalid_rows.append(("masked-mode", masked))
        wrong_size = json.loads(registry.read_text())
        wrong_size["refs"][0]["size"] += 1
        invalid_rows.append(("size-mismatch", wrong_size))
        renamed_size = json.loads(registry.read_text())
        renamed_size["refs"][0]["bytes"] = renamed_size["refs"][0].pop("size")
        invalid_rows.append(("renamed-size", renamed_size))
        for name, value in invalid_rows:
            path = self.root / "tmp" / f"{name}.json"
            path.write_text(json.dumps(value))
            with self.subTest(case=name):
                self.assertNotEqual(self._run_capacity_cli(path).returncode, 0)

    def test_source_manifest_symlink_is_not_admitted(self) -> None:
        alias = self.root / "alias"
        alias.symlink_to(self.source)
        with self.assertRaises(RuntimeError):
            guard.file_record(alias)

    def test_shell_metacharacter_cargo_path_is_rejected_before_any_query(self) -> None:
        attempt = self.root / "tmp" / ("b" * 64)
        attempt.mkdir(parents=True)
        source = self.root / "tmp/expected.json"
        registry = self.root / "tmp/registry.json"
        source.write_text(json.dumps(self.expected))
        registry.write_text("{}")
        with self.assertRaisesRegex(RuntimeError, "unsupported Just shell quoting"):
            bindings.construct_bindings(self.root, attempt, source, "0" * 64, registry,
                "0" * 64, self.root / "tool;unexpected/cargo", self.root / "rustc")

    def test_independent_source_and_registry_hash_must_match_before_tool_selection(self) -> None:
        attempt = self.root / "tmp" / ("a" * 64)
        attempt.mkdir(parents=True)
        source = self.root / "tmp/expected.json"
        source.write_text(json.dumps(self.expected))
        registry = self.root / "tmp/registry.json"
        registry.write_text("{}")
        source_sha = guard.file_record(source)["sha256"]
        self.assertIsInstance(source_sha, str)
        with self.assertRaisesRegex(RuntimeError, "independent source pin differs"):
            bindings.construct_bindings(self.root, attempt, source, "0" * 64, registry,
                                        "0" * 64, self.root / "cargo", self.root / "rustc")
        with self.assertRaisesRegex(RuntimeError, "protected registry SHA differs"):
            bindings.construct_bindings(self.root, attempt, source, str(source_sha), registry,
                                        "0" * 64, self.root / "cargo", self.root / "rustc")
