from __future__ import annotations

from contextlib import nullcontext
from typing import cast
from unittest.mock import patch
from html_performance_host_load_test_support import cpu_times
import produce_html_performance_evidence as typed_producer
import html_performance_host_load as host_load
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_html_performance_batch_unit_tests_fixture import HtmlPerformanceBatchUnitTestsFixture
from producer_gate_fixture import producer


class HtmlPerformanceBatchUnitTestsFixedResumeRevalidatesAttemptsCases(HtmlPerformanceBatchUnitTestsFixture):
    def test_fixed_resume_revalidates_attempts_after_origin(self) -> None:
        batch, _ = self.create_batch(condition_ids=("case-a",), fixed_epoch_fixture=True)
        origin: typed_producer.FixedEpochContextInput = {
            "directory": self.root, "manifest_sha256": "1" * 64,
            "artifact_path": "artifact", "artifact_sha256": "2" * 64,
            "head": "a" * 40, "workers": {},
        }
        with patch.object(producer, "_resume_fixed_source_pins") as select, \
             patch_evidence(gate, "committed_records", return_value={}), \
             patch_evidence(gate, "current_source", side_effect=AssertionError("current source")), \
             patch_evidence(gate, "validate_expected_builds", return_value={}) as builds, \
             patch_evidence(gate, "validate_attempt") as attempt, \
             patch.object(producer, "_verify_completed_host_load") as host:
            producer.load_closed_batch(batch, self.root, fixed_epoch=origin)
            select.assert_called_once()
            builds.assert_called_once()
            attempt.assert_called_once()
            host.assert_called_once()
            self.assertIsNone(attempt.call_args.kwargs["shared_source"])
            self.assertEqual(attempt.call_args.kwargs["reuse_context"].eligible_head, "a" * 40)
            select.side_effect = ValueError("origin rejected")
            builds.reset_mock()
            attempt.reset_mock()
            host.reset_mock()
            with self.assertRaisesRegex(ValueError, "origin rejected"):
                producer.load_closed_batch(batch, self.root, fixed_epoch=origin)
            builds.assert_not_called()
            attempt.assert_not_called()
            host.assert_not_called()

    def test_fixed_empty_closed_batch_preserves_program_origin(self) -> None:
        directory = self.root / "empty-fixed"
        source = producer.write(directory / "source.json", {"head": "a" * 40})
        before = producer.write(directory / "before.json", {})
        end = producer.write(directory / "end.json", {})
        epoch_context = producer.write(directory / "epoch.json", {"programSource": {"head": "b" * 40}})
        artifacts = {role: producer.write(directory / (role + ".json"), {"role": role})
                     for role in ("baseline", "candidate")}
        bundle_path = directory / "bundle"
        producer.write_transport_bundle(bundle_path, "a" * 40,
                                        [source, before, end, epoch_context, *artifacts.values()], [])
        producer.write_batch_receipt(directory, head="a" * 40, source_before=source, source_end=source,
            context_before=before, context_end=end, build_artifacts=artifacts, build_pins=[],
            condition_ids=[], complete_condition_ids=[], policy_accepted=True, attempts=[],
            bundle=bundle_path, epoch_context=epoch_context)
        origin: typed_producer.FixedEpochContextInput = {
            "directory": directory, "manifest_sha256": "1" * 64, "artifact_path": "candidate",
            "artifact_sha256": "2" * 64, "head": "a" * 40, "workers": {},
        }
        with patch.object(producer, "_resume_fixed_source_pins") as authenticate:
            receipt, _, attempts = producer.load_closed_batch(directory, self.root, fixed_epoch=origin)
            self.assertEqual(receipt["epochContextRef"], epoch_context)
            self.assertEqual(attempts, [])
            authenticate.assert_called_once()
            authenticate.side_effect = ValueError("origin differs")
            with self.assertRaisesRegex(ValueError, "origin differs"):
                producer.load_closed_batch(directory, self.root, fixed_epoch=origin)

    def test_resume_requires_original_context_at_both_boundaries(self) -> None:
        batch, bundle_path = self.create_batch(condition_ids=())
        receipt = gate.read_json(batch / "batch-receipt.json")
        bundle = gate.Bundle(bundle_path)
        source = bundle.json(gate._object(receipt["source"], "source refs")["before"])
        stable = cast(typed_producer.ContextSnapshot, {"stable": True})
        changed = cast(typed_producer.ContextSnapshot, {"stable": False})
        for before, after, error in (
            (stable, stable, None),
            (changed, stable, "resume context-before differs"),
            (stable, changed, "resume context-end differs"),
        ):
            with self.subTest(error=error):
                expectation = self.assertRaisesRegex(ValueError, error) if error else nullcontext()
                with expectation:
                    producer._validate_resume_batch(
                        receipt, bundle, [], head="a" * 40,
                        source=source, before_context=before,
                        after_context=after, arms={},
                    )

    def test_resume_rejects_old_or_modified_worker_load_before_measurement(self) -> None:
        valid = {"schema": "krr-host-cpu-busy-v1", "method": "psutil.cpu_times_percent",
                 "version": "7.2.2", "sampleIntervalSeconds": host_load.INTERVAL_SECONDS,
                 "intervalBeforeSeconds": host_load.INTERVAL_SECONDS, "intervalDuringSeconds": 1.0,
                 "cpuTimesBefore": cpu_times(10.0, 90.0),
                 "cpuTimesDuring": cpu_times(10.0, 90.0)}
        for index, tag in enumerate((valid, None, {**valid, "method": "loadavg"},
                                     {**valid, "intervalDuringSeconds": 0.0})):
            with self.subTest(index=index):
                root = self.root / f"cpu-resume-{index}"
                worker: gate.JsonObject = {"accepted": True, "loadRatioBefore": 0.1, "loadRatioAfter": 0.1}
                if tag is not None:
                    worker["hostLoad"] = tag
                pin = producer.write(root / "attempt.json", worker)
                manifest = producer.write(root / "manifest.json", {
                    "order": [{"workerAttempts": [{**worker, "attemptRecord": pin}]}],
                })
                bundle_path = root / "bundle"
                producer.write_transport_bundle(bundle_path, "a" * 40, [pin, manifest], [])
                bundle = gate.Bundle(bundle_path)
                attempt = {"pairManifest": manifest}
                expectation = nullcontext() if index == 0 else self.assertRaises(ValueError)
                with expectation:
                    producer._require_cpu_busy_resume(bundle, [attempt])

    def test_resume_retains_unobserved_retry_and_later_valid_worker(self) -> None:
        root = self.root / "cpu-resume-retry"
        tag: gate.JsonObject = {"schema": "krr-host-cpu-busy-v1", "method": "psutil.cpu_times_percent",
            "version": "7.2.2", "sampleIntervalSeconds": host_load.INTERVAL_SECONDS,
            "intervalBeforeSeconds": host_load.INTERVAL_SECONDS,
            "cpuTimesBefore": cpu_times(10.0, 90.0)}
        rows: list[gate.JsonObject] = [
            {"accepted": False, "reason": "host load observation unavailable", "loadRatioBefore": 0.1,
             "loadRatioAfter": None, "hostLoad": {**tag, "intervalDuringSeconds": 1.0,
                                                     "cpuTimesDuring": cpu_times(0.0, 0.0)}},
            {"accepted": True, "loadRatioBefore": 0.1, "loadRatioAfter": 0.1,
             "hostLoad": {**tag, "intervalDuringSeconds": 1.0,
                          "cpuTimesDuring": cpu_times(10.0, 90.0)}},
        ]
        pins = [producer.write(root / f"attempt-{index}.json", row) for index, row in enumerate(rows)]
        manifest = producer.write(root / "manifest.json", {
            "order": [{"workerAttempts": [{**row, "attemptRecord": pin}
                                          for row, pin in zip(rows, pins, strict=True)]}],
        })
        bundle_path = root / "bundle"
        producer.write_transport_bundle(bundle_path, "a" * 40, [*pins, manifest], [])
        producer._require_cpu_busy_resume(gate.Bundle(bundle_path), [{"pairManifest": manifest}])
