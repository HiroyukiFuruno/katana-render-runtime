from __future__ import annotations

import json
import os
import subprocess
from typing import cast
from unittest.mock import patch
from html_performance_host_load_test_support import cpu_times
import html_performance_host_load as host_load
import verify_html_performance_evidence as gate
from producer_worker_attempt_contract_test_fixture import WorkerAttemptContractTestFixture
from producer_gate_fixture import producer


class WorkerAttemptContractTestSameBinaryControlRecordsCases(WorkerAttemptContractTestFixture):
    def test_same_binary_control_records_candidate_identity_for_both_roles(self) -> None:
        candidate, binary, snapshot, arms, expected, row = self._condition_case()
        payload = self._worker_report_sample(expected)
        with patch.object(producer, "collect_worker_sample", return_value=(
            payload, {"before": 0.0, "after": 0.0}, [],
        )) as collect:
            result = producer._collect_condition_worker_pairs(
                folder=self.root / "control", row=row, expected=expected,
                fixture=self.fixture, plan_path=self.plan, width=800, height=600,
                viewport=self.viewport, builds={"baseline": candidate, "candidate": candidate},
                binaries={"baseline": binary, "candidate": binary}, arms=arms,
                root=self.root, lifecycle=self.logs, lock=self.plan, snapshot=snapshot,
                environment_sha="e" * 64, same_binary_control=True,
            )
        self.assertEqual(collect.call_count, 50)
        self.assertEqual(result.actual_phase_records, 300)
        self.assertTrue(all(gate.read_json(path)["arm"] == "candidate" for path in result.reports))
        with self.assertRaisesRegex(ValueError, "arm or pair index"):
            gate.evaluate_measurement_policy(result.reports, cast(gate.JsonObject, expected))

    def test_same_binary_control_rejects_different_workers_before_collection(self) -> None:
        candidate, binary, snapshot, arms, expected, row = self._condition_case()
        with patch.object(producer, "collect_worker_sample") as collect:
            with self.assertRaisesRegex(ValueError, "same-binary diagnostic workers differ"):
                producer._collect_condition_worker_pairs(
                    folder=self.root / "control", row=row, expected=expected,
                    fixture=self.fixture, plan_path=self.plan, width=800, height=600,
                    viewport=self.viewport, builds={"baseline": self.build, "candidate": candidate},
                    binaries={"baseline": self.binary, "candidate": binary}, arms=arms,
                    root=self.root, lifecycle=self.logs, lock=self.plan, snapshot=snapshot,
                    environment_sha="e" * 64, same_binary_control=True,
                )
        collect.assert_not_called()

    def test_partial_baseline_failure_keeps_successful_samples_and_attempts(self) -> None:
        failures: list[gate.JsonObject] = []
        samples: list[gate.JsonObject] = []
        loads: list[dict[str, float]] = []
        attempts: list[gate.JsonObject] = []
        commands = iter([self.command_result(), self.command_result(),
                         self.command_result(returncode=7, closed=True)])

        def run_command(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
            return next(commands)(*args, **kwargs)

        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command", side_effect=run_command):
            for sample in range(3):
                try:
                    payload, sample_load, sample_attempts = producer.collect_worker_sample(
                        self.build, sample, self.fixture, self.root / "reports.json", self.plan,
                        800, 600, 1, self.root, {"PATH": os.environ.get("PATH", "")},
                        self.logs, self.attempts, failures.extend,
                    )
                except subprocess.CalledProcessError as error:
                    self.assertFalse(producer._worker_failure_can_continue(
                        "baseline", failures, error, self._known_navigation_expected()))
                    attempts.extend(failures)
                    break
                samples.append(payload)
                loads.append(sample_load)
                attempts.extend(sample_attempts)
        self.assertEqual([sample["sample"] for sample in samples], [0, 1])
        self.assertEqual(len(loads), 2)
        self.assertEqual(len(attempts), 3)
        self.assertEqual(attempts[-1]["actualExit"], 7)

    def test_elapsed_time_does_not_trigger_host_load_retry(self) -> None:
        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command",
                          side_effect=self.command_result(elapsed_ms=90_000.0)) as run:
            sample, _loads, attempts = producer.collect_worker_sample(
                self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                self.root, {"PATH": os.environ.get("PATH", "")}, self.logs, self.attempts,
            )
        self.assertEqual(sample["elapsed_ms"], 90_000.0)
        self.assertEqual(len(run.call_args_list), 1)
        self.assertIs(attempts[0]["accepted"], True)

    def test_worker_attempt_records_are_unique_across_arms_and_pairs(self) -> None:
        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command",
                          side_effect=self.command_result()) as run:
            for arm in ("baseline", "candidate"):
                for pair in range(2):
                    attempt_directory = producer.worker_attempts_directory(
                        self.attempts, arm, pair,
                    )
                    producer.collect_worker_sample(
                        self.build, 0, self.fixture, self.root / "reports.json", self.plan,
                        800, 600, 1, self.root, {"PATH": os.environ.get("PATH", "")},
                        self.logs, attempt_directory,
                    )
        saved = list(self.attempts.rglob("attempt-0-1.json"))
        self.assertEqual(len(saved), 4)
        self.assertEqual(len({path.parent for path in saved}), 4)
        self.assertEqual(len(run.call_args_list), 4)

    def test_pre_worker_binary_mismatch_is_recorded_without_launch(self) -> None:
        self.binary.write_bytes(b"changed before worker")
        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command") as run:
            with self.assertRaisesRegex(ValueError, "binary changed before measurement"):
                producer.collect_worker_sample(
                    self.build, 0, self.fixture, self.root / "reports.json", self.plan,
                    800, 600, 1, self.root, {"PATH": os.environ.get("PATH", "")},
                    self.logs, self.attempts,
                )
        run.assert_not_called()
        attempt = json.loads(next(self.attempts.glob("attempt-0-1.json")).read_text())
        actual_sha = gate.sha256(self.binary)
        self.assertEqual(attempt["binarySha256Before"], actual_sha)
        self.assertIsNone(attempt["binarySha256After"])
        self.assertEqual(attempt["reason"], "worker binary changed before measurement")
        self.assertIs(attempt["workerStarted"], False)
        self.assertIsNone(attempt["actualExit"])
        self.assertIsNone(attempt["hostLoad"]["intervalDuringSeconds"])
