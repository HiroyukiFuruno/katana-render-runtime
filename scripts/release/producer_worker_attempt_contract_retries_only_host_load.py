from __future__ import annotations

import json
import os
import subprocess
import time
from typing import cast
from pathlib import Path
from unittest.mock import patch
import psutil
from html_performance_host_load_test_support import cpu_times
import html_performance_host_load as host_load
import verify_html_performance_evidence as gate
from producer_cpu_times import CpuTimes
from producer_worker_attempt_contract_test_fixture import WorkerAttemptContractTestFixture
from producer_gate_fixture import producer


class WorkerAttemptContractTestRetriesOnlyHostLoadCases(WorkerAttemptContractTestFixture):
    def test_retries_only_host_load_and_records_both_attempts(self) -> None:
        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", side_effect=[(0.31, 1.0, cpu_times(31.0, 69.0)), (0.1, 1.0, cpu_times(10.0, 90.0))]), \
             patch.object(producer, "_measurement_command",
                          side_effect=self.command_result()) as run:
            sample, loads, attempts = producer.collect_worker_sample(
                self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                self.root, {"PATH": os.environ.get("PATH", "")}, self.logs, self.attempts,
            )
        self.assertEqual(sample["elapsed_ms"], 1.0)
        self.assertEqual(loads, {"before": 0.1, "after": 0.1})
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0]["reason"], "host load exceeded limit")
        self.assertIs(attempts[0]["accepted"], False)
        self.assertIs(attempts[1]["accepted"], True)
        self.assertIs(attempts[1]["workerStarted"], True)
        self.assertEqual(attempts[0]["loadRatioBefore"], 0.1)
        self.assertEqual(attempts[0]["loadRatioAfter"], 0.31)
        self.assertEqual(attempts[0]["actualExit"], 0)
        lifecycle = gate._object(attempts[0]["lifecycle"], "worker lifecycle pin")
        lifecycle_path = Path(gate._text(lifecycle["path"], "worker lifecycle path"))
        lifecycle_sha = gate._text(lifecycle["sha256"], "worker lifecycle SHA")
        self.assertTrue(lifecycle_path.is_file())
        self.assertEqual(gate.sha256(lifecycle_path), lifecycle_sha)
        self.assertEqual(attempts[0]["binarySha256Before"], attempts[0]["binarySha256After"])
        self.assertEqual(len(run.call_args_list), 2)
        self.assertEqual(len(list(self.attempts.glob("*.json"))), 2)

    def test_worker_is_between_blocking_prime_and_cpu_interval_sample(self) -> None:
        steps: list[float | None | str] = []

        def cpu(*, interval: float | None, percpu: bool) -> CpuTimes:
            self.assertFalse(percpu)
            steps.append(interval)
            return CpuTimes(10.0, 90.0)

        def worker(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
            steps.append("worker")
            return self.command_result()(*args, **kwargs)

        with (patch.object(psutil, "__version__", host_load.VERSION),
              patch.object(psutil, "cpu_times_percent", side_effect=cpu),
              patch.object(time, "monotonic", side_effect=[1.0, 1.0, 1.0, 2.0, 3.0, 3.0]),
              patch.object(producer, "_measurement_command", side_effect=worker)):
            _, _, attempts = producer.collect_worker_sample(
                self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                self.root, {"PATH": os.environ.get("PATH", "")}, self.logs, self.attempts,
            )
        self.assertEqual(steps, [host_load.INTERVAL_SECONDS, "worker", None])
        tag = gate._object(attempts[0]["hostLoad"], "host load")
        self.assertAlmostEqual(cast(float, tag["intervalBeforeSeconds"]), host_load.INTERVAL_SECONDS)
        self.assertAlmostEqual(cast(float, tag["intervalDuringSeconds"]), 1.0)
        self.assertEqual(tag["method"], "psutil.cpu_times_percent")

    def test_worker_cpu_sampling_failure_is_saved_and_rejected(self) -> None:
        with (patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))),
              patch.object(host_load, "finish", side_effect=OSError("unavailable")),
              patch.object(producer, "_measurement_command", side_effect=self.command_result())):
            with self.assertRaises(OSError):
                producer.collect_worker_sample(
                    self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                    self.root, {}, self.logs, self.attempts,
                )
        attempt = json.loads(next(self.attempts.glob("attempt-0-1.json")).read_text())
        self.assertFalse(attempt["accepted"])
        self.assertIsNone(attempt["loadRatioAfter"])
        self.assertIsNone(attempt["hostLoad"]["intervalDuringSeconds"])
        self.assertEqual(attempt["hostLoadErrorType"], "OSError")
        self.assertEqual(attempt["reason"], "host load observation failed")

    def test_unobserved_cpu_retries_the_worker_not_only_the_sampler(self) -> None:
        probe = host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))
        with (patch.object(producer, "await_quiet", return_value=probe) as prime,
              patch.object(host_load, "finish", side_effect=[host_load.NoObservation(
                  "zero", cpu_times(0.0, 0.0), 1.0),
                  (0.1, 1.0, cpu_times(10.0, 90.0))]),
              patch.object(producer, "_measurement_command", side_effect=self.command_result()) as worker):
            _, _, attempts = producer.collect_worker_sample(
                self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                self.root, {}, self.logs, self.attempts,
            )
        self.assertEqual(prime.call_count, 2)
        self.assertEqual(worker.call_count, 2)
        self.assertEqual(attempts[0]["reason"], "host load observation unavailable")
        self.assertIsNone(attempts[0]["loadRatioAfter"])
        first_tag = gate._object(attempts[0]["hostLoad"], "host load")
        self.assertEqual(first_tag["cpuTimesDuring"], cpu_times(0.0, 0.0))
        self.assertEqual(first_tag["intervalDuringSeconds"], host_load.INTERVAL_SECONDS)
        self.assertTrue(attempts[1]["accepted"])

    def test_persistent_host_load_stops_after_three_recorded_attempts(self) -> None:
        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.3, 1.0, cpu_times(30.0, 70.0))), \
             patch.object(producer, "_measurement_command",
                          side_effect=self.command_result()) as run:
            with self.assertRaisesRegex(ValueError, "host load remained above limit"):
                producer.collect_worker_sample(
                    self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                    self.root, {"PATH": os.environ.get("PATH", "")}, self.logs, self.attempts,
                )
        self.assertEqual(len(run.call_args_list), 3)
        self.assertEqual(len(list(self.attempts.glob("*.json"))), 3)

    def test_worker_binary_change_is_distinct_and_immediate(self) -> None:
        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command",
                          side_effect=self.command_result(mutate_binary=True)) as run:
            with self.assertRaisesRegex(ValueError, "worker binary changed during measurement"):
                producer.collect_worker_sample(
                    self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                    self.root, {"PATH": os.environ.get("PATH", "")}, self.logs, self.attempts,
                )
        self.assertEqual(len(run.call_args_list), 1)
        attempt = json.loads(next(self.attempts.glob("*.json")).read_text())
        self.assertNotEqual(attempt["binarySha256Before"], attempt["binarySha256After"])
