from __future__ import annotations

import shutil
import tempfile
from unittest.mock import patch

import runtime_script_fingerprint_quality as inputs
from fingerprint_cases_fixture import ToolFingerprintFixture


class QualityCases(ToolFingerprintFixture):
    def test_quality_inputs_bind_package_bytes_and_environment_without_disclosure(self) -> None:
        for name in (
            "@swc/core/index.js", "@swc/types/index.js", "@swc/counter/index.js",
            "@swc/core-test/native.node", "typescript/index.js",
            "@typescript/typescript-test/compiler",
        ):
            self.write(f"node_modules/{name}", b"original")
        environment = {"HOME": str(self.home), "PATH": "/bin", "QUALITY_SECRET": "private-value"}
        with (patch.object(inputs, "_quality_git", return_value="git-identity"),
              patch.object(inputs, "_quality_python", return_value="python-identity"),
              patch.object(tempfile, "gettempdir", return_value=str(self.home))):
            before = inputs.collect_quality_inputs(self.root, environment)
            self.assertNotIn("private-value", before)
            for name in ("WORKSPACE_RUST_CLEANUP_SCOPE", "CODEX_TOOL_CALL_ID"):
                for scope in ("run-one", "run-two"):
                    with self.subTest(metadata=name, scope=scope):
                        self.assertEqual(before, inputs.collect_quality_inputs(
                            self.root, {**environment, name: scope}))
            for change in ({"WORKSPACE_RUST_CLEANUP_SCOPE_OTHER": "run-one"},
                           {"CODEX_TOOL_CALL_ID_OTHER": "run-one"},
                           {"CARGO_CAPACITY_PROTECTED_REFS": "protected"}):
                with self.subTest(changed_key=next(iter(change))):
                    self.assertNotEqual(before, inputs.collect_quality_inputs(self.root, {**environment, **change}))
            changed_env = inputs.collect_quality_inputs(self.root, {**environment, "QUALITY_SECRET": "other"})
            self.assertNotEqual(before, changed_env)
            self.write("node_modules/@swc/core-test/native.node", b"changed")
            self.assertNotEqual(before, inputs.collect_quality_inputs(self.root, environment))
            self.write("bunfig.toml", b"preload = []")
            with self.assertRaisesRegex(ValueError, "configuration_or_preload_not_admitted"):
                inputs.collect_quality_inputs(self.root, environment)

    def test_quality_inputs_reject_missing_native_package(self) -> None:
        with self.assertRaises((OSError, ValueError)):
            inputs._quality_packages(self.root)

    def test_quality_ruff_rejects_external_config_in_temp_and_xdg(self) -> None:
        environment = {"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.home)}
        with patch.object(tempfile, "gettempdir", return_value=str(self.home)):
            inputs._quality_ruff_absence(self.root, self.home, environment)
            for relative in ("ruff.toml", "ruff/pyproject.toml"):
                config = self.home / relative
                config.parent.mkdir(parents=True, exist_ok=True)
                config.write_text("secret fixture", encoding="utf8")
                with self.assertRaisesRegex(ValueError, "quality_external_ruff_config_not_admitted"):
                    inputs._quality_ruff_absence(self.root, self.home, environment)
                config.unlink()

    def test_quality_python_binds_path_selected_executable(self) -> None:
        binary = self.write("python3", b"first")
        with patch.object(shutil, "which", return_value=str(binary)):
            before = inputs._quality_python({"PATH": str(self.root)})
            binary.write_bytes(b"second")
            self.assertNotEqual(before, inputs._quality_python({"PATH": str(self.root)}))
