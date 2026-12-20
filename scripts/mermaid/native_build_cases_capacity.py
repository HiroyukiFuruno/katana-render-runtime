from __future__ import annotations
import time
import json
import subprocess

from pathlib import Path
from typing import cast
from unittest.mock import patch
import native_cli_build_bindings as bindings
import cargo_capacity_guard_native_cli_observation as guard
from cargo_capacity_guard import JsonObject
import produce_native_cli_build_receipt as producer
import produce_html_performance_evidence as owner
from native_build_cases_fixture import AdmissionFixture


class Capacity(AdmissionFixture):
    def test_capacity_preflight_is_no_child_guard_before_request_environment(self) -> None:
        target = self.root / "target"
        report = self._fresh_capacity_report(target, 1024)
        attempt, _lifecycle, binding = self._preflight_fixture("d", report)
        measured, observed = self._measured_sequence(attempt, [(report, 0, "")])
        original = measured

        def checked(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
            self.assertEqual(kwargs["check"], False)
            self.assertNotIn(guard.REQUEST_ENV, cast(dict[str, str], kwargs["env"]))
            return original(argv, **kwargs)

        with patch.object(owner, "_measurement_command", side_effect=checked):
                evidence = producer._capacity_preflight(cast(bindings.Bindings, binding), self.root, attempt)
        self.assertEqual(len(observed), 1)
        self.assertIn("--require-capacity", observed[0])
        self.assertNotIn("build", observed[0])
        self.assertEqual(evidence["actualExit"], 0)
        self.assertEqual(cast(JsonObject, evidence["report"])["cleanup_status"], "not-needed")
        self.assertIsNone(evidence["cleanupObservation"])
        self.assertIsNone(evidence["refreshObservation"])
        self.assertTrue((attempt / "capacity-preflight.json").is_file())

    def test_capacity_preflight_uses_epoch_clock_for_owner_interval(self) -> None:
        target = self.root / "target"
        report = self._fresh_capacity_report(target, 1024)
        attempt, _lifecycle, binding = self._preflight_fixture("k", report)
        measured, _calls = self._measured_sequence(attempt, [(report, 0, "")])
        epoch_ns = [1_793_106_260_504_587_000, 1_793_106_260_742_883_000]

        with (
            patch.object(time, "time_ns", side_effect=epoch_ns) as clock,
            patch.object(time, "monotonic_ns", side_effect=AssertionError("monotonic clock used")),
            patch.object(owner, "_measurement_command", side_effect=measured),
        ):
            evidence = producer._capacity_preflight(cast(bindings.Bindings, binding), self.root, attempt)

        self.assertEqual(evidence["startedNs"], str(epoch_ns[0]))
        self.assertEqual(evidence["endedNs"], str(epoch_ns[1]))
        self.assertEqual(clock.call_count, 2)

    def test_capacity_preflight_reobserves_once_after_cleanup_and_preserves_both_runs(self) -> None:
        target = self.root / "target"
        policy = guard.policy(target)
        threshold = cast(int, policy["baseline_bytes"]) * cast(int, policy["factor"])
        initial = self._cleanup_capacity_report(target, threshold + 1000, threshold - 1000)
        fresh = self._fresh_capacity_report(target, threshold - 1000)
        attempt, _lifecycle, binding = self._preflight_fixture("h", initial)
        measured, calls = self._measured_sequence(attempt, [(initial, 0, "stderr-0"), (fresh, 0, "stderr-1")])

        with patch.object(owner, "_measurement_command", side_effect=measured):
            evidence = producer._capacity_preflight(cast(bindings.Bindings, binding), self.root, attempt)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], calls[1])
        self.assertEqual(cast(JsonObject, evidence["report"])["current_bytes"], threshold - 1000)
        cleanup = json.loads((attempt / "capacity-preflight-cleanup-observation.json").read_text())
        refresh = json.loads((attempt / "capacity-preflight-refresh-observation.json").read_text())
        self.assertEqual(cleanup["actualExit"], 0)
        self.assertEqual(cleanup["report"]["current_bytes"], threshold + 1000)
        self.assertEqual(cleanup["report"]["post_clean_bytes"], threshold - 1000)
        self.assertEqual(guard.file_record(self._sequence_stdout(attempt, 0)), cleanup["stdout"])
        self.assertEqual(guard.file_record(self._sequence_stdout(attempt, 1)), evidence["stdout"])
        self.assertEqual(evidence["cleanupObservation"], guard.file_record(
            attempt / "capacity-preflight-cleanup-observation.json"))
        self.assertEqual(evidence["refreshObservation"], guard.file_record(
            attempt / "capacity-preflight-refresh-observation.json"))
        self.assertEqual(guard.file_record(self._sequence_stdout(attempt, 1)), refresh["stdout"])
        self.assertEqual(cleanup["actualExit"], 0)
        self.assertEqual(evidence["actualExit"], 0)

    def test_capacity_preflight_rejects_second_cleanup_or_invalid_fresh_report(self) -> None:
        target = self.root / "target"
        policy = guard.policy(target)
        threshold = cast(int, policy["baseline_bytes"]) * cast(int, policy["factor"])
        initial = self._cleanup_capacity_report(target, threshold + 1000, threshold - 1000)
        missing_clean_status = self._fresh_capacity_report(target, threshold - 1000)
        del missing_clean_status["cleanup_status"]
        negative_cases = [
            (initial, {**self._fresh_capacity_report(target, threshold - 1000),
                       "removed": ["second cleanup"]}, 2),
            (initial, {**self._fresh_capacity_report(target, threshold - 1000),
                       "cleanup_attempts": [{"attempt": 1}]}, 2),
            (initial, self._fresh_capacity_report(target, threshold + 1000), 2),
            (initial, {**self._fresh_capacity_report(target, threshold - 1000),
                       "metric_available": False}, 2),
            (initial, missing_clean_status, 2),
            ({key: value for key, value in self._fresh_capacity_report(target, threshold - 1000).items()
              if key != "cleanup_status"}, None, 1),
            ({**initial, "cleanup_status": "failed"}, None, 1),
            ({**initial, "cleanup_status": "dry-run"}, None, 1),
            ({**initial, "cleanup_status": "unexpected"}, None, 1),
        ]
        for index, (first, fresh, expected_calls) in enumerate(negative_cases):
            with self.subTest(case=index):
                attempt, _lifecycle, binding = self._preflight_fixture(str(index + 1), first)
                sequence = [(first, 0, "")]
                if fresh is not None:
                    sequence.append((fresh, 0, ""))
                measured, calls = self._measured_sequence(attempt, sequence)

                with patch.object(owner, "_measurement_command", side_effect=measured):
                    with self.assertRaises(RuntimeError):
                        producer._capacity_preflight(cast(bindings.Bindings, binding), self.root, attempt)
                self.assertEqual(len(calls), expected_calls)
                self.assertTrue((attempt / "capacity-preflight-cleanup-observation.json").is_file())
                first_sidecar = json.loads(
                    (attempt / "capacity-preflight-cleanup-observation.json").read_text()
                )
                self.assertEqual(first_sidecar["actualExit"], 0)
                self.assertEqual(guard.file_record(
                    Path(first_sidecar["stdout"]["path"])), first_sidecar["stdout"])
                if fresh is not None:
                    self.assertTrue((attempt / "capacity-preflight-refresh-observation.json").is_file())
                    fresh_sidecar = json.loads(
                        (attempt / "capacity-preflight-refresh-observation.json").read_text()
                    )
                    self.assertEqual(fresh_sidecar["actualExit"], 0)
                    self.assertEqual(guard.file_record(
                        Path(fresh_sidecar["stdout"]["path"])), fresh_sidecar["stdout"])
