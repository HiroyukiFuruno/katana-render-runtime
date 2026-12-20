from __future__ import annotations

import json
import subprocess
from unittest.mock import patch

import runtime_script_tool_fingerprint_inputs as inputs
from fingerprint_cases_fixture import ToolFingerprintFixture


class EnvironmentCases(ToolFingerprintFixture):
    def test_configuration_and_unknown_runtime_override_are_rejected(self) -> None:
        config = self.write("bunfig.toml", b"preload = []")
        self.assertEqual(self.collect()["missReason"], "configuration_or_preload_not_admitted")
        config.unlink()
        self.environment["BUN_UNRECOGNIZED"] = "1"
        self.assertEqual(self.collect()["missReason"], "unsupported_override")

    def test_xdg_config_and_mode_specific_env_are_rejected(self) -> None:
        xdg = self.root / "xdg"
        xdg.mkdir()
        self.environment["XDG_CONFIG_HOME"] = str(xdg)
        config = xdg / ".bunfig.toml"
        config.write_text("preload = []")
        self.assertEqual(self.collect()["missReason"], "configuration_or_preload_not_admitted")
        config.unlink()
        for mode in ("test", "development", "production"):
            self.environment["NODE_ENV"] = mode
            for suffix in ("", ".local"):
                with self.subTest(mode=mode, suffix=suffix):
                    path = self.write(f".env.{mode}{suffix}", b"fixture")
                    self.assertEqual(self.collect()["missReason"], "configuration_or_preload_not_admitted")
                    path.unlink()

    def test_bun_executable_change_changes_inventory(self) -> None:
        first = self.collect()
        self.assertTrue(first["inputsCollected"])
        self.write("tools/bun", b"different executable")
        second = self.collect()
        self.assertNotEqual(first["inventorySha256"], second["inventorySha256"])

    def test_unknown_node_mode_is_rejected(self) -> None:
        self.environment["NODE_ENV"] = "custom"
        self.assertEqual(self.collect()["missReason"], "unsupported_node_env_mode")

    def test_dynamic_loader_overrides_fail_closed_without_exposing_values(self) -> None:
        for name in ("LD_PRELOAD", "LD_AUDIT", "LD_LIBRARY_PATH", "DYLD_INSERT_LIBRARIES", "DYLD_CUSTOM"):
            with self.subTest(name=name):
                self.environment[name] = "private-fixture"
                report = self.collect()
                self.assertEqual(report["missReason"], "unsupported_loader_override")
                self.assertFalse(report["cacheable"])
                self.assertNotIn("private-fixture", json.dumps(report))
                del self.environment[name]

    def test_symlink_and_outside_resolver_are_rejected(self) -> None:
        link = self.root / "node_modules/zod/link.js"
        link.symlink_to(self.root / "package.json")
        self.assertEqual(self.collect()["missReason"], "package_symlink_not_admitted")
        link.unlink()
        self.resolved["zod"] = str(self.root / "package.json")
        self.assertEqual(self.collect()["missReason"], "resolver_outside_installed_packages")

    def test_resolver_drift_is_rejected(self) -> None:
        first = subprocess.CompletedProcess([], 0, json.dumps(self.resolved).encode(), b"")
        changed = {**self.resolved, "moon": "different"}
        second = subprocess.CompletedProcess([], 0, json.dumps(changed).encode(), b"")
        with patch.object(subprocess, "run", side_effect=[first, second]):
            result = inputs.collect(self.root, self.environment)
        self.assertEqual(result["missReason"], "resolver_changed_during_inventory")
