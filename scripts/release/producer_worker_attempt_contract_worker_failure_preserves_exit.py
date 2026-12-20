from __future__ import annotations

import copy
import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch
from html_performance_host_load_test_support import cpu_times
import produce_html_performance_evidence as typed_producer
import html_performance_host_load as host_load
import html_performance_reference as reference
import verify_html_performance_evidence as gate
from producer_worker_attempt_contract_test_fixture import WorkerAttemptContractTestFixture
from producer_gate_fixture import producer


class WorkerAttemptContractTestWorkerFailurePreservesExitCases(WorkerAttemptContractTestFixture):
    def test_worker_failure_preserves_exit_and_is_not_retried(self) -> None:
        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command",
                          side_effect=self.command_result(returncode=7)) as run:
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                producer.collect_worker_sample(
                    self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                    self.root, {"PATH": os.environ.get("PATH", "")}, self.logs, self.attempts,
                )
        self.assertEqual(caught.exception.returncode, 7)
        self.assertEqual(caught.exception.output, json.dumps({
            "sample": 0, "viewport": self.viewport, "elapsed_ms": 1.0,
        }).encode())
        self.assertEqual(caught.exception.stderr, b"worker stderr")
        self.assertEqual(len(run.call_args_list), 1)
        attempt = json.loads(next(self.attempts.glob("*.json")).read_text())
        self.assertEqual(attempt["actualExit"], 7)
        self.assertIs(attempt["accepted"], False)

    def test_closed_baseline_failure_can_continue_without_a_sample(self) -> None:
        failures, error, expected = self._known_navigation_failure()
        self.assertTrue(producer._worker_failure_can_continue("baseline", failures, error,
                                                              expected))
        self.assertEqual(len(failures), 1)
        self.assertIs(failures[0]["accepted"], False)
        self.assertEqual(failures[0]["actualExit"], 1)

    def test_incomplete_baseline_failure_is_not_treated_as_candidate_success(self) -> None:
        failures, error, expected = self._known_navigation_failure()
        self.assertFalse(producer._worker_failure_can_continue("candidate", failures, error,
                                                               expected))

    def test_only_exact_fragment_refusal_is_noncomparable(self) -> None:
        failures, error, expected = self._known_navigation_failure()
        wrong_fragment = copy.copy(error)
        wrong_fragment.stderr = b'navigation is not allowed: #other\n'
        self.assertFalse(producer._worker_failure_can_continue(
            "baseline", failures, wrong_fragment, expected,
        ))
        wrong_condition = copy.deepcopy(expected)
        wrong_condition["catalogCondition"]["condition_id"] = (
            "navigation/top/other@1"
        )
        self.assertFalse(producer._worker_failure_can_continue(
            "baseline", failures, error, wrong_condition,
        ))

    def test_closed_baseline_failure_keeps_attempt_pin_for_transport(self) -> None:
        failures: list[gate.JsonObject] = []
        with patch.object(producer, "await_quiet", return_value=host_load.Probe(0.1, 1.0, 1.0, 0, cpu_times(10.0, 90.0))), \
             patch.object(host_load, "finish", return_value=(0.1, 1.0, cpu_times(10.0, 90.0))), \
             patch.object(producer, "_measurement_command",
                          side_effect=self.command_result(returncode=7, closed=True)):
            with self.assertRaises(subprocess.CalledProcessError):
                producer.collect_worker_sample(
                    self.build, 0, self.fixture, self.root / "reports.json", self.plan, 800, 600, 1,
                    self.root, {"PATH": os.environ.get("PATH", "")}, self.logs, self.attempts,
                    failures.extend,
                )
        pins: list[typed_producer.FilePin] = []
        producer._append_worker_attempt_pins(pins, failures)
        self.assertEqual(len(pins), 1)
        self.assertTrue(Path(pins[0]["path"]).is_file())

    def test_baseline_failure_with_unknown_closure_fails_closed(self) -> None:
        failures, error, expected = self._known_navigation_failure(closed=False)
        self.assertFalse(producer._worker_failure_can_continue("baseline", failures, error,
                                                               expected))

    def test_signal_terminated_baseline_failure_fails_closed(self) -> None:
        failures, error = self._collect_failed_worker_sample(returncode=-15, closed=True)
        self.assertFalse(producer._worker_failure_can_continue("baseline", failures, error,
                                                               self._known_navigation_expected()))

    def test_worker_report_uses_each_arm_source_and_lock_pins(self) -> None:
        candidate_build, _, _, _, expected, row = self._condition_case()
        parent = reference.ReferenceParentProof(
            reference.REFERENCE_ROLE, "candidate", "3" * 40, "a" * 64,
            self.build.binary_sha256, reference.PARENT_LOCK_SHA256,
            "d" * 64, "e" * 64, "f" * 64, (), self.root / "parent-build.json", self.binary,
        )
        artifact: typed_producer.FilePin = {
            "path": str(self.plan), "sha256": gate.sha256(self.plan)}
        arms = producer.expected_arm_pins(
            {"baseline": self.build, "candidate": candidate_build}, "c" * 64,
            {"baseline": artifact, "candidate": artifact}, reference_parent=parent,
            reference_contract=reference.reference_parent_contract(parent),
        )
        expected["arms"] = arms
        samples = [self._worker_report_sample(expected)]
        for arm, pins in arms.items():
            report = producer._build_worker_report(
                expected, row, arms, arm, 0, self.viewport, samples, None,
            )
            provenance = gate._object(report["provenance"], "worker provenance")
            self.assertEqual(provenance["source_snapshot_sha256"], pins["source_snapshot_sha256"])
            self.assertEqual(provenance["deps_lock_sha256"], pins["lock_sha256"])
            gate._validate_report(report, dict(expected))
            for key in ("source_snapshot_sha256", "deps_lock_sha256"):
                mutated = copy.deepcopy(report)
                gate._object(mutated["provenance"], "worker provenance")[key] = "0" * 64
                with self.subTest(arm=arm, key=key), self.assertRaisesRegex(
                    ValueError, f"{arm} provenance mismatch for {key}"
                ):
                    gate._validate_report(mutated, dict(expected))

    def test_condition_collection_rejects_unknown_baseline_failure_before_candidates(self) -> None:
        candidate_build, candidate_binary, snapshot, arms, expected, row = self._condition_case()
        calls = {"baseline": 0, "candidate": 0}

        def collect_sample(
            build: typed_producer.ArmBuildResult, *_args: object,
            **_kwargs: object,
        ) -> tuple[gate.JsonObject, dict[str, float], list[gate.JsonObject]]:
            if build is self.build:
                calls["baseline"] += 1
            else:
                calls["candidate"] += 1
            raise subprocess.CalledProcessError(7, ["worker"])

        with patch.object(producer, "collect_worker_sample", side_effect=collect_sample):
            self._assert_collection_raises(
                subprocess.CalledProcessError, folder=self.root / "condition",
                candidate=candidate_build, candidate_binary=candidate_binary,
                snapshot=snapshot, arms=arms, expected=expected, row=row,
            )
        self.assertEqual(calls, {"baseline": 1, "candidate": 0})
