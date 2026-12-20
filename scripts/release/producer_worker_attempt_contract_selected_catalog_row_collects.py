from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
from collections.abc import Callable
from collections.abc import Mapping
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from producer_worker_attempt_contract_test_fixture import WorkerAttemptContractTestFixture
from producer_gate_fixture import producer


class WorkerAttemptContractTestSelectedCatalogRowCollectsCases(WorkerAttemptContractTestFixture):
    def test_selected_catalog_row_collects_only_its_paired_workers(self) -> None:
        candidate, binary, snapshot, arms, expected, row = self._condition_case()
        rows: list[gate.JsonObject] = [{**row, "condition_id": name}
                                      for name in ("case-a", "case-b", "case-c")]
        selected = producer._select_batch_rows(rows, set(), None, ["case-b"])
        payload = self._worker_report_sample(expected)
        collections: list[typed_producer.ConditionWorkerCollection] = []
        with patch.object(producer, "collect_worker_sample", return_value=(
            payload, {"before": 0.0, "after": 0.0}, [],
        )) as collect:
            for item in selected:
                collections.append(self._collect_condition(
                    folder=self.root / gate._text(item["condition_id"], "condition id"),
                    candidate=candidate, candidate_binary=binary, snapshot=snapshot,
                    arms=arms, expected=expected, row=item,
                ))
        self.assertEqual([item["condition_id"] for item in selected], ["case-b"])
        self.assertEqual(len(collections), 1)
        self.assertEqual(collect.call_count, 50)
        self.assertEqual(sum(call.args[0] is self.build for call in collect.call_args_list), 25)
        self.assertEqual(sum(call.args[0] is candidate for call in collect.call_args_list), 25)
        self.assertEqual(collections[0].actual_phase_records, 25 * 2 * len(gate.PHASES))

    def test_known_baseline_refusal_collects_and_requires_all_candidate_samples(self) -> None:
        (candidate_build, candidate_binary, snapshot, arms, expected, row,
         failed_attempts, failure) = self._known_navigation_collection_case()
        calls = {"baseline": 0, "candidate": 0}

        def collect_sample(
            build: typed_producer.ArmBuildResult, sample: int, _fixture: Path,
            _report_path: Path, _plan_path: Path, _width: int, _height: int,
            _scale: int, _root: Path, _environment: Mapping[str, str],
            _lifecycle: Path, attempts_directory: Path,
            failure_sink: Callable[[list[gate.JsonObject]], None] | None = None,
            *, batch_deadline: float | None = None,
        ) -> tuple[gate.JsonObject, dict[str, float], list[gate.JsonObject]]:
            if build is self.build:
                calls["baseline"] += 1
                if failure_sink is None:
                    raise AssertionError("baseline failure sink missing")
                failure_sink(failed_attempts)
                raise failure
            calls["candidate"] += 1
            attempts_directory.mkdir(parents=True, exist_ok=True)
            pin = producer.write(attempts_directory / f"attempt-{sample}.json", {
                "sample": sample, "actualExit": 0,
            })
            payload = self._worker_report_sample(expected)
            payload["catalog_condition"] = {
                "profile": "catalog-plan84", "condition_id": row["condition_id"],
                "case_id": row["case_id"], "state": row["state"],
                "operation_kind": row["operation_kind"],
                "operation_evidence_sha256": snapshot["sha256"],
            }
            return payload, {"before": 0.1, "after": 0.1}, [
                {"sample": sample, "attemptRecord": pin},
            ]

        with patch.object(producer, "collect_worker_sample", side_effect=collect_sample):
            collection = self._collect_condition(
                folder=self.root / "known-condition", candidate=candidate_build,
                candidate_binary=candidate_binary, snapshot=snapshot, arms=arms,
                expected=expected, row=row,
            )
        self.assertEqual(calls, {"baseline": 1, "candidate": 25})
        self.assertEqual([failure["status"] for failure in collection.failures],
                         ["nonComparable", "missing", "missing", "missing", "missing"])
        self.assertEqual(collection.actual_phase_records, len(gate.PHASES) * 25)
        self.assertEqual(len(collection.reports), 10)
        policy = producer._condition_measurement_policy(
            collection.reports, expected, collection.failures, collection.actual_phase_records)
        self.assertIs(policy["candidateOperationalPass"], True)
        self.assertEqual(policy["candidateSamples"], 25)
        candidate_missing = [p for p in collection.reports if p.name != "candidate-0.json"]
        with self.assertRaisesRegex(ValueError, "five candidate reports"):
            producer._condition_measurement_policy(
                candidate_missing, expected, collection.failures, collection.actual_phase_records)

    def test_condition_collection_budget_stops_before_next_worker(self) -> None:
        candidate_build, candidate_binary, snapshot, arms, expected, row = self._condition_case()
        calls = 0

        def collect_sample(*_args: object, **_kwargs: object) -> tuple[
            gate.JsonObject, dict[str, float], list[gate.JsonObject]
        ]:
            nonlocal calls
            calls += 1
            raise producer.BatchBudgetExhausted("expired")

        with patch.object(producer, "_require_batch_budget", return_value=None), \
             patch.object(producer, "collect_worker_sample", side_effect=collect_sample):
            self._assert_collection_raises(
                producer.BatchBudgetExhausted, folder=self.root / "condition",
                candidate=candidate_build, candidate_binary=candidate_binary,
                snapshot=snapshot, arms=arms, expected=expected, row=row,
                batch_deadline=1.0,
            )
        self.assertEqual(calls, 1)

    def test_fixed_epoch_worker_collection_requests_runtime_execution_evidence(self) -> None:
        candidate, binary, snapshot, arms, expected, row = self._condition_case()
        marker = producer.BatchBudgetExhausted("stop after observing worker configuration")
        with patch.object(producer, "_require_batch_budget"), \
             patch.object(producer, "collect_worker_sample", side_effect=marker) as collect:
            with self.assertRaises(producer.BatchBudgetExhausted):
                producer._collect_condition_worker_pairs(
                    folder=self.root / "condition", row=row, expected=expected,
                    fixture=self.fixture, plan_path=self.plan, width=800, height=600,
                    viewport=self.viewport, builds={"baseline": self.build, "candidate": candidate},
                    binaries={"baseline": self.build.binary, "candidate": binary}, arms=arms,
                    root=self.root, lifecycle=self.logs, lock=self.plan, snapshot=snapshot,
                    environment_sha="e" * 64, capture_runtime_execution=True,
                )
        self.assertIs(collect.call_args.kwargs["capture_runtime_execution"], True)
