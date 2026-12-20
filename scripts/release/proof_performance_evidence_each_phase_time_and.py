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


class PerformanceEvidenceTestEachPhaseTimeAndCases(PerformanceEvidenceTestFixture):
    def test_each_phase_time_and_rss_regression_fails_after_correct_reaggregation(self) -> None:
        for phase in gate.PHASES:
            for metric, baseline in (("elapsed_ms", 10), ("peak_rss_bytes", 100)):
                with self.subTest(phase=phase, metric=metric):
                    candidates = [p for p in self.report_paths[0] if p.name.startswith("candidate")]
                    for path in candidates:
                        self.change_candidate_metric(path, phase, metric, baseline + 1)
                    self.reaggregate(0)
                    with self.assertRaisesRegex(ValueError, "paired time/RSS regression"):
                        gate._verify_legacy_diagnostic(self.bundle, self.root)
                    for path in candidates:
                        self.change_candidate_metric(path, phase, metric, baseline)
                    self.reaggregate(0)

    def test_saved_v2_and_v3_reauthenticate_and_reject_tampering(self) -> None:
        retention = [100.0] * 25
        for version in ("html-memory-v2", "html-memory-v3"):
            with self.subTest(version=version):
                expected, result = self.memory_policy_fixture(retention, version=version)
                policy = gate._object(result["memoryPolicy"], "memory")
                self.assertEqual(policy["version"], version)
                self.assertTrue(self.assert_memory_policy(expected, result, retention))
                changed = copy.deepcopy(result)
                gate._object(changed["memoryPolicy"], "memory")["policyPass"] = False
                with self.assertRaisesRegex(ValueError, "saved memory policy differs"):
                    self.assert_memory_policy(expected, changed, retention)

    def test_v2_reauthenticates_small_peak_despite_v1_rss_failure(self) -> None:
        for path in self.report_paths[0]:
            if path.name.startswith("candidate-"):
                self.change_candidate_metric(path, "cold_open", "peak_rss_bytes", 101)
        expected, result = self.memory_policy_fixture([100.0] * 25)
        policy = gate._object(result["memoryPolicy"], "memory")
        self.assertFalse(gate._object(policy["v1Policy"], "v1")["policyPass"])
        self.assertTrue(self.assert_memory_policy(expected, result, [100.0] * 25))
        self.assertFalse(gate._require_v2_memory_policy(
            gate.Bundle(self.bundle), expected, {}, self.report_paths[0], non_comparable=False,
        ))
        self.reaggregate(0)
        with self.assertRaisesRegex(ValueError, "paired time/RSS regression"):
            gate._verify_legacy_diagnostic(self.bundle, self.root)
        self.mutate_json(
            self.expected_paths[0],
            lambda value: value.update(memoryRetentionRef=expected["memoryRetentionRef"]),
        )
        self.mutate_json(
            self.result_paths[0], lambda value: value.update(memoryPolicy=result["memoryPolicy"]),
        )
        reader = RetentionReaderModule("html_performance_retention_evidence")
        reader.read_retained_rss = Mock(return_value=[100.0] * 25)
        with patch.dict(sys.modules, {"html_performance_retention_evidence": reader}):
            gate._verify_legacy_diagnostic(self.bundle, self.root)

    def test_v2_rejects_time_or_retained_memory_regression(self) -> None:
        for path in self.report_paths[0]:
            if path.name.startswith("candidate-"):
                self.change_candidate_metric(path, "cold_open", "elapsed_ms", 11)
        expected, result = self.memory_policy_fixture([100.0] * 25)
        with self.assertRaisesRegex(ValueError, "paired time/memory regression"):
            self.assert_memory_policy(expected, result, [100.0] * 25)
        for path in self.report_paths[0]:
            if path.name.startswith("candidate-"):
                self.change_candidate_metric(path, "cold_open", "elapsed_ms", 10)
        retention = [100.0 + index for index in range(25)]
        expected, result = self.memory_policy_fixture(retention)
        with self.assertRaisesRegex(ValueError, "paired time/memory regression"):
            self.assert_memory_policy(expected, result, retention)

    def test_v2_rejects_missing_reference_and_tampered_policy(self) -> None:
        expected, result = self.memory_policy_fixture([100.0] * 25)
        without_reference = {key: value for key, value in expected.items()
                             if key != "memoryRetentionRef"}
        with self.assertRaises(ValueError):
            self.assert_memory_policy(without_reference, result, [100.0] * 25)
        for field, value, message in (("version", "unknown", "unsupported saved memory policy version"),
                                      ("policyPass", False, "saved memory policy differs")):
            changed = copy.deepcopy(result)
            gate._object(changed["memoryPolicy"], "memory")[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(
                ValueError, message
            ):
                self.assert_memory_policy(expected, changed, [100.0] * 25)
        reader = RetentionReaderModule("html_performance_retention_evidence")
        reader.read_retained_rss = Mock(side_effect=ValueError("tampered retention"))
        with patch.dict(sys.modules, {"html_performance_retention_evidence": reader}):
            with self.assertRaisesRegex(ValueError, "tampered retention"):
                gate._require_v2_memory_policy(
                    gate.Bundle(self.bundle), expected, result, self.report_paths[0],
                    non_comparable=False,
                )

    def test_successor_policy_reassesses_without_mutating_saved_policy(self) -> None:
        retained = [100.0] * 25
        expected, _ = self.memory_policy_fixture(retained)
        reader = RetentionReaderModule("html_performance_retention_evidence")
        reader.read_retained_rss = Mock(return_value=retained)
        for previous, successor in ((3, 4), (4, 5)):
            previous_version = f"html-memory-v{previous}"
            successor_version = f"html-memory-v{successor}"
            saved = memory_evidence.evaluate_paired(
                self.report_paths[0], expected, retained, policy_version=previous_version)
            original = copy.deepcopy(saved)
            evaluated: list[JsonObject] = []
            with (self.subTest(previous=previous, successor=successor),
                  patch.dict(sys.modules, {"html_performance_retention_evidence": reader})):
                self.assertTrue(gate._require_v2_memory_policy(
                    gate.Bundle(self.bundle), expected, {"memoryPolicy": saved}, self.report_paths[0],
                    non_comparable=False, policy_version=successor_version, policy_sink=evaluated))
                self.assertEqual(saved, original)
                self.assertEqual(evaluated[0]["version"], successor_version)
