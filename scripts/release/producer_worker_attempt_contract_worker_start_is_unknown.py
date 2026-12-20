from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from unittest.mock import patch
from collections.abc import Callable
from collections.abc import Sequence
from html_performance_host_load_test_support import cpu_times
import html_performance_host_load as host_load
from producer_worker_attempt_contract_test_fixture import WorkerAttemptContractTestFixture
from producer_gate_fixture import producer


class WorkerAttemptContractTestWorkerStartIsUnknownCases(WorkerAttemptContractTestFixture):
    def test_worker_start_is_unknown_when_launch_has_no_pid_record(self) -> None:
        def fail_before_spawn(*_args: object, **_kwargs: object) -> None:
            raise FileNotFoundError("worker executable unavailable")

        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command", side_effect=fail_before_spawn):
            with self.assertRaisesRegex(FileNotFoundError, "worker executable unavailable"):
                producer.collect_worker_sample(
                    self.build, 0, self.fixture, self.root / "reports.json", self.plan,
                    800, 600, 1, self.root, {"PATH": os.environ.get("PATH", "")},
                    self.logs, self.attempts,
                )
        attempt = json.loads(next(self.attempts.glob("attempt-0-1.json")).read_text())
        self.assertIsNone(attempt["workerStarted"])
        self.assertIsNone(attempt["actualExit"])
        self.assertIsNone(attempt["lifecycle"])
        self.assertIsNone(attempt["loadRatioAfter"])
        self.assertIsNone(attempt["hostLoad"]["intervalDuringSeconds"])

    def test_worker_start_is_true_when_timeout_lifecycle_records_pid(self) -> None:
        def timeout_after_spawn(
            args: Sequence[str], *, log_directory: Path,
            lifecycle_sink: Callable[[Path], None] | None = None, **_kwargs: object,
        ) -> None:
            lifecycle = log_directory / "worker-timeout.json"
            lifecycle.parent.mkdir(parents=True, exist_ok=True)
            lifecycle.write_text(json.dumps({"identity": {"pid": 4242}, "exitCode": -15}))
            if lifecycle_sink is not None:
                lifecycle_sink(lifecycle)
            raise subprocess.TimeoutExpired(args, 60)

        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command", side_effect=timeout_after_spawn):
            with self.assertRaises(subprocess.TimeoutExpired):
                producer.collect_worker_sample(
                    self.build, 0, self.fixture, self.root / "reports.json", self.plan,
                    800, 600, 1, self.root, {"PATH": os.environ.get("PATH", "")},
                    self.logs, self.attempts,
                )
        attempt = json.loads(next(self.attempts.glob("attempt-0-1.json")).read_text())
        self.assertIs(attempt["workerStarted"], True)
        self.assertIsNone(attempt["actualExit"])
        self.assertEqual(attempt["loadRatioAfter"], 0.1)

    def test_quiet_wait_uses_the_worker_load_limit(self) -> None:
        with patch.object(host_load, "start", side_effect=[host_load.Probe(0.3, 1.0, 1.0, 0, cpu_times(30.0, 70.0)),
                                                            host_load.Probe(0.25, 1.0, 2.0, 0, cpu_times(25.0, 75.0))]), \
             patch.object(time, "sleep") as sleep:
            self.assertEqual(producer.await_quiet().before, producer.MAX_WORKER_LOAD)
        sleep.assert_called_once_with(5)
        self.assertEqual(producer.MAX_WORKER_LOAD, 0.25)

    def test_condition_checkpoint_is_nonfinal_and_exclusive(self) -> None:
        folder = self.root / "condition"
        checkpoint = producer.write_condition_checkpoint(
            folder, {"fixture_sha256": "a" * 64}, {"formalAccepted": False},
            {"measurement_executed": True},
        )
        value = json.loads(Path(checkpoint["path"]).read_text())
        self.assertIs(value["formalAccepted"], False)
        self.assertIs(value["endpointValidated"], False)
        self.assertEqual(value["expected"]["fixture_sha256"], "a" * 64)
        self.assertEqual(value["result"]["formalAccepted"], False)
        self.assertTrue(value["manifest"]["measurement_executed"])
        with self.assertRaises(FileExistsError):
            producer.write_condition_checkpoint(
                folder, {"fixture_sha256": "b" * 64}, {}, {},
            )
