from __future__ import annotations

import json
import io
import platform
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import html_performance_host_load_validation as load_validation
import verify_html_performance_evidence as gate
from producer_catalog_producer_operation_test_fixture import CatalogProducerOperationTestFixture
from producer_gate_fixture import producer


class CatalogProducerOperationTestCatalogPairManifestKeepsCases(CatalogProducerOperationTestFixture):
    def test_catalog_pair_manifest_keeps_capture_binary_separate_from_measurement_arm(self) -> None:
        condition = "async/expected-state/1280x900@1"
        capture_sha = "a" * 64
        candidate_sha = "b" * 64
        evidence: gate.JsonObject = {"path": "/capture/async-krr.json", "sha256": "c" * 64}
        plan: gate.JsonObject = {"conditionId": condition,
                                 "evidenceBinarySha256": capture_sha,
                                 "operationStream": []}
        raw_report: gate.JsonObject = {"binarySha256": capture_sha}
        old_manifest: gate.JsonObject = {"condition_id": condition,
                                         "operation_evidence_ref": evidence}
        self.assertNotEqual(old_manifest.get("binarySha256"), raw_report["binarySha256"])
        manifest = producer._catalog_pair_manifest_fields(plan, condition, evidence)
        self.assertEqual(manifest["binarySha256"], raw_report["binarySha256"])
        self.assertNotEqual(manifest["binarySha256"], candidate_sha)
        self.assertEqual(manifest["operation_evidence_ref"], evidence)
        with self.assertRaisesRegex(ValueError, "condition differs"):
            producer._catalog_pair_manifest_fields(plan, "other", evidence)
        with self.assertRaises(ValueError):
            producer._catalog_pair_manifest_fields({"conditionId": condition}, condition, evidence)
        with self.assertRaises(ValueError):
            producer._catalog_pair_manifest_fields({**plan, "evidenceBinarySha256": "invalid"},
                                                   condition, evidence)

    def test_catalog_loader_rejects_previous_capture_manifest_schema(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            manifest = root / "catalog-stage90-captures.json"
            manifest.write_text(json.dumps({
                "schema": "krr-html84-catalog-captures-v1",
                "profile": "catalog-stage90-captures",
                "acceptance": False,
            }))
            with self.assertRaisesRegex(ValueError, "catalog capture manifest schema differs"):
                producer.load_catalog_conditions(root, manifest)

    def test_formal_cli_requires_catalog_before_calling_producer(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(sys, "argv", [
                 "produce_html_performance_evidence.py",
                 "--repo", temporary,
                 "--output", str(Path(temporary) / "tmp/evidence"),
                 "--capacity-binding", str(Path(temporary) / "capacity.json"),
                 "--capacity-binding-sha256", "a" * 64,
             ]), \
             patch.object(sys, "stderr", io.StringIO()), \
             patch.object(producer, "produce") as run:
            with self.assertRaises(SystemExit) as caught:
                producer.main()
        self.assertEqual(caught.exception.code, 2)
        run.assert_not_called()

    def test_producer_rejects_missing_catalog_before_preflight_or_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "tmp/evidence"
            with patch.object(producer, "_measurement_command") as run:
                with self.assertRaisesRegex(ValueError, "catalog capture manifest required"):
                    producer.produce(root, output)
            run.assert_not_called()
            self.assertFalse(output.exists())

    def test_cpu_observer_source_preflight_precedes_catalog_and_build(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            with (patch.object(platform, "system", return_value="Darwin"),
                  patch.object(platform, "machine", return_value="arm64"),
                  patch.object(load_validation, "require_current_cpu_observer_sources",
                               side_effect=ValueError("CPU observer source differs")),
                  patch.object(producer, "load_catalog_conditions") as catalog,
                  patch.object(producer, "_measurement_command") as command):
                with self.assertRaisesRegex(ValueError, "CPU observer source differs"):
                    producer.produce(root, root / "tmp/evidence", catalog_manifest_path=root / "catalog.json")
            catalog.assert_not_called()
            command.assert_not_called()

    def test_formal_cli_forwards_catalog_manifest_to_producer(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root, output, capacity, manifest = self._catalog_cli_fixture(temporary)
            with patch.object(sys, "argv", self._catalog_cli_argv(
                root, output, capacity, manifest, "b" * 64,
            )), patch.object(producer, "produce") as run:
                producer.main()
            run.assert_called_once_with(root.resolve(), output.resolve(), capacity,
                                        "b" * 64, manifest.resolve())

    def test_diagnostic_cli_forwards_catalog_manifest_without_formal_acceptance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root, output, capacity, manifest = self._catalog_cli_fixture(temporary)
            with patch.object(sys, "argv", self._catalog_cli_argv(
                root, output, capacity, manifest, "d" * 64, "--diagnostic-only",
            )), patch.object(producer, "produce") as run:
                producer.main()
            run.assert_called_once_with(root, output, capacity, "d" * 64, manifest,
                                        _allow_catalog_diagnostic=True)

    def test_condition_selector_preserves_catalog_order_and_rejects_invalid_inputs(self) -> None:
        rows: list[gate.JsonObject] = [{"condition_id": value} for value in ("a", "b", "c")]
        self.assertEqual(producer._select_batch_rows(rows, set(), None, ["c", "a"]), [rows[0], rows[2]])
        self.assertEqual(producer._select_batch_rows(rows, {"b"}, None, ["c", "a"]), [rows[0], rows[2]])
        for requested, completed, limit in (
            (["a", "a"], set(), None),
            (["missing"], set(), None),
            (["b"], {"b"}, None),
            ([], set(), None),
            (["a"], set(), 1),
        ):
            with self.subTest(requested=requested, completed=completed, limit=limit):
                with self.assertRaises(ValueError):
                    producer._select_batch_rows(rows, completed, limit, requested)

    def test_condition_selector_keeps_existing_unselected_batch_behavior(self) -> None:
        rows: list[gate.JsonObject] = [{"condition_id": value} for value in ("a", "b", "c")]
        self.assertEqual(producer._select_batch_rows(rows, {"a"}, 1), [rows[1]])
        self.assertEqual(producer._select_batch_rows(rows, {"a"}, None), rows[1:])
        self.assertFalse(producer._batch_formal_acceptance(["a"], ["a"], True))

    def test_transport_orders_resumed_and_new_attempts_without_filling_gaps(self) -> None:
        catalog = ["a", "b", "c", "d"]
        attempts: list[dict[str, typed_producer.FilePin]] = [
            {"expected": {"path": name, "sha256": "a" * 64}} for name in ("d", "a", "b")
        ]
        self.assertEqual(
            typed_producer._catalog_ordered_attempts(catalog, ["d", "a", "b"], attempts),
            [attempts[1], attempts[2], attempts[0]],
        )
        for invalid_ids in (["d", "d", "b"], ["d", "a", "unknown"], ["d", "a"]):
            with self.subTest(attempt_ids=invalid_ids), self.assertRaises(ValueError):
                typed_producer._catalog_ordered_attempts(catalog, invalid_ids, attempts)
