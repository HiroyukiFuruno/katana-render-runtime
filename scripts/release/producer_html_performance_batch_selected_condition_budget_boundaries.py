from __future__ import annotations

import os
from typing import cast
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from producer_html_performance_batch_unit_tests_fixture import HtmlPerformanceBatchUnitTestsFixture
from producer_gate_fixture import producer


class HtmlPerformanceBatchUnitTestsSelectedConditionBudgetBoundariesCases(HtmlPerformanceBatchUnitTestsFixture):
    def test_selected_condition_budget_boundaries(self) -> None:
        for count, seconds in ((0, 1200), (9, 1200), (10, 2400), (18, 2400),
                               (19, 3600), (27, 3600), (28, 3600), (57, 3600), (84, 3600)):
            with self.subTest(count=count), patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}):
                self.assertEqual(producer._batch_deadline(100.0, True, count), 100.0 + seconds)
        self.assertIsNone(producer._batch_deadline(100.0, False, 0))
        for count in (-1, 85, True):
            with self.subTest(invalid=count), self.assertRaises(ValueError):
                producer._batch_deadline(100.0, True, count)

    def test_ci_full_catalog_uses_workflow_deadline_and_partial_runs_keep_their_budget(self) -> None:
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            self.assertIsNone(producer._batch_deadline(100.0, True, 84))
            self.assertEqual(producer._batch_deadline(100.0, True, 83), 3700.0)

    def test_batch_selection_rejects_invalid_inventory_and_limit(self) -> None:
        rows: list[gate.JsonObject] = [{"condition_id": str(index)} for index in range(12)]
        self.assertEqual(len(producer._select_batch_rows(rows, {"0", "1"}, 9)), 9)
        self.assertEqual(len(producer._select_batch_rows(rows, {"0", "1"}, None)), 10)
        self.assertEqual(producer._select_batch_rows(rows, {str(index) for index in range(12)}, None), [])
        for invalid_rows, complete, limit in ((rows, {"unknown"}, None),
                                               (rows + rows[:1], set(), None),
                                               (rows, set(), 0), (rows, set(), 85)):
            with self.subTest(limit=limit, complete=complete), self.assertRaises(ValueError):
                producer._select_batch_rows(invalid_rows, complete, limit)

    def test_catalog_default_batch_has_the_existing_budget_and_legacy_does_not(self) -> None:
        catalog_mode = producer._batch_mode(self.root / "catalog.json", None, None)
        legacy_mode = producer._batch_mode(None, None, None)
        self.assertTrue(catalog_mode)
        self.assertFalse(legacy_mode)
        self.assertEqual(
            producer._batch_deadline(100.0, catalog_mode, 0),
            100.0 + producer.BATCH_WORK_BUDGET_SECONDS,
        )
        self.assertIsNone(producer._batch_deadline(100.0, legacy_mode, 0))
        self.assertTrue(producer._batch_mode(None, 1, None))
        self.assertTrue(producer._batch_mode(None, None, self.root / "resume"))

    def test_completed_condition_ids_use_only_the_measured_planned_prefix(self) -> None:
        planned: list[gate.JsonObject] = [
            {"condition_id": "case-a"}, {"condition_id": "case-b"},
        ]
        measured: list[tuple[Path, typed_producer.ExpectedPerformance,
                             gate.JsonObject, typed_producer.FilePin]] = [
            (self.root, cast(typed_producer.ExpectedPerformance, {}),
             {"comparisonStatus": "paired", "policy": {"policyPass": True}},
             cast(typed_producer.FilePin, {})),
        ]
        self.assertEqual(producer._completed_batch_ids([], planned, planned[:1], measured),
                         ["case-a"])
        with self.assertRaisesRegex(ValueError, "planned prefix"):
            producer._completed_batch_ids([], planned, planned[1:], measured)

    def test_reassessment_candidates_require_complete_measurement_and_retention(self) -> None:
        attempts = [cast(dict[str, typed_producer.FilePin], {"expected": {"path": str(index)},
                                                           "result": {"path": str(index)}})
                    for index in range(5)]
        rows: list[tuple[gate.JsonObject, gate.JsonObject]] = [
            ({"memoryRetentionRef": {}}, {"memoryPolicy": {}, "comparisonStatus": "paired",
                                          "policy": {"phaseRecords": 300}}),
            ({"memoryRetentionRef": {}}, {"memoryPolicy": {}, "comparisonStatus": "nonComparable",
                                          "policy": {"phaseRecords": 150}}),
            ({}, {"memoryPolicy": {}, "comparisonStatus": "paired", "policy": {"phaseRecords": 300}}),
            ({"memoryRetentionRef": {}}, {"memoryPolicy": {}, "comparisonStatus": "paired",
                                          "policy": {"phaseRecords": 299}}),
            ({"memoryRetentionRef": {}}, {"memoryPolicy": {}, "comparisonStatus": "paired",
                                          "policy": {"phaseRecords": 300}, "failure": "worker"}),
        ]
        bundle = Mock(spec=gate.Bundle)
        values = iter(value for pair in rows for value in pair)
        bundle.json.side_effect = lambda _ref: next(values)
        self.assertEqual(producer._reassessment_candidates(bundle, attempts), attempts[:2])

    def test_completed_ids_only_include_accepted_measurements(self) -> None:
        non_comparable = self._non_comparable_results()[0]
        condition_id = gate._text(gate._object(non_comparable["policy"], "policy")["conditionId"], "id")
        rows: list[gate.JsonObject] = [{"condition_id": name}
            for name in ("pass", "fail", condition_id, "invalid", "bad-policy-status")]
        values: list[gate.JsonObject] = [
            {"comparisonStatus": "paired", "policy": {"policyPass": True}},
            {"comparisonStatus": "paired", "policy": {"policyPass": False}},
            non_comparable,
            {"comparisonStatus": "unknown", "policy": {"policyPass": True}},
            {"comparisonStatus": "paired", "policy": {"policyPass": True, "status": "unknown"}},
        ]
        measured = [(self.root, cast(typed_producer.ExpectedPerformance, {}), value,
                     cast(typed_producer.FilePin, {})) for value in values]
        self.assertEqual(producer._completed_batch_ids([], rows, rows, measured),
                         ["pass", condition_id])

    def test_summary_counts_actual_phase_records_and_rejects_invalid_values(self) -> None:
        def result(records: object) -> tuple[Path, typed_producer.ExpectedPerformance,
                                             gate.JsonObject, typed_producer.FilePin]:
            return (self.root, cast(typed_producer.ExpectedPerformance, {}),
                    {"policy": {"phaseRecords": records}},
                    cast(typed_producer.FilePin, {}))

        self.assertEqual(producer._measured_phase_record_count([
            result(300), result(150),
        ]), 450)
        saved: list[gate.JsonObject] = [
            {"policy": {"phaseRecords": 300}} for _ in range(72)
        ]
        saved.extend({"policy": {"phaseRecords": 150}} for _ in range(12))
        self.assertEqual(producer._saved_phase_record_count(saved), 23_400)
        for invalid in (None, -1, True):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    producer._measured_phase_record_count([result(invalid)])
