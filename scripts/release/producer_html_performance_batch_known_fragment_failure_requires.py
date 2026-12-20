from __future__ import annotations

import time
from unittest.mock import patch
from html_performance_host_load_test_support import cpu_times
import html_performance_host_load as host_load
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_html_performance_batch_unit_tests_fixture import HtmlPerformanceBatchUnitTestsFixture
from producer_gate_fixture import producer


class HtmlPerformanceBatchUnitTestsKnownFragmentFailureRequiresCases(HtmlPerformanceBatchUnitTestsFixture):
    def test_known_fragment_failure_requires_exact_skipped_baseline_sequence(self) -> None:
        condition_id, fragment = next(iter(gate.NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES.items()))
        first: gate.JsonObject = {
            "status": "nonComparable",
            "reason": "known baseline fragment navigation refusal",
            "conditionId": condition_id, "fragment": fragment,
            "sample": 0, "attempt": 1, "actualExit": 1,
            "errorType": "CalledProcessError",
        }
        failures: list[gate.JsonObject] = [first]
        failures.extend({
            "status": "missing",
            "reason": "baseline skipped after known fragment refusal",
            "afterFailure": first,
        } for _ in range(4))
        self.assertTrue(producer._known_fragment_failure_sequence(
            failures, condition_id, fragment,
        ))
        self.assertFalse(producer._known_fragment_failure_sequence(
            failures[:-1], condition_id, fragment,
        ))
        self.assertFalse(producer._known_fragment_failure_sequence(
            failures, condition_id, "#other",
        ))

    def test_budgeted_batch_can_resume_full_acceptance_but_policy_failure_cannot_clear(self) -> None:
        accepted: gate.JsonObject = {"comparisonStatus": "paired",
                                     "policy": {"policyPass": True}}
        failed: gate.JsonObject = {"comparisonStatus": "paired",
                                   "policy": {"policyPass": False}}
        self.assertTrue(producer._batch_policy_accepted(
            producer.BatchBudgetExhausted("bounded"), [accepted], True))
        self.assertFalse(producer._batch_formal_acceptance(["case-a"], ["case-a"], True))
        self.assertTrue(producer._batch_policy_accepted(None, [accepted] * 84, True))
        self.assertTrue(producer._batch_policy_accepted(
            None, [accepted] * 72 + self._non_comparable_results(), True))
        self.assertFalse(producer._batch_formal_acceptance(["case-a"] * 84,
                                                           ["case-a"] * 84, False))
        self.assertFalse(producer._batch_policy_accepted(None, [failed], True))
        self.assertFalse(producer._batch_policy_accepted(
            producer.BatchBudgetExhausted("bounded"), [accepted], False))

    def test_v2_retention_policy_controls_batch_acceptance_without_erasing_v1_failure(self) -> None:
        cases: list[tuple[str, gate.JsonObject, bool]] = [
            ("v2 retention may accept a historical RSS-only failure", {
                "comparisonStatus": "paired",
                "policy": {"policyPass": False, "tests": {"peak_rss_bytes": {"detectedBad": True}}},
                "memoryPolicy": {"version": "html-memory-v2", "policyPass": True,
                                 "retention": {"retention_allowed": True}},
            }, True),
            ("time regression remains rejected", {
                "comparisonStatus": "paired", "policy": {
                    "policyPass": False, "tests": {"cold_open": {"detectedBad": True}},
                },
                "memoryPolicy": {"version": "html-memory-v2", "policyPass": False,
                                 "retention": {"retention_allowed": True}},
            }, False),
            ("retention regression is rejected", {
                "comparisonStatus": "paired", "policy": {"policyPass": False},
                "memoryPolicy": {"version": "html-memory-v2", "policyPass": True,
                                 "retention": {"retention_allowed": False}},
            }, False),
            ("unknown memory policy version is rejected", {
                "comparisonStatus": "paired", "policy": {"policyPass": True},
                "memoryPolicy": {"version": "html-memory-unknown", "policyPass": True,
                                 "retention": {"retention_allowed": True}},
            }, False),
            ("v3 memory policy is accepted", {
                "comparisonStatus": "paired", "policy": {"policyPass": True},
                "memoryPolicy": {"version": "html-memory-v3", "policyPass": True,
                                 "retention": {"retention_allowed": True}},
            }, True),
            ("legacy v1 policy failure remains rejected", {
                "comparisonStatus": "paired", "policy": {"policyPass": False},
            }, False),
        ]
        for label, result, expected in cases:
            with self.subTest(case=label):
                self.assertIs(producer._batch_policy_accepted(None, [result], True), expected)
        malformed_results: list[tuple[str, gate.JsonObject, str]] = [
            ("missing retention evidence", {
                "comparisonStatus": "paired", "policy": {"policyPass": True},
                "memoryPolicy": {"version": "html-memory-v2", "policyPass": True},
            }, "retention policy"),
        ]
        for label, result, message in malformed_results:
            with self.subTest(case=label), self.assertRaisesRegex(ValueError, message):
                producer._batch_policy_accepted(None, [result], True)

    def test_exact_known_noncomparable_set_keeps_candidate_operations_accepted(self) -> None:
        paired: list[gate.JsonObject] = [
            {"comparisonStatus": "paired", "policy": {"policyPass": True}}
            for _ in range(72)
        ]
        non_comparable = self._non_comparable_results()
        self.assertTrue(producer._batch_policy_accepted(None, paired + non_comparable, True))
        self.assertTrue(producer._batch_policy_accepted(None, paired + non_comparable[:-1], True))
        complete_ids = [f"condition-{index}" for index in range(84)]
        self.assertFalse(producer._batch_formal_acceptance(
            complete_ids[:-1], complete_ids, True))

    def test_old_run_without_new_receipt_is_not_a_resumable_batch(self) -> None:
        with patch_evidence(gate, "validate_attempt"):
            with self.assertRaises(FileNotFoundError):
                producer.load_closed_batch(self.root / "r3242", self.root)

    def test_formal_verification_is_reserved_for_the_complete_84_union(self) -> None:
        ids = [f"condition-{index}" for index in range(84)]
        self.assertTrue(producer._batch_formal_acceptance(ids, ids, True))
        self.assertFalse(producer._batch_formal_acceptance(ids[:-1], ids[:-1], True))

    def test_expired_batch_deadline_stops_before_starting_a_worker(self) -> None:
        binary = self.root / "worker"
        binary.write_bytes(b"worker")
        build = producer.ArmBuildResult([], binary, gate.sha256(binary), {}, [])
        with patch.object(time, "monotonic", return_value=2.0), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command") as command:
            with self.assertRaises(producer.BatchBudgetExhausted):
                producer.observe_worker_attempt(
                    build, 0, 1, self.root / "fixture.html", self.root / "report.json",
                    self.root / "plan.json", 800, 600, 1, self.root, {}, self.root,
                    batch_deadline=1.0,
                )
        command.assert_not_called()
