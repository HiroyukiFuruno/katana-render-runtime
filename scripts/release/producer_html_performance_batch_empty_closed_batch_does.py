from __future__ import annotations

import json
from typing import cast
from unittest.mock import Mock
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import html_performance_host_load_validation as load_validation
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_html_performance_batch_unit_tests_fixture import HtmlPerformanceBatchUnitTestsFixture
from producer_gate_fixture import producer


class HtmlPerformanceBatchUnitTestsEmptyClosedBatchDoesCases(HtmlPerformanceBatchUnitTestsFixture):
    def test_empty_closed_batch_does_not_create_shared_source(self) -> None:
        batch, _ = self.create_batch(condition_ids=())
        with patch_evidence(gate, "current_source") as source:
            _, _, attempts = producer.load_closed_batch(batch, self.root)
        self.assertEqual(attempts, [])
        source.assert_not_called()

    def test_invalid_host_load_rejects_closed_and_partial_batch(self) -> None:
        batch, bundle_path = self.create_batch(complete_ids=("case-a",))
        bundle = gate.Bundle(bundle_path)
        attempts = cast(list[dict[str, typed_producer.FilePin]],
                        gate._objects(bundle.manifest.get("attempts"), "fixture attempts"))
        seal = Mock()
        with patch_evidence(gate, "current_source", return_value={}), \
             patch_evidence(gate, "validate_expected_builds", return_value={}), \
             patch_evidence(gate, "validate_attempt"), \
             patch_evidence(gate, "committed_records", return_value={}), \
             patch.object(load_validation, "verify_catalog_host_load",
                          side_effect=ValueError("invalid host load")):
            with self.assertRaisesRegex(ValueError, "invalid host load"):
                producer.load_closed_batch(batch, self.root)
            with self.assertRaisesRegex(ValueError, "invalid host load"):
                producer._verify_and_seal_catalog_batch(
                    bundle_path, self.root, attempts, ("case-a",), formal_ready=False,
                    diagnostic=False, batch_failure=None, seal=seal, summary={}, git_query=None,
                )
        seal.assert_not_called()

    def test_batch_reader_rejects_source_drift_and_edited_pin(self) -> None:
        batch, _ = self.create_batch()
        (batch / "source-before.json").write_bytes(b'{"changed":true}')
        with patch_evidence(gate, "validate_attempt"):
            with self.assertRaises((ValueError, KeyError)):
                producer.load_closed_batch(batch, self.root)

    def test_batch_reader_rejects_duplicate_missing_or_reordered_ids(self) -> None:
        for ids in (("case-a", "case-a"), ("case-a",), ("case-b", "case-a")):
            with self.subTest(ids=ids):
                batch, _ = self.create_batch()
                receipt_path = batch / "batch-receipt.json"
                receipt = json.loads(receipt_path.read_text())
                receipt["conditionIds"] = list(ids)
                receipt_path.write_bytes(producer.encoded(receipt))
                with patch_evidence(gate, "validate_attempt"):
                    with self.assertRaises((ValueError, KeyError)):
                        producer.load_closed_batch(batch, self.root)

    def test_partial_zero_sample_is_rejected_by_existing_attempt_validator(self) -> None:
        batch, _ = self.create_batch(complete_ids=("case-a",))
        with patch_evidence(gate, "current_source", return_value={}), \
             patch_evidence(gate, "validate_expected_builds", return_value={"baseline": {}, "candidate": {}}), \
             patch_evidence(gate, "validate_attempt", side_effect=ValueError("zero samples")):
            with self.assertRaisesRegex(ValueError, "zero samples"):
                producer.load_closed_batch(batch, self.root)

    def test_policy_false_never_promotes_batch_or_fishes_missing_conditions(self) -> None:
        batch, _ = self.create_batch(policy_accepted=False)
        receipt = gate.read_json(batch / "batch-receipt.json")
        self.assertIs(receipt["policyAccepted"], False)
        self.assertIs(receipt["formalAccepted"], False)
        rows: list[gate.JsonObject] = [
            {"condition_id": value} for value in ("a", "b", "c")
        ]
        selected = producer._select_batch_rows(rows, {"a"}, 1)
        self.assertEqual([row["condition_id"] for row in selected], ["b"])
        self.assertFalse(producer._batch_formal_acceptance(["a"] * 84, ["a"] * 84, False))

    def test_complete_condition_policy_uses_canonical_measurement_helper(self) -> None:
        expected = cast(typed_producer.ExpectedPerformance, {})
        canonical: gate.JsonObject = {
            "version": "paired-wilcoxon-family-v1", "policyPass": True,
        }
        with patch_evidence(gate, "evaluate_measurement_policy",
                          return_value=canonical) as evaluate:
            result = producer._condition_measurement_policy(
                [self.root / "baseline-0.json"], expected, [], 300,
            )
        self.assertIs(result, canonical)
        evaluate.assert_called_once_with(
            [self.root / "baseline-0.json"], expected,
        )

    def test_incomplete_condition_policy_does_not_fabricate_canonical_statistics(self) -> None:
        expected = cast(typed_producer.ExpectedPerformance, {})
        failure: gate.JsonObject = {"status": "incomplete"}
        with patch_evidence(gate, "evaluate_measurement_policy") as evaluate:
            result = producer._condition_measurement_policy(
                [], expected, [failure], 12,
            )
        self.assertIs(result["policyPass"], False)
        self.assertEqual(result["phaseRecords"], 12)
        self.assertEqual(result["nullDifference"], 0)
        self.assertNotIn("deltaThreshold", result)
        self.assertNotIn("statistics", result)
        evaluate.assert_not_called()

    def test_complete_failing_comparison_remains_paired_and_unaccepted(self) -> None:
        policy: gate.JsonObject = {"version": "paired-wilcoxon-family-v1", "policyPass": False,
                                   "tests": {"phase": {"peak_rss_bytes": {"detectedBad": True}}}}
        with patch_evidence(gate, "evaluate_measurement_policy", return_value=policy):
            measured = producer._condition_measurement_policy(
                [self.root / "baseline-0.json"], cast(typed_producer.ExpectedPerformance, {}), [], 300,
            )
        result = producer._condition_result(measured)
        self.assertEqual(result["comparisonStatus"], "paired")
        self.assertIs(result["policy"], policy)
        self.assertIs(result["formalAccepted"], False)
        self.assertIs(result["performanceAccepted"], False)
        self.assertFalse(producer._batch_policy_accepted(None, [result], True))
        for status in ("incomplete", "nonComparable"):
            with self.subTest(status=status):
                self.assertEqual(producer._condition_result({"status": status, "policyPass": False})
                                 ["comparisonStatus"], status)
