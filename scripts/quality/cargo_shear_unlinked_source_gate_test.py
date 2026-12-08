"""cargo-shear未接続source gateの回帰。"""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import ModuleType


SCRIPT = Path(__file__).with_name("cargo_shear_unlinked_source_gate.py")


def load_gate() -> ModuleType:
    spec = importlib.util.spec_from_file_location("cargo_shear_unlinked_source_gate", SCRIPT)
    if spec is None or spec.loader is None:
        raise AssertionError("gate module could not be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def report(message: str) -> dict[str, object]:
    return {
        "summary": {"errors": 0, "warnings": 1, "fixed": 0},
        "findings": [{
            "code": "shear/unlinked_files",
            "severity": "warning",
            "message": message,
            "help": "delete these files",
            "fixable": False,
        }],
    }


def metadata(*packages: tuple[str, Path]) -> dict[str, object]:
    return {
        "packages": [
            {"name": name, "manifest_path": str(root / "Cargo.toml")}
            for name, root in packages
        ]
    }


class CargoShearUnlinkedSourceGateTest(unittest.TestCase):
    gate: ModuleType

    @classmethod
    def setUpClass(cls) -> None:
        cls.gate = load_gate()

    def test_unlinked_src_test_fails_and_vendor_is_reported_separately(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            crate = root / "crates" / "runtime"
            (crate / "src").mkdir(parents=True)
            (crate / "Cargo.toml").write_text("[package]\nname = \"katana-render-runtime\"\n", encoding="utf-8")
            (crate / "src" / "orphan_tests.rs").write_text("#[test] fn orphan() {}\n", encoding="utf-8")
            vendor = crate / "vendor" / "private-v8" / "src" / "inspector_remote_object.rs"
            vendor.parent.mkdir(parents=True)
            vendor.write_text("// linked through a macro/path boundary\n", encoding="utf-8")
            result = self.gate.evaluate_report(
                root,
                report(
                    "2 unlinked files in `katana-render-runtime`\n"
                    "src/orphan_tests.rs\n"
                    "vendor/private-v8/src/inspector_remote_object.rs"
                ),
                {"katana-render-runtime": crate},
                tool_exit=1,
            )
            self.assertEqual(result["ownedTargetUnlinked"], [{"package": "katana-render-runtime", "path": "src/orphan_tests.rs"}])
            self.assertEqual(result["approvedVendorUnlinked"], [{"package": "katana-render-runtime", "path": "vendor/private-v8/src/inspector_remote_object.rs"}])
            self.assertEqual(result["status"], "fail")
            self.assertEqual(result["toolExit"], 1)

    def test_unknown_vendor_test_file_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            crate = root / "crate"
            crate.mkdir()
            (crate / "Cargo.toml").write_text("[package]\nname = \"katana-render-runtime\"\n", encoding="utf-8")
            orphan = crate / "vendor" / "svg-engine" / "new_test.rs"
            orphan.parent.mkdir(parents=True)
            orphan.write_text("#[test] fn orphan() {}\n", encoding="utf-8")
            with self.assertRaises(self.gate.GateError):
                self.gate.evaluate_report(
                    root,
                    report("1 unlinked file in `katana-render-runtime`\nvendor/svg-engine/new_test.rs"),
                    {"katana-render-runtime": crate},
                )

    def test_linked_report_has_no_unlinked_finding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self.gate.evaluate_report(
                Path(directory).resolve(),
                {"summary": {"errors": 0, "warnings": 0, "fixed": 0}, "findings": []},
                {},
                tool_exit=0,
            )
            self.assertEqual(result["ownedTargetUnlinked"], [])
            self.assertEqual(result["status"], "pass")

    def test_known_diagnostics_are_output_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            result = self.gate.evaluate_report(
                root,
                {
                    "summary": {"errors": 1, "warnings": 0, "fixed": 0},
                    "findings": [{
                        "code": "shear/unused_dependency",
                        "severity": "error",
                        "message": "unused dependency `example`",
                        "file": "Cargo.toml",
                        "location": {"offset": 0, "length": 7},
                        "help": "remove this dependency",
                        "fixable": True,
                    }],
                },
                {},
                tool_exit=1,
            )
            self.assertEqual(result["status"], "pass")
            self.assertEqual(len(result["otherFindings"]), 1)

    def test_unowned_nonvendor_path_fails_instead_of_being_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            crate = root / "crate"
            crate.mkdir()
            (crate / "Cargo.toml").write_text("[package]\nname = \"crate\"\n", encoding="utf-8")
            (crate / "assets").mkdir()
            (crate / "assets" / "orphan.rs").write_text("// unowned target\n", encoding="utf-8")
            result = self.gate.evaluate_report(
                root,
                report("1 unlinked file in `crate`\nassets/orphan.rs"),
                {"crate": crate},
            )
            self.assertEqual(result["outOfScopeUnlinked"], [{"package": "crate", "path": "assets/orphan.rs"}])
            self.assertEqual(result["status"], "fail")

    def test_multiple_packages_are_aggregated_against_their_own_roots(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            first = root / "first"
            second = root / "second"
            for crate, name in ((first, "first"), (second, "second")):
                (crate / "src").mkdir(parents=True)
                (crate / "Cargo.toml").write_text(
                    f"[package]\nname = \"{name}\"\n", encoding="utf-8"
                )
                (crate / "src" / "orphan.rs").write_text("#[test] fn orphan() {}\n", encoding="utf-8")
            result = self.gate.evaluate_report(
                root,
                {
                    "summary": {"errors": 0, "warnings": 2, "fixed": 0},
                    "findings": [
                        {
                            "code": "shear/unlinked_files",
                            "severity": "warning",
                            "message": "1 unlinked file in `first`\nsrc/orphan.rs",
                            "help": "delete this file",
                            "fixable": False,
                        },
                        {
                            "code": "shear/unlinked_files",
                            "severity": "warning",
                            "message": "1 unlinked file in `second`\nsrc/orphan.rs",
                            "help": "delete this file",
                            "fixable": False,
                        },
                    ],
                },
                {"first": first, "second": second},
                tool_exit=1,
            )
            self.assertEqual(
                result["ownedTargetUnlinked"],
                [
                    {"package": "first", "path": "src/orphan.rs"},
                    {"package": "second", "path": "src/orphan.rs"},
                ],
            )
            self.assertEqual(result["status"], "fail")

    def test_unknown_schema_code_count_and_path_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            crate = root / "crate"
            crate.mkdir()
            (crate / "Cargo.toml").write_text("[package]\nname = \"crate\"\n", encoding="utf-8")
            cases = [
                report("1 unlinked file in `fixture`\nsrc/missing.rs"),
                report("2 unlinked files in `fixture`\nsrc/a.rs"),
                report("1 unlinked file in `fixture`\n../outside.rs"),
            ]
            for payload in cases:
                with self.subTest(payload=json.dumps(payload)):
                    with self.assertRaises(self.gate.GateError):
                        self.gate.evaluate_report(root, payload, {"fixture": crate})
            with self.assertRaises(self.gate.GateError):
                self.gate.evaluate_report(root, {"summary": {}, "findings": []}, {})
            with self.assertRaises(self.gate.GateError):
                self.gate.evaluate_report(root, report("0 unlinked files in `fixture`"), {}, tool_exit=2)
            mismatched = report("1 unlinked file in `fixture`\nsrc/missing.rs")
            mismatched["summary"] = {"errors": 0, "warnings": 0, "fixed": 0}
            with self.assertRaises(self.gate.GateError):
                self.gate.evaluate_report(root, mismatched, {})
            with self.assertRaises(self.gate.GateError):
                self.gate.evaluate_report(
                    root,
                    {"summary": {"errors": 0, "warnings": 0, "fixed": 0}, "findings": [{
                        "code": "shear/new_diagnostic",
                        "severity": "warning",
                        "message": "unknown",
                        "fixable": False,
                    }]},
                    {},
                )
            with self.assertRaises(self.gate.GateError):
                self.gate.evaluate_report(
                    root,
                    {"summary": {"errors": 0, "warnings": 0, "fixed": 0}, "findings": [{
                        "code": "shear/unused_dependency",
                        "severity": "info",
                        "message": "unexpected severity",
                        "fixable": False,
                    }]},
                    {},
                )

    def test_two_packages_resolve_paths_against_their_own_crate_roots(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            first = root / "first"
            second = root / "second"
            for crate, name in ((first, "first"), (second, "second")):
                (crate / "tests").mkdir(parents=True)
                (crate / "Cargo.toml").write_text(
                    f"[package]\nname = \"{name}\"\n", encoding="utf-8"
                )
                (crate / "tests" / "orphan.rs").write_text("#[test] fn orphan() {}\n", encoding="utf-8")
            packages = {"first": first, "second": second}
            resolved = self.gate._package_roots(root, metadata(("first", first), ("second", second)))
            self.assertEqual(resolved, packages)
            for name in packages:
                result = self.gate.evaluate_report(
                    root,
                    report(f"1 unlinked file in `{name}`\ntests/orphan.rs"),
                    packages,
                )
                self.assertEqual(result["ownedTargetUnlinked"], [{"package": name, "path": "tests/orphan.rs"}])


if __name__ == "__main__":
    unittest.main()
