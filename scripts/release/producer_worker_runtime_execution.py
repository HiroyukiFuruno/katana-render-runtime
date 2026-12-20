from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from html_performance_host_load_test_support import cpu_times
import produce_html_performance_evidence as typed_producer
import html_performance_host_load as host_load
import verify_html_performance_evidence as gate
from producer_gate_fixture import producer


class WorkerRuntimeExecutionTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.worker = self.root / "worker"
        self.worker.write_text("#!/bin/sh\nprintf 'sample'\n")
        self.worker.chmod(0o755)
        self.environment = {"PATH": os.environ.get("PATH", ""), "PRIVATE_VALUE": "do-not-export"}
        self.environment.update({key: "metadata-value" for key in producer.WORKER_METADATA_KEYS})

    def invoke(self, *, capture: bool = True) -> tuple[list[gate.JsonObject], list[Path]]:
        observations: list[gate.JsonObject] = []
        lifecycles: list[Path] = []
        if capture:
            producer._measurement_command([str(self.worker)], role="worker", log_directory=self.root / "logs",
                cwd=self.root, env=self.environment, lifecycle_sink=lifecycles.append,
                runtime_execution_sink=observations.append)
        else:
            producer._measurement_command([str(self.worker)], role="worker", log_directory=self.root / "logs",
                cwd=self.root, env=self.environment, lifecycle_sink=lifecycles.append)
        return observations, lifecycles

    def test_runtime_record_is_bound_to_real_process_and_hides_environment_values(self) -> None:
        observations, lifecycles = self.invoke()
        self.assertEqual(len(observations), 1)
        record = observations[0]
        lifecycle = gate.read_json(lifecycles[0])
        self.assertEqual(lifecycle["runtimeExecution"], record)
        self.assertEqual(gate._array(lifecycle["argv"], "lifecycle argv")[0], str(self.worker))
        self.assertEqual(record["binaryIdentityBefore"], record["binaryIdentityAfter"])
        identity = gate._object(record["binaryIdentityBefore"], "worker identity")
        self.assertEqual(identity["sha256"], gate.sha256(self.worker))
        self.assertEqual(identity["inode"], self.worker.stat().st_ino)
        self.assertEqual(record["actualEnvironmentSha256"], producer._environment_sha256(self.environment))
        self.assertEqual(record["metadataKeys"], sorted(producer.WORKER_METADATA_KEYS))
        self.assertNotIn("do-not-export", json.dumps(record))
        self.assertNotIn("metadata-value", json.dumps(record))
        changed = {**self.environment, "PRIVATE_VALUE": "changed"}
        self.assertNotEqual(producer._worker_environment_projection(changed)["nonMetadataEnvironmentSha256"],
                            record["nonMetadataEnvironmentSha256"])
        changed = {**self.environment, "KRR_PERF_RUSTC": "changed"}
        self.assertNotEqual(producer._worker_environment_projection(changed)["metadataValuesSha256"],
                            record["metadataValuesSha256"])

    def test_old_lifecycle_is_unchanged_and_missing_metadata_rejected(self) -> None:
        records, lifecycles = self.invoke(capture=False)
        self.assertEqual(records, [])
        self.assertNotIn("runtimeExecution", gate.read_json(lifecycles[0]))
        del self.environment["KRR_PERF_LOCK_PATH"]
        with self.assertRaisesRegex(ValueError, "metadata environment is incomplete"):
            self.invoke()

    def test_attempt_binds_the_same_runtime_evidence_to_its_lifecycle(self) -> None:
        build = typed_producer.ArmBuildResult([], self.worker, gate.sha256(self.worker), {}, [])
        probe = host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))
        with patch.object(producer, "await_quiet", return_value=probe), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))):
            observed = producer.observe_worker_attempt(build, 0, 1, self.root / "fixture",
                self.root / "report", self.root / "plan", 800, 600, 1, self.root,
                self.environment, self.root / "logs", capture_runtime_execution=True)
        self.assertIsNone(observed.error)
        runtime = gate._object(observed.record.get("runtimeExecution"), "runtime evidence")
        lifecycle_pin = gate._object(observed.record.get("lifecycle"), "lifecycle pin")
        lifecycle = gate.read_json(Path(gate._text(lifecycle_pin.get("path"), "lifecycle path")))
        self.assertEqual(lifecycle["runtimeExecution"], runtime)
        self.assertEqual(runtime["schema"], "krr-html-worker-runtime-execution-v1")

    def test_changed_executable_during_process_preserves_failed_lifecycle_and_exit(self) -> None:
        self.worker.write_text("#!/bin/sh\nprintf x >> \"$0\"\nexit 0\n")
        lifecycles: list[Path] = []
        observations: list[gate.JsonObject] = []
        with self.assertRaisesRegex(ValueError, "worker runtime identity changed"):
            producer._measurement_command([str(self.worker)], role="worker", log_directory=self.root / "logs",
                cwd=self.root, env=self.environment, lifecycle_sink=lifecycles.append,
                runtime_execution_sink=observations.append)
        self.assertEqual(len(lifecycles), 1)
        self.assertEqual(len(observations), 1)
        lifecycle = gate.read_json(lifecycles[0])
        self.assertEqual(lifecycle["exitCode"], 0)
        self.assertTrue(lifecycle["groupClosed"])
        self.assertTrue(lifecycle["rawFdsClosed"])
        self.assertEqual(lifecycle["runtimeExecution"], observations[0])
        self.assertEqual(observations[0]["observationErrorType"], "ValueError")
        self.assertNotEqual(observations[0]["binaryIdentityBefore"], observations[0]["binaryIdentityAfter"])

    def test_runtime_observation_failure_retains_attempt_exit_zero(self) -> None:
        build = typed_producer.ArmBuildResult([], self.worker, gate.sha256(self.worker), {}, [])
        probe = host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))
        original = producer._worker_runtime_identity
        calls = 0
        def identity(path: str) -> gate.JsonObject:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("post-observation failed")
            return original(path)
        with patch.object(producer, "await_quiet", return_value=probe), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_worker_runtime_identity", side_effect=identity):
            observed = producer.observe_worker_attempt(build, 0, 1, self.root / "fixture",
                self.root / "report", self.root / "plan", 800, 600, 1, self.root,
                self.environment, self.root / "logs", capture_runtime_execution=True)
        self.assertIsInstance(observed.error, OSError)
        self.assertIs(observed.record["accepted"], False)
        self.assertEqual(observed.record["actualExit"], 0)
        evidence = gate._object(observed.record["runtimeExecution"], "runtime execution")
        self.assertIsNotNone(evidence["binaryIdentityBefore"])
        self.assertIsNone(evidence["binaryIdentityAfter"])
        self.assertEqual(evidence["observationErrorType"], "OSError")
        lifecycle_pin = gate._object(observed.record["lifecycle"], "lifecycle pin")
        lifecycle = gate.read_json(Path(gate._text(lifecycle_pin["path"], "lifecycle path")))
        self.assertEqual(lifecycle["exitCode"], 0)
        self.assertEqual(lifecycle["runtimeExecution"], evidence)
