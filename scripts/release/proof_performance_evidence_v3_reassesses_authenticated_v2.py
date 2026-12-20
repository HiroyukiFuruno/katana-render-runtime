from __future__ import annotations

import copy
import sys
from unittest.mock import Mock
from unittest.mock import patch
import html_performance_memory_evidence as memory_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from proof_retention_reader_module import RetentionReaderModule
from performance_gate_fixture import gate


class PerformanceEvidenceTestV3ReassessesAuthenticatedV2Cases(PerformanceEvidenceTestFixture):
    def test_v3_reassesses_authenticated_v2_without_changing_original(self) -> None:
        from html_performance_memory_policy import LEGACY_POLICY_VERSION, PREVIOUS_POLICY_VERSION

        retained = [100.0] * 5 + [110.0] * 20
        expected, _ = self.memory_policy_fixture(retained)
        saved = memory_evidence.evaluate_paired(
            self.report_paths[0], expected, retained, policy_version=LEGACY_POLICY_VERSION,
        )
        self.assertFalse(saved["policyPass"])
        original = copy.deepcopy(saved)
        reader = RetentionReaderModule("html_performance_retention_evidence")
        reader.read_retained_rss = Mock(return_value=retained)
        with patch.dict(sys.modules, {"html_performance_retention_evidence": reader}):
            with self.assertRaisesRegex(ValueError, "paired time/memory regression"):
                gate._require_v2_memory_policy(gate.Bundle(self.bundle), expected,
                    {"memoryPolicy": saved}, self.report_paths[0], non_comparable=False)
            self.assertTrue(gate._require_v2_memory_policy(
                gate.Bundle(self.bundle), expected, {"memoryPolicy": saved}, self.report_paths[0],
                non_comparable=False, policy_version=PREVIOUS_POLICY_VERSION,
            ))
            for version in ("", "unknown"):
                with self.subTest(version=version), self.assertRaisesRegex(ValueError, "unsupported memory policy version"):
                    gate._require_v2_memory_policy(
                        gate.Bundle(self.bundle), expected, {"memoryPolicy": saved}, self.report_paths[0],
                        non_comparable=False, policy_version=version,
                    )
            tampered = {**saved, "policyPass": True}
            with self.assertRaisesRegex(ValueError, "saved memory policy differs"):
                gate._require_v2_memory_policy(
                    gate.Bundle(self.bundle), expected, {"memoryPolicy": tampered}, self.report_paths[0],
                    non_comparable=False, policy_version=PREVIOUS_POLICY_VERSION,
                )
        self.assertEqual(saved, original)

    def test_v2_noncomparable_retains_v1_failure_and_requires_retention(self) -> None:
        _, expected, _, _, failure = self._noncomparable_baseline_fixture("memory-v2")
        identity = gate._object(expected["catalogCondition"], "catalog")
        evidence = gate._object(expected["operationEvidenceRef"], "operation evidence")
        expected["memoryRetentionRef"] = {"path": "/retention", "sha256": "a" * 64}
        paths = [path for path in self.report_paths[0] if path.name.startswith("candidate-")]
        for path in paths:
            report = gate.read_json(path)
            report.update(condition_id=identity["condition_id"], case_id=identity["case_id"],
                          state=identity["state"], operation_kind=identity["operation_kind"],
                          operation_evidence_ref=evidence, catalog_condition=identity)
            for sample in gate._objects(report["samples"], "samples"):
                sample["catalog_condition"] = {
                    "profile": "catalog-plan84", "condition_id": identity["condition_id"],
                    "case_id": identity["case_id"], "state": identity["state"],
                    "operation_kind": identity["operation_kind"],
                    "operation_evidence_sha256": evidence["sha256"],
                }
            def apply_report(value: JsonObject, report: JsonObject = report) -> None:
                value.update(report)

            self.mutate_report(path, apply_report)
        expected["reportPins"] = gate.read_json(self.expected_paths[0])["reportPins"]
        baseline_failure = copy.deepcopy(failure)
        for retained, accepted in (([100.0] * 25, True),
                                   ([100.0 + index for index in range(25)], False)):
            policy = memory_evidence.evaluate_candidate_only(paths, expected, retained)
            self.assertFalse(policy["policyPass"])
            reader = RetentionReaderModule("html_performance_retention_evidence")
            reader.read_retained_rss = Mock(return_value=retained)
            with patch.dict(sys.modules, {"html_performance_retention_evidence": reader}):
                if accepted:
                    self.assertTrue(gate._require_v2_memory_policy(
                        gate.Bundle(self.bundle), expected, {"memoryPolicy": policy}, paths,
                        non_comparable=True,
                    ))
                else:
                    with self.assertRaisesRegex(ValueError, "candidate retained memory regression"):
                        gate._require_v2_memory_policy(
                            gate.Bundle(self.bundle), expected, {"memoryPolicy": policy}, paths,
                            non_comparable=True,
                        )
        self.assertEqual(failure, baseline_failure)

    def test_measurement_sample_checks_each_frame_and_candidate_operation(self) -> None:
        expected = gate.read_json(self.expected_paths[0])
        plan = gate.read_json(self.bundle / "common/plan.json")
        path = next(path for path in self.report_paths[0] if path.name == "candidate-0.json")
        report = gate.read_json(path)
        sample = gate._objects(report["samples"], "samples")[0]
        gate.validate_measurement_sample(sample, expected, plan, candidate=True)
        invalid_frame = copy.deepcopy(sample)
        phases = gate._object(invalid_frame["phases"], "phases")
        cold = gate._object(phases["cold_open"], "cold")
        gate._object(cold["frame"], "frame")["pixel_bytes"] = 0
        with self.assertRaisesRegex(ValueError, "actual rendered viewport differs"):
            gate.validate_measurement_sample(invalid_frame, expected, plan, candidate=True)
        invalid_operation = copy.deepcopy(sample)
        operation = gate._object(gate._object(invalid_operation["phases"], "phases")
                                 ["post_operation"], "operation")
        operation["visual_change_observed"] = False
        with self.assertRaisesRegex(ValueError, "operation did not produce a changed frame"):
            gate.validate_measurement_sample(invalid_operation, expected, plan, candidate=True)
        gate.validate_measurement_sample(invalid_operation, expected, plan, candidate=False)

    def test_measurement_sample_rejects_changed_catalog_dispatch(self) -> None:
        _, expected, _, _, _ = self._noncomparable_baseline_fixture("sample-dispatch")
        path = next(path for path in self.report_paths[0] if path.name == "candidate-0.json")
        sample = gate._objects(gate.read_json(path)["samples"], "samples")[0]
        catalog = gate._object(expected["catalogCondition"], "catalog")
        reference = gate._object(expected["operationEvidenceRef"], "operation evidence")
        operation = gate._object(gate._object(sample["phases"], "phases")
                                 ["post_operation"], "operation")
        operation["catalog_operation"] = {
            "condition_id": catalog["condition_id"], "case_id": catalog["case_id"],
            "state": catalog["state"], "operation_kind": catalog["operation_kind"],
            "operation_evidence_sha256": reference["sha256"],
            "dispatched_inputs": ["pointer_down"],
        }
        plan: JsonObject = {"operationStream": [{"kind": "pointer_down"}]}
        gate.validate_measurement_sample(sample, expected, plan, candidate=True)
        gate._object(operation["catalog_operation"], "catalog operation")["dispatched_inputs"] = []
        with self.assertRaisesRegex(ValueError, "catalog dispatched inputs differ"):
            gate.validate_measurement_sample(sample, expected, plan, candidate=True)
