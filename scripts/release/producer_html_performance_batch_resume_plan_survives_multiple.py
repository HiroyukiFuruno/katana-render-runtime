from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import html_performance_remote_evidence as remote_evidence
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_html_performance_batch_unit_tests_fixture import HtmlPerformanceBatchUnitTestsFixture
from producer_gate_fixture import producer


class HtmlPerformanceBatchUnitTestsResumePlanSurvivesMultipleCases(HtmlPerformanceBatchUnitTestsFixture):
    def test_resume_plan_survives_multiple_closed_batches_without_repinning(self) -> None:
        condition = "async/expected-state/1280x900@1"
        label = "async_expected-state_1280x900_1"
        plan: gate.JsonObject = {"conditionId": condition, "operationStream": []}
        original = producer.write(self.root / "fresh/conditions" / label / "operation-plan.json", plan)
        rows: list[gate.JsonObject] = [{**original, "exists": True}]
        bundle, receipt = self.closed_plan_batch(self.root / "fresh", rows, [original])
        for batch in ("resume-one", "resume-two"):
            old_path, old_plan, pin = producer._resume_condition_plan(bundle, receipt, condition, plan)
            self.assertEqual(pin, original)
            self.assertEqual(old_path, Path(original["path"]))
            self.assertEqual(old_plan, plan)
            bundle, receipt = self.closed_plan_batch(self.root / batch, rows, [original])
        old_path, _, pin = producer._resume_condition_plan(bundle, receipt, condition, plan)
        self.assertEqual((old_path, pin), (Path(original["path"]), original))

    def test_resume_plan_rejects_missing_duplicate_and_changed_inputs(self) -> None:
        condition = "case/state/1280x900@1"
        label = "case_state_1280x900_1"
        plan: gate.JsonObject = {"conditionId": condition, "operationStream": []}
        for case in ("missing", "duplicate", "unavailable", "content", "tampered",
                     "sha", "bundle-missing", "wrong-condition"):
            with self.subTest(case=case):
                directory = self.root / case
                stored: gate.JsonObject = ({**plan, "conditionId": "another"}
                                           if case == "wrong-condition" else plan)
                original = producer.write(directory / "origin/conditions" / label / "operation-plan.json", stored)
                row: gate.JsonObject = {**original, "exists": case != "unavailable"}
                if case == "sha":
                    row["sha256"] = "0" * 64
                rows = [] if case == "missing" else [row, row] if case == "duplicate" else [row]
                pins = [] if case == "bundle-missing" else [original]
                bundle, receipt = self.closed_plan_batch(directory / "batch", rows, pins)
                if case == "tampered":
                    Path(original["path"]).write_text("changed", encoding="utf-8")
                current: gate.JsonObject = ({**plan, "operationStream": ["changed"]}
                                            if case == "content" else plan)
                with self.assertRaises(ValueError):
                    producer._resume_condition_plan(bundle, receipt, condition, current)

    def test_legacy_resume_keeps_original_build_source_before_pin(self) -> None:
        initial: gate.JsonObject = {"head": "a" * 40, "files": []}
        original = producer.write(self.root / "old/source-before.json", initial)
        endpoint = producer.write(self.root / "prior-resume/source-before.json", initial)
        artifact = producer.write(self.root / "old/build-artifact.json", {"sourceBeforeRef": original})
        bundle, receipt = self.resume_context_fixture(self.root / "old", [], [original, endpoint, artifact])
        receipt["buildArtifacts"] = {"candidate": artifact}
        receipt["source"] = {"before": endpoint}
        binding_path = self.root / "capacity"
        binding = producer.CapacityBinding(binding_path, "b" * 64, binding_path, "c" * 64,
                                           binding_path, "d" * 64, ())
        output = self.root / "new"
        with patch_evidence(gate, "current_source", return_value={}):
            inputs = producer.write_build_source_inputs(
                self.root, output, initial, binding, legacy_resume=(bundle, receipt),
            )
        self.assertEqual(inputs.source_before, original)
        self.assertEqual(gate.read_json(Path(inputs.capacity_input["path"]))["sourceBeforeRef"], original)
        self.assertFalse((output / "source-before.json").exists())
        with self.assertRaisesRegex(ValueError, "resume candidate source before differs"):
            producer._resume_legacy_source_before(bundle, receipt, {**initial, "head": "e" * 40})
        Path(original["path"]).write_text("tampered")
        with self.assertRaisesRegex(ValueError, "SHA256 differs"):
            producer._resume_legacy_source_before(bundle, receipt, initial)

    def test_resume_reuses_context_snapshot_across_output_directories(self) -> None:
        old = producer.write(self.root / "old/shared-source-snapshot.json", {"records": []})
        new = producer.write(self.root / "new/shared-source-snapshot.json", {"records": []})
        artifact = producer.write(self.root / "old/build-artifact.json", {"sourceSnapshotRef": old})
        bundle, receipt = self.resume_context_fixture(
            self.root / "old", [{**old, "exists": True}], [old, artifact],
        )
        receipt["buildArtifacts"] = {"candidate": artifact}
        role = producer._resume_candidate_snapshot_pin(bundle, receipt)
        selected = producer._resume_context_pin(bundle, receipt, new, role)
        self.assertEqual(selected, old)
        self.assertNotEqual(selected["path"], new["path"])
        current = producer.write(self.root / "new/shared-source-snapshot.json", {"records": [1]})
        with self.assertRaisesRegex(ValueError, "resume context input differs"):
            producer._resume_context_pin(bundle, receipt, current, role)
        producer.write(self.root / "new/shared-source-snapshot.json", {"records": []})
        Path(old["path"]).write_text("tampered")
        with self.assertRaisesRegex(ValueError, "SHA256 differs"):
            producer._resume_context_pin(bundle, receipt, new, role)

    def test_fixed_resume_selects_origin_source_and_snapshot(self) -> None:
        source = producer.write(self.root / "old/source.json", {"head": "a" * 40})
        snapshot = producer.write(self.root / "old/snapshot.json", {"records": []})
        worker = producer.write(self.root / "old/worker", {"worker": "fixed"})
        artifact = producer.write(self.root / "old/artifact.json", {
            "sourceBeforeRef": source, "sourceSnapshotRef": snapshot, "frozenBinary": worker,
        })
        bundle, receipt = self.resume_context_fixture(
            self.root / "old", [{**snapshot, "exists": True}], [source, snapshot, artifact, worker],
        )
        receipt["buildArtifacts"] = {"candidate": artifact}
        receipt["source"] = {"before": source}
        receipt["head"] = "a" * 40
        lock = self.root / gate.HARNESS_ROOT / "Cargo.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text("fixed")
        fixed = remote_evidence.FixedEpochCandidateOrigin(
            "a" * 40, worker["sha256"], snapshot["sha256"], gate.sha256(lock),
            artifact["sha256"], "2" * 64, "3" * 64,
        )
        origin: typed_producer.FixedEpochContextInput = {
            "directory": bundle.directory, "manifest_sha256": gate.sha256(bundle.directory / "bundle.json"),
            "artifact_path": bundle.files[artifact["path"]][0].relative_to(bundle.directory).as_posix(),
            "artifact_sha256": artifact["sha256"], "head": "a" * 40,
            "workers": {
                "baseline": dict[str, object](worker),
                "candidate": dict[str, object](worker),
            },
        }
        with patch.object(remote_evidence, "validate_fixed_epoch_candidate_origin", return_value=fixed):
            self.assertEqual(producer._resume_fixed_source_pins(self.root, bundle, receipt, origin),
                             (source, snapshot))
            receipt["source"] = {"before": snapshot}
            with self.assertRaisesRegex(ValueError, "fixed source identity differs"):
                producer._resume_fixed_source_pins(self.root, bundle, receipt, origin)
            receipt["source"] = {"before": source}
            changed_origin: typed_producer.FixedEpochContextInput = {
                **origin,
                "workers": {
                    "candidate": dict[str, object](snapshot),
                    "baseline": dict[str, object](worker),
                },
            }
            with self.assertRaisesRegex(ValueError, "fixed source identity differs"):
                producer._resume_fixed_source_pins(self.root, bundle, receipt, changed_origin)
            lock.write_text("changed")
            with self.assertRaisesRegex(ValueError, "fixed lock differs"):
                producer._resume_fixed_source_pins(self.root, bundle, receipt, origin)
