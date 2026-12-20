from __future__ import annotations

import runtime_script_tool_fingerprint_inputs as inputs
from fingerprint_cases_fixture import ToolFingerprintFixture


class SourceCases(ToolFingerprintFixture):
    def test_inventory_changes_for_transitive_package_addition_and_bytes(self) -> None:
        first = self.collect()
        self.assertTrue(first["inputsCollected"])
        self.assertFalse(first["cacheable"])
        self.write("node_modules/zod/nested/module.js", b"first")
        second = self.collect()
        self.write("node_modules/zod/nested/module.js", b"second")
        third = self.collect()
        self.assertNotEqual(first["inventorySha256"], second["inventorySha256"])
        self.assertNotEqual(second["inventorySha256"], third["inventorySha256"])

    def test_unreviewed_test_source_change_is_rejected(self) -> None:
        self.write(inputs.SOURCE_FILES[0], b"new dependency")
        self.assertEqual(self.collect()["missReason"], "reviewed_source_changed")

    def test_unreviewed_fixture_change_is_rejected(self) -> None:
        self.write("scripts/runtime-bundles/tool-fingerprint-fixture.ts", b"new dependency")
        with self.assertRaisesRegex(ValueError, "reviewed_source_changed"):
            inputs.reviewed_source_records(self.root)
        self.assertEqual(self.collect()["missReason"], "reviewed_source_changed")
