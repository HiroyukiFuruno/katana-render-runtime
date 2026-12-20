from __future__ import annotations

import unittest
from pathlib import Path
from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate


class BaselineArmContractTest(unittest.TestCase):
    def test_fresh_reference_plans_every_source_pin_before_worker(self) -> None:
        pins: list[JsonObject] = [{"path": f"/fresh/{index}", "sha256": str(index) * 64}
                                  for index in range(4)]
        contract: JsonObject = {"role": "fresh-history-source-record", "armId": "fresh-history-source-record",
                                "recordId": "record", "referenceKind": "fresh-history-source",
                                "publishedSdk": False, "originalArm": "candidate", "sourceRefs": pins}
        expected: JsonObject = {"referenceParent": contract, "fixture_sha256": "f" * 64,
            "arms": {"fresh-history-source-record": {"binary_sha256": "a" * 64,
                        "build_artifact_ref": {"path": "/baseline/proof", "sha256": "b" * 64}},
                     "candidate": {"binary_sha256": "c" * 64,
                        "build_artifact_ref": {"path": "/candidate/proof", "sha256": "d" * 64}}}}
        binaries: dict[str, JsonObject] = {"baseline": {"path": "/baseline/bin", "sha256": "a" * 64},
                                            "candidate": {"path": "/candidate/bin", "sha256": "c" * 64}}
        planned = gate.planned_execution_inputs(Path("/repo"), expected, binaries)
        for pin in pins:
            self.assertIn(pin, planned)
        contract["sourceRefs"] = pins[:-1]
        with self.assertRaisesRegex(ValueError, "source ref inventory differs"):
            gate.planned_execution_inputs(Path("/repo"), expected, binaries)

    def test_fresh_reference_keeps_distinct_role_and_no_legacy_exception(self) -> None:
        expected: JsonObject = {"referenceParent": {"role": "fresh-history-source-record",
                                "armId": "fresh-history-source-record", "recordId": "record",
                                "referenceKind": "fresh-history-source", "publishedSdk": False,
                                "originalArm": "candidate"},
                                "catalogCondition": {"condition_id": "navigation/all-toc-links/620x900@1",
                                                     "operation_kind": "navigation-all-pointer-clicks"}}
        self.assertEqual(gate.baseline_arm_id(expected), "fresh-history-source-record")
        self.assertIsNone(gate.non_comparable_baseline_fragment(expected))

    def test_execution_binary_role_rejects_same_hash_at_another_path(self) -> None:
        proof: JsonObject = {"path": "/old/binary", "sha256": "a" * 64}
        row: JsonObject = {"executable": "/old/binary", "executable_sha256": "a" * 64}
        gate.require_execution_binary_role(row, proof)
        row["executable"] = "/new/binary"
        with self.assertRaisesRegex(ValueError, "execution binary differs"):
            gate.require_execution_binary_role(row, proof)

    def test_default_keeps_legacy_public_sdk_arm(self) -> None:
        self.assertEqual(gate.baseline_arm_id({}), "baseline-0.4.23")

    def test_reference_parent_arm_requires_non_sdk_identity(self) -> None:
        expected = {"referenceParent": {
            "role": "reference-parent-371274ed",
            "armId": "reference-parent-371274ed",
            "referenceKind": "correct-parent-source",
            "publishedSdk": False,
        }}
        self.assertEqual(gate.baseline_arm_id(expected), "reference-parent-371274ed")
        expected["referenceParent"]["publishedSdk"] = True
        with self.assertRaisesRegex(ValueError, "identity differs"):
            gate.baseline_arm_id(expected)

    def test_history_reference_never_inherits_legacy_fragment_exception(self) -> None:
        contract: JsonObject = {"role": "reference-history-first", "armId": "reference-history-first",
                                "recordId": "first", "referenceKind": "accepted-history-candidate",
                                "publishedSdk": False, "originalArm": "candidate"}
        expected: JsonObject = {"referenceParent": contract, "catalogCondition": {
            "condition_id": "navigation/all-toc-links/620x900@1",
            "operation_kind": "navigation-all-pointer-clicks"}}
        self.assertEqual(gate.baseline_arm_id(expected), "reference-history-first")
        self.assertIsNone(gate.non_comparable_baseline_fragment(expected))
        for field, value in (("recordId", "other"), ("originalArm", "baseline"), ("publishedSdk", True)):
            with self.subTest(field=field):
                changed = dict(contract)
                changed[field] = value
                with self.assertRaises(ValueError):
                    gate.baseline_arm_id({"referenceParent": changed})
