from __future__ import annotations

import platform
from typing import cast
from unittest.mock import Mock
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import html_performance_host_load_validation as load_validation
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_html_performance_batch_unit_tests_fixture import HtmlPerformanceBatchUnitTestsFixture
from producer_gate_fixture import producer


class HtmlPerformanceBatchUnitTestsProduceRejectsSelectedPreviouslyCases(HtmlPerformanceBatchUnitTestsFixture):
    def test_produce_rejects_selected_previously_failed_resume_before_build(self) -> None:
        batch, _ = self.create_batch(complete_ids=("case-a",), policy_accepted=False)
        catalog = [cast(producer.CatalogCondition, {"condition_id": value})
                   for value in ("case-a", "case-b", "case-c")]
        decisions = [True, False]

        def validate(*_args: object, **kwargs: object) -> None:
            cast(list[bool], kwargs["memory_acceptance_sink"]).append(decisions.pop(0))

        with (patch.object(platform, "system", return_value="Darwin"),
              patch.object(platform, "machine", return_value="arm64"),
              patch.object(load_validation, "require_current_cpu_observer_sources"),
              patch.object(load_validation, "verify_catalog_host_load"),
              patch.object(producer, "_reassessment_candidates", side_effect=lambda _bundle, attempts: attempts),
              patch.object(producer, "_require_cpu_busy_resume"),
              patch.object(producer, "_make_git_query", return_value=None),
              patch_evidence(gate, "current_source", return_value={}),
              patch_evidence(gate, "validate_expected_builds", return_value={}),
              patch_evidence(gate, "validate_attempt", side_effect=validate),
              patch_evidence(gate, "committed_records", return_value={}),
              patch.object(producer, "load_catalog_conditions", return_value=(catalog, None, None, None)),
              patch.object(producer, "guarded_arm_build") as build,
              patch.object(producer, "_collect_condition_worker_pairs") as worker):
            with self.assertRaisesRegex(ValueError, "already has a recorded attempt"):
                producer.produce(self.root, self.root / "tmp/selected", catalog_manifest_path=self.root / "catalog",
                                 resume_batch=batch, condition_ids=["case-b"])
        build.assert_not_called()
        worker.assert_not_called()

    def test_selected_catalog_row_seals_only_its_partial_receipt(self) -> None:
        rows: list[gate.JsonObject] = [{"condition_id": name}
                                      for name in ("case-a", "case-b", "case-c")]
        selected = producer._select_batch_rows(rows, set(), None, ["case-b"])
        selected_ids = [gate._text(row["condition_id"], "selected id") for row in selected]
        batch, _ = self.create_batch(condition_ids=selected_ids, complete_ids=selected_ids)
        receipt = gate.read_json(batch / "batch-receipt.json")
        self.assertEqual(receipt["conditionIds"], ["case-b"])
        self.assertEqual(receipt["completeConditionIds"], ["case-b"])
        self.assertIs(receipt["formalAccepted"], False)

    def test_v4_resume_keeps_observed_rejected_attempts_without_remeasurement(self) -> None:
        batch, _ = self.create_batch(complete_ids=("case-a",), policy_accepted=False)
        accepted: list[str] = []

        def validate(*_args: object, **kwargs: object) -> None:
            sink = cast(list[bool], kwargs["memory_acceptance_sink"])
            sink.append(not sink_values.pop(0))

        sink_values = [False, True]
        with patch.object(producer, "_reassessment_candidates", side_effect=lambda _bundle, attempts: attempts), \
             patch_evidence(gate, "current_source", return_value={}), \
             patch_evidence(gate, "validate_expected_builds", return_value={}), \
             patch_evidence(gate, "validate_attempt", side_effect=validate), \
             patch_evidence(gate, "committed_records", return_value={}), \
             patch.object(load_validation, "verify_catalog_host_load"):
            receipt, bundle, attempts = producer.load_closed_batch(
                batch, self.root, memory_policy_version="html-memory-v4",
                accepted_condition_ids_sink=accepted,
            )
        observed = [producer._attempt_condition_id(bundle, attempt) for attempt in attempts]
        self.assertEqual(observed, ["case-a", "case-b"])
        self.assertEqual(accepted, ["case-a"])
        self.assertEqual(producer._select_batch_rows(
            [{"condition_id": value} for value in ("case-a", "case-b", "case-c")],
            set(observed), None), [{"condition_id": "case-c"}])
        self.assertEqual(producer._completed_batch_ids(accepted, [], [], []), ["case-a"])
        self.assertEqual(gate._objects(bundle.manifest["attempts"], "attempts"), attempts)
        self.assertFalse(producer._batch_formal_acceptance(observed, accepted, False))
        self.assertFalse(receipt["policyAccepted"])

    def test_failed_condition_is_remeasured_and_policy_can_recover(self) -> None:
        batch, _ = self.create_batch(complete_ids=("case-a",), policy_accepted=False)
        with patch_evidence(gate, "current_source", return_value={}), \
             patch_evidence(gate, "validate_expected_builds", return_value={}), \
             patch_evidence(gate, "validate_attempt") as validate, \
             patch_evidence(gate, "committed_records", return_value={}), \
             patch.object(load_validation, "verify_catalog_host_load"):
            receipt, _, attempts = producer.load_closed_batch(batch, self.root)
        self.assertIs(receipt["policyAccepted"], False)
        self.assertEqual(len(attempts), 1)
        validate.assert_called_once()
        rows: list[gate.JsonObject] = [{"condition_id": "case-a"}, {"condition_id": "case-b"}]
        self.assertEqual(producer._select_batch_rows(rows, {"case-a"}, None), [rows[1]])
        paired: gate.JsonObject = {"comparisonStatus": "paired", "policy": {"policyPass": True}}
        self.assertTrue(producer._batch_policy_accepted(None, [paired, paired], True))
        self.assertFalse(producer._batch_policy_accepted(None, [paired, {
            "comparisonStatus": "paired", "policy": {"policyPass": False},
        }], True))
        self.assertFalse(producer._batch_formal_acceptance(["case-a", "case-b"],
                                                           ["case-a", "case-b"], True))

    def test_completed_attempt_still_requires_strict_validation_before_seal(self) -> None:
        batch, bundle_path = self.create_batch(complete_ids=("case-a",))
        receipt = gate.read_json(batch / "batch-receipt.json")
        attempts = cast(list[dict[str, typed_producer.FilePin]], receipt["attempts"])
        seal = Mock()
        with patch_evidence(gate, "validate_expected_builds", return_value={}), \
             patch_evidence(gate, "validate_attempt", side_effect=ValueError("strict failure")) as validate:
            with self.assertRaisesRegex(ValueError, "strict failure"):
                producer._verify_and_seal_catalog_batch(
                    bundle_path, self.root, attempts, ("case-a",), formal_ready=False,
                    diagnostic=False, batch_failure=None, seal=seal, summary={}, git_query=None,
                )
        validate.assert_called_once()
        seal.assert_not_called()

    def test_closed_batch_rechecks_current_source_before_return(self) -> None:
        batch, _ = self.create_batch(complete_ids=("case-a",))
        with patch_evidence(gate, "current_source", side_effect=[{}, {"changed": ("a", 1)}]) as source, \
             patch_evidence(gate, "validate_expected_builds", return_value={}), \
             patch_evidence(gate, "validate_attempt"), \
             patch_evidence(gate, "committed_records", return_value={}), \
             patch.object(load_validation, "verify_catalog_host_load"):
            with self.assertRaisesRegex(ValueError, "source changed during batch validation"):
                producer.load_closed_batch(batch, self.root)
        self.assertEqual(source.call_count, 2)

    def test_closed_batch_source_recheck_propagates_dirty_and_exceptions(self) -> None:
        for failure in (ValueError("dirty or untracked"), OSError("source unavailable")):
            with self.subTest(failure=type(failure).__name__):
                batch, _ = self.create_batch(complete_ids=("case-a",))
                with patch_evidence(gate, "current_source", side_effect=[{}, failure]), \
                     patch_evidence(gate, "validate_expected_builds", return_value={}), \
                     patch_evidence(gate, "validate_attempt"), \
                     patch_evidence(gate, "committed_records", return_value={}), \
                     patch.object(load_validation, "verify_catalog_host_load"):
                    with self.assertRaises(type(failure)):
                        producer.load_closed_batch(batch, self.root)
