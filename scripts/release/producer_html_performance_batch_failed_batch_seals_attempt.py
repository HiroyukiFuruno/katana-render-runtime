from __future__ import annotations

import json
from typing import cast
from unittest.mock import Mock
from unittest.mock import patch
from html_performance_memory_policy import CURRENT_ACCEPTANCE_POLICY_VERSION
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_html_performance_batch_unit_tests_fixture import HtmlPerformanceBatchUnitTestsFixture
from producer_gate_fixture import producer


class HtmlPerformanceBatchUnitTestsFailedBatchSealsAttemptCases(HtmlPerformanceBatchUnitTestsFixture):
    def test_failed_batch_seals_attempt_prefix_and_context_before_raising(self) -> None:
        batch, seal, context_end = self.failed_batch_fixture()
        failure = RuntimeError("worker failed after one completed attempt")
        summary: gate.JsonObject = {"conditions": 1, "completeConditions": 0,
                                    "formalAccepted": False}
        with patch("builtins.print") as report:
            with self.assertRaises(RuntimeError) as raised:
                producer._seal_failed_batch(failure, seal, summary)
        self.assertIs(raised.exception, failure)
        report.assert_called_once_with(json.dumps(summary))
        receipt = gate.read_json(batch / "batch-receipt.json")
        self.assertEqual(receipt["status"], "closed")
        self.assertIs(receipt["formalAccepted"], False)
        self.assertEqual(receipt["completeConditionIds"], [])
        contexts = gate._object(receipt.get("contexts"), "receipt contexts")
        self.assertEqual(gate._object(contexts.get("end"), "receipt context end"), context_end)
        with patch_evidence(gate, "validate_attempt"):
            loaded, _, completed = producer.load_closed_batch(batch, self.root)
        self.assertEqual(loaded["conditionIds"], ["case-a"])
        self.assertEqual(completed, [])

    def test_full_catalog_verifies_once_before_sealing(self) -> None:
        events: list[str] = []

        def seal() -> typed_producer.FilePin:
            events.append("seal")
            return producer.write_exclusive(
                self.root / "formal-seal-fixture-marker.json", {"fixtureOnly": True},
            )

        with patch_evidence(gate, "verify", side_effect=lambda *_args, **_kwargs: events.append("verify")) as verify, \
             patch_evidence(gate, "validate_attempt") as validate:
            producer._verify_and_seal_catalog_batch(
                self.root / "bundle", self.root, (), ("case-a",),
                formal_ready=True, diagnostic=False, batch_failure=None,
                seal=seal, summary={}, git_query=None,
            )

        self.assertEqual(events, ["verify", "seal"])
        verify.assert_called_once_with(self.root / "bundle", self.root, git_query=None,
                                           memory_policy_version=CURRENT_ACCEPTANCE_POLICY_VERSION)
        validate.assert_not_called()

    def test_fixed_epoch_does_not_claim_formal_acceptance_without_current_build(self) -> None:
        origin: typed_producer.FixedEpochContextInput = {
            "directory": self.root, "manifest_sha256": "a" * 64,
            "artifact_path": "candidate.json", "artifact_sha256": "b" * 64,
            "head": "c" * 40, "workers": {},
        }
        seal = Mock()
        with patch_evidence(gate, "verify") as verify:
            with self.assertRaisesRegex(ValueError, "final current-build verification"):
                producer._verify_and_seal_catalog_batch(
                    self.root / "bundle", self.root, (), (), formal_ready=True, diagnostic=False,
                    batch_failure=None, seal=seal, summary={}, git_query=None, epoch_origin=origin,
                )
        verify.assert_not_called()
        seal.assert_not_called()

    def test_fixed_epoch_refuses_to_seal_legacy_attempts(self) -> None:
        origin: typed_producer.FixedEpochContextInput = {
            "directory": self.root, "manifest_sha256": "a" * 64,
            "artifact_path": "candidate.json", "artifact_sha256": "b" * 64,
            "head": "c" * 40, "workers": {},
        }
        batch, bundle_path = self.create_batch(condition_ids=("case-a",))
        receipt = gate.read_json(batch / "batch-receipt.json")
        attempts = cast(list[dict[str, typed_producer.FilePin]], receipt["attempts"])
        seal = Mock()
        with patch.object(gate.Bundle, "json", return_value={"sourcePair": {}}), \
             patch.object(producer, "_attempt_condition_id", return_value="case-a"), \
             patch_evidence(gate, "validate_attempt") as validate:
            with self.assertRaisesRegex(ValueError, "legacy epoch attempt"):
                producer._verify_and_seal_catalog_batch(
                    bundle_path, self.root, attempts, ("case-a",), formal_ready=False,
                    diagnostic=False, batch_failure=None, seal=seal, summary={}, git_query=None,
                    epoch_origin=origin,
                )
        validate.assert_not_called()
        seal.assert_not_called()

    def test_final_validation_failure_seals_negative_receipt_and_reraises(self) -> None:
        for failure in (ValueError("bad attempt"), KeyboardInterrupt()):
            with self.subTest(failure=type(failure).__name__):
                batch, bundle_path, attempts, failure_seal = self._negative_receipt_fixture()
                normal_seal = Mock()
                with patch_evidence(gate, "validate_expected_builds", return_value={}), \
                     patch_evidence(gate, "validate_attempt", side_effect=failure):
                    with self.assertRaises(type(failure)) as raised:
                        producer._verify_and_seal_catalog_batch(
                            bundle_path, self.root, attempts, ("case-a",), formal_ready=False,
                            diagnostic=False, batch_failure=None, seal=normal_seal,
                            failure_seal=failure_seal, summary={}, git_query=None)
                self.assertIs(raised.exception, failure)
                normal_seal.assert_not_called()
                self._assert_negative_receipt(batch, attempts)

    def test_summary_failure_seals_negative_receipt_and_reraises(self) -> None:
        for failure in (ValueError("summary failed"), KeyboardInterrupt()):
            with self.subTest(failure=type(failure).__name__):
                batch, _, attempts, failure_seal = self._negative_receipt_fixture()
                def finalize() -> gate.JsonObject:
                    return {"phaseRecords": producer._saved_phase_record_count([])}
                with patch.object(producer, "_saved_phase_record_count", side_effect=failure):
                    with self.assertRaises(type(failure)) as raised:
                        producer._finalize_with_failure_receipt(finalize, failure_seal)
                self.assertIs(raised.exception, failure)
                self._assert_negative_receipt(batch, attempts)

    def test_failure_receipt_error_preserves_original_exception(self) -> None:
        failure = ValueError("validation failed")
        with patch_evidence(gate, "verify", side_effect=failure):
            with self.assertRaises(ValueError) as raised:
                producer._verify_and_seal_catalog_batch(
                    self.root / "bundle", self.root, (), (), formal_ready=True,
                    diagnostic=False, batch_failure=None, seal=Mock(),
                    failure_seal=Mock(side_effect=OSError("receipt failed")),
                    summary={}, git_query=None)
        self.assertIs(raised.exception, failure)
        self.assertTrue(any("receipt failed" in note for note in failure.__notes__))
