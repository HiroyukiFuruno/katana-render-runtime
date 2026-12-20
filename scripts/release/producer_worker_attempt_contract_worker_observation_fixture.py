from __future__ import annotations

import json
import os
import subprocess
from typing import cast
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from collections.abc import Callable
from collections.abc import Mapping
from collections.abc import Sequence
from html_performance_host_load_test_support import cpu_times
import produce_html_performance_evidence as typed_producer
import html_performance_host_load as host_load
import verify_html_performance_evidence as gate
from producer_gate_fixture import producer


class WorkerObservationFixture(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.binary = self.root / "worker"
        self.binary.write_bytes(b"frozen worker")
        self.build = typed_producer.ArmBuildResult([], self.binary, gate.sha256(self.binary), {}, [])
        self.fixture = self.root / "input.html"
        self.fixture.write_text("<p>fixture</p>")
        self.plan = self.root / "plan.json"
        self.plan.write_text("{}")
        self.logs = self.root / "raw"
        self.attempts = self.root / "attempts"
        self.viewport: typed_producer.Viewport = {"width": 800, "height": 600, "scale": 1}

    def command_result(
        self, *, returncode: int = 0, mutate_binary: bool = False,
        elapsed_ms: float = 1.0, closed: bool = False,
        stderr: bytes = b"worker stderr",
    ) -> Callable[..., subprocess.CompletedProcess[bytes]]:
        def execute(
            args: Sequence[str], *, role: str,
            log_directory: Path, cwd: Path | None = None,
            env: Mapping[str, str] | None = None, check: bool = True,
            lifecycle_sink: Callable[[Path], None] | None = None,
        ) -> subprocess.CompletedProcess[bytes]:
            self.assertEqual(role, "worker")
            self.assertIs(check, False)
            if mutate_binary:
                self.binary.write_bytes(b"changed worker")
            log_directory.mkdir(parents=True, exist_ok=True)
            lifecycle = log_directory / f"worker-{len(list(log_directory.glob('worker-*.json')))}.json"
            payload = json.dumps({"sample": int(args[2]), "viewport": self.viewport,
                                  "elapsed_ms": elapsed_ms}).encode()
            stdout_path, stderr_path = log_directory / "stdout.raw", log_directory / "stderr.raw"
            stdout_path.write_bytes(payload)
            stderr_path.write_bytes(stderr)
            lifecycle_value = {"role": "worker", "argv": list(args), "exitCode": returncode,
                "raw": [{"path": str(stdout_path), "sha256": gate.sha256(stdout_path)},
                        {"path": str(stderr_path), "sha256": gate.sha256(stderr_path)}]}
            if closed:
                lifecycle_value.update({"identity": {"pid": 4242}, "groupClosed": True,
                    "rawFdsClosed": True, "failure": None, "cleanupFailure": None})
            lifecycle.write_text(json.dumps(lifecycle_value))
            if lifecycle_sink is not None:
                lifecycle_sink(lifecycle)
            return subprocess.CompletedProcess(args, returncode, payload, stderr)
        return execute

    def _collect_failed_worker_sample(
        self, *, returncode: int, closed: bool,
        stderr: bytes = b"worker stderr",
    ) -> tuple[list[gate.JsonObject], subprocess.CalledProcessError]:
        failures: list[gate.JsonObject] = []
        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command",
                          side_effect=self.command_result(returncode=returncode, closed=closed,
                                                          stderr=stderr)):
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                producer.collect_worker_sample(
                    self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                    self.root, {"PATH": os.environ.get("PATH", "")}, self.logs, self.attempts,
                    failures.extend,
                )
        return failures, caught.exception

    def _known_navigation_expected(self) -> typed_producer.ExpectedPerformance:
        baseline = "reference-parent-371274ed"
        return cast(typed_producer.ExpectedPerformance, {
            "referenceParent": {"role": baseline, "referenceKind": "correct-parent-source",
                                "publishedSdk": False, "armId": baseline},
            "catalogCondition": {"condition_id": "navigation/top/1280x900@1",
                                 "operation_kind": "navigation-pointer-click"},
            "arms": {baseline: {"binary_sha256": self.build.binary_sha256}},
        })

    def _known_navigation_failure(self, *, closed: bool = True) -> tuple[
        list[gate.JsonObject], subprocess.CalledProcessError,
        typed_producer.ExpectedPerformance,
    ]:
        expected = self._known_navigation_expected()
        fragment = "#a"
        stderr = (f'Error: RuntimeFailure {{ error: "navigation is not allowed: {fragment}" }}'
                  ).encode()
        failures, error = self._collect_failed_worker_sample(
            returncode=1, closed=closed, stderr=stderr,
        )
        return failures, error, expected

    def _condition_case(
        self,
    ) -> tuple[typed_producer.ArmBuildResult, Path, typed_producer.FilePin,
               dict[str, typed_producer.ArmPin], typed_producer.ExpectedPerformance,
               gate.JsonObject]:
        candidate_binary = self.root / "candidate-worker"
        candidate_binary.write_bytes(b"candidate worker")
        candidate_build = typed_producer.ArmBuildResult(
            [], candidate_binary, gate.sha256(candidate_binary), {}, [])
        snapshot: typed_producer.FilePin = {
            "path": str(self.plan), "sha256": gate.sha256(self.plan)}
        artifact: typed_producer.FilePin = {
            "path": str(self.plan), "sha256": gate.sha256(self.plan)}
        arms: dict[str, typed_producer.ArmPin] = {
            "baseline-0.4.23": {
                "binary_sha256": self.build.binary_sha256,
                "source_snapshot_sha256": snapshot["sha256"],
                "lock_sha256": gate.LOCK_SHA, "build_artifact_ref": artifact,
            },
            "candidate": {
                "binary_sha256": candidate_build.binary_sha256,
                "source_snapshot_sha256": snapshot["sha256"],
                "lock_sha256": gate.LOCK_SHA, "build_artifact_ref": artifact,
            },
        }
        expected: typed_producer.ExpectedPerformance = {
            "fixture_sha256": gate.sha256(self.fixture),
            "operation_plan_sha256": gate.sha256(self.plan),
            "operation": "test", "expected_dom_state_sha256": gate.sha256(self.plan),
            "viewport": self.viewport,
            "provenance": {"rustc": "rustc", "cargo": "cargo",
                            "environment_sha256": "e" * 64},
            "arms": arms, "reportPins": [], "operationPlanRef": artifact,
            "domStateRef": artifact,
        }
        return (candidate_build, candidate_binary, snapshot, arms, expected,
                {"catalog": False})
