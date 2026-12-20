from __future__ import annotations

from typing import cast
import tempfile
import unittest
from pathlib import Path
from collections.abc import Callable
from collections.abc import Sequence
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from producer_gate_fixture import producer


class HtmlPerformanceBatchUnitTestsFixture(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self._batch_counter = 0

    def create_batch(
        self,
        condition_ids: Sequence[str] = ("case-a", "case-b"),
        complete_ids: Sequence[str] | None = None,
        policy_accepted: bool = True,
        seal_receipt: bool = True,
        fixed_epoch_fixture: bool = False,
    ) -> tuple[Path, Path]:
        self._batch_counter += 1
        batch = self.root / f"batch-{self._batch_counter}"
        files: list[typed_producer.FilePin] = []
        source_before = producer.write(batch / "source-before.json", {"head": "a", "root": str(self.root)})
        source_end = producer.write(batch / "source-end.json", {"head": "a"})
        context_before = producer.write(batch / "context-before.json", {"stable": True})
        context_end = producer.write(batch / "context-end.json", {"stable": True})
        files.extend([source_before, source_end, context_before, context_end])
        epoch_context = (producer.write(batch / "epoch.json", {"programSource": {"head": "b" * 40}})
                         if fixed_epoch_fixture else None)
        if epoch_context is not None:
            files.append(epoch_context)
        attempts: list[dict[str, typed_producer.FilePin]] = []
        for condition_id in condition_ids:
            payload: gate.JsonObject = {
                "catalogCondition": {"condition_id": condition_id},
                "sourcePair": {"before": source_before, "end": source_end},
            }
            if epoch_context is not None:
                payload["sourcePair"] = {"schema": "krr-html-performance-source-epoch-v3",
                                         "epochContextRef": epoch_context}
            expected = producer.write(batch / f"{condition_id}-expected.json", payload)
            result = producer.write(batch / f"{condition_id}-result.json", {})
            manifest = producer.write(batch / f"{condition_id}-manifest.json", {})
            attempts.append({"expected": expected, "result": result, "pairManifest": manifest})
            files.extend([expected, result, manifest])
        bundle = batch / "bundle"
        producer.write_transport_bundle(bundle, "a" * 40, files, attempts)
        if seal_receipt:
            producer.write_batch_receipt(
                batch, head="a" * 40, source_before=source_before, source_end=source_end,
                context_before=context_before, context_end=context_end, build_artifacts={},
                build_pins=[], condition_ids=condition_ids,
                complete_condition_ids=condition_ids if complete_ids is None else complete_ids,
                policy_accepted=policy_accepted, attempts=attempts, bundle=bundle,
                epoch_context=epoch_context,
            )
        return batch, bundle

    def resume_context_fixture(
        self, directory: Path, rows: list[gate.JsonObject],
        pins: Sequence[typed_producer.FilePin],
    ) -> tuple[gate.Bundle, gate.JsonObject]:
        context = producer.write(directory / "context-before.json", {"inputs": rows})
        bundle_path = directory / "bundle"
        producer.write_transport_bundle(bundle_path, "a" * 40, [*pins, context], [])
        return gate.Bundle(bundle_path), {"contexts": {"before": context}}

    def closed_plan_batch(
        self, directory: Path, rows: list[gate.JsonObject],
        pins: Sequence[typed_producer.FilePin],
        catalog_validation: typed_producer.FilePin | None = None,
    ) -> tuple[gate.Bundle, gate.JsonObject]:
        source = producer.write(directory / "source.json", {"head": "a" * 40})
        context = producer.write(directory / "context.json", {"inputs": rows})
        bundle_path = directory / "bundle"
        producer.write_transport_bundle(bundle_path, "a" * 40, [source, context, *pins], [])
        producer.write_batch_receipt(
            directory, head="a" * 40, source_before=source, source_end=source,
            context_before=context, context_end=context, build_artifacts={}, build_pins=[],
            condition_ids=[], complete_condition_ids=[], policy_accepted=True,
            attempts=[], bundle=bundle_path, catalog_validation=catalog_validation,
        )
        receipt, bundle, _ = producer.load_closed_batch(directory, self.root)
        return bundle, receipt

    def failed_batch_fixture(
        self,
    ) -> tuple[Path, Callable[[], typed_producer.FilePin], typed_producer.FilePin]:
        batch, bundle_path = self.create_batch(
            condition_ids=("case-a",), complete_ids=(), policy_accepted=False,
            seal_receipt=False,
        )
        bundle = gate.Bundle(bundle_path)
        attempts = cast(list[dict[str, typed_producer.FilePin]],
                        gate._objects(bundle.manifest.get("attempts"), "fixture attempts"))
        pins: dict[str, typed_producer.FilePin] = {name: {
            "path": str((batch / name).resolve()), "sha256": gate.sha256(batch / name),
        } for name in (
                           "source-before.json", "source-end.json",
                           "context-before.json", "context-end.json",
                       )}

        def seal() -> typed_producer.FilePin:
            return producer.write_batch_receipt(
                batch, head="a" * 40, source_before=pins["source-before.json"],
                source_end=pins["source-end.json"],
                context_before=pins["context-before.json"],
                context_end=pins["context-end.json"], build_artifacts={}, build_pins=[],
                condition_ids=("case-a",), complete_condition_ids=(),
                policy_accepted=False, attempts=attempts, bundle=bundle_path,
            )
        return batch, seal, pins["context-end.json"]

    def _negative_receipt_fixture(
        self,
    ) -> tuple[Path, Path, list[dict[str, typed_producer.FilePin]], Callable[[], typed_producer.FilePin]]:
        batch, bundle_path = self.create_batch(
            condition_ids=("case-a", "case-b"), complete_ids=(),
            policy_accepted=False, seal_receipt=False)
        bundle = gate.Bundle(bundle_path)
        attempts = cast(list[dict[str, typed_producer.FilePin]],
                        gate._objects(bundle.manifest["attempts"], "attempts"))
        pins: dict[str, typed_producer.FilePin] = {
            name: {"path": str((batch / name).resolve()), "sha256": gate.sha256(batch / name)}
            for name in ("source-before.json", "source-end.json",
                         "context-before.json", "context-end.json")
        }
        def seal_failure() -> typed_producer.FilePin:
            return producer.write_batch_receipt(
                batch, head="a" * 40, source_before=pins["source-before.json"],
                source_end=pins["source-end.json"], context_before=pins["context-before.json"],
                context_end=pins["context-end.json"], build_artifacts={}, build_pins=[],
                condition_ids=("case-a", "case-b"), complete_condition_ids=(),
                policy_accepted=False, attempts=attempts, bundle=bundle_path)
        return batch, bundle_path, attempts, seal_failure

    def _assert_negative_receipt(
        self, batch: Path, attempts: list[dict[str, typed_producer.FilePin]],
    ) -> None:
        receipt = gate.read_json(batch / "batch-receipt.json")
        self.assertEqual(receipt["completeConditionIds"], [])
        self.assertEqual(receipt["attempts"], attempts)
        self.assertIs(receipt["policyAccepted"], False)
        self.assertIs(receipt["formalAccepted"], False)

    @staticmethod
    def _non_comparable_results() -> list[gate.JsonObject]:
        return [
            {"comparisonStatus": "nonComparable", "policy": {
                "status": "nonComparable", "policyPass": False,
                "reason": "known baseline fragment navigation refusal",
                "conditionId": condition_id, "fragment": fragment,
                "candidateOperationalPass": True, "candidateSamples": 25,
                "phaseRecords": len(gate.PHASES) * 25,
            }}
            for condition_id, fragment in gate.NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES.items()
        ]
