from __future__ import annotations

import io
import platform
import sys
from typing import cast
import tempfile
from pathlib import Path
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import html_performance_host_load_validation as load_validation
import html_performance_remote_evidence as remote_evidence
from producer_catalog_producer_operation_test_fixture import CatalogProducerOperationTestFixture
from producer_gate_fixture import producer


class CatalogProducerOperationTestConditionCliForwardsRepeatableCases(CatalogProducerOperationTestFixture):
    def test_condition_cli_forwards_repeatable_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root, output, capacity, manifest = self._catalog_cli_fixture(temporary)
            argv = self._catalog_cli_argv(root, output, capacity, manifest, "f" * 64,
                                         "--condition-id", "c", "--condition-id", "a")
            with patch.object(sys, "argv", argv), patch.object(producer, "produce") as run:
                producer.main()
            run.assert_called_once_with(root, output, capacity, "f" * 64, manifest,
                                        condition_ids=["c", "a"])

    def test_condition_cli_rejects_duplicate_empty_and_max_before_production(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root, output, capacity, manifest = self._catalog_cli_fixture(temporary)
            for extra in (
                ("--condition-id", "a", "--condition-id", "a"),
                ("--condition-id", ""),
                ("--condition-id", "a", "--max-conditions", "1"),
                ("--condition-id", "a", "--same-binary-control", "a"),
            ):
                argv = self._catalog_cli_argv(root, output, capacity, manifest, "f" * 64, *extra)
                with (self.subTest(extra=extra), patch.object(sys, "argv", argv),
                      patch.object(sys, "stderr", io.StringIO()), patch.object(producer, "produce") as run):
                    with self.assertRaises(SystemExit):
                        producer.main()
                    run.assert_not_called()

    def test_unknown_condition_fails_before_source_capture_and_build(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            row = cast(producer.CatalogCondition, {"condition_id": "known"})
            with (patch.object(platform, "system", return_value="Darwin"),
                  patch.object(platform, "machine", return_value="arm64"),
                  patch.object(load_validation, "require_current_cpu_observer_sources"),
                  patch.object(producer, "load_catalog_conditions", return_value=([row], None, None, None)),
                  patch.object(producer, "source") as source,
                  patch.object(producer, "guarded_arm_build") as build):
                with self.assertRaisesRegex(ValueError, "not in the catalog"):
                    producer.produce(root, root / "tmp/evidence", catalog_manifest_path=root / "catalog",
                                     condition_ids=["missing"])
            source.assert_not_called()
            build.assert_not_called()
            self.assertFalse((root / "tmp/evidence").exists())

    def test_batch_cli_forwards_max_conditions_without_changing_catalog_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            output = root / "tmp/evidence"
            capacity = root / "capacity.json"
            manifest = root / "catalog-stage90-captures.json"
            with patch.object(sys, "argv", [
                "produce_html_performance_evidence.py", "--repo", str(root),
                "--output", str(output), "--capacity-binding", str(capacity),
                "--capacity-binding-sha256", "f" * 64, "--catalog-plan", str(manifest),
                "--max-conditions", "12",
            ]), patch.object(producer, "produce") as run:
                producer.main()
            run.assert_called_once_with(root, output, capacity, "f" * 64, manifest,
                                        max_conditions=12)

    def test_batch_cli_forwards_closed_batch_resume(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            output = root / "tmp/resumed"
            capacity = root / "capacity.json"
            manifest = root / "catalog-stage90-captures.json"
            batch = root / "tmp/first-batch"
            with patch.object(sys, "argv", [
                "produce_html_performance_evidence.py", "--repo", str(root),
                "--output", str(output), "--capacity-binding", str(capacity),
                "--capacity-binding-sha256", "g" * 64, "--catalog-plan", str(manifest),
                "--resume-batch", str(batch),
            ]), patch.object(producer, "produce") as run:
                producer.main()
            run.assert_called_once_with(root, output, capacity, "g" * 64, manifest,
                                        resume_batch=batch)

    def test_new_fixed_epoch_authenticates_origin_without_a_resume_batch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            origin: typed_producer.FixedEpochContextInput = {
                "directory": root / "origin", "manifest_sha256": "a" * 64,
                "artifact_path": "candidate.json", "artifact_sha256": "b" * 64,
                "head": "c" * 40, "workers": {},
            }
            pins = ({"path": str(root / "catalog"), "sha256": "d" * 64},
                    {"path": str(root / "plan"), "sha256": "e" * 64})
            marker = ValueError("fixed origin authentication reached")
            with patch.object(platform, "system", return_value="Darwin"), \
                 patch.object(platform, "machine", return_value="arm64"), \
                 patch.object(load_validation, "require_current_cpu_observer_sources"), \
                 patch.object(producer, "load_catalog_conditions", return_value=([], *pins, None)), \
                 patch.object(remote_evidence, "validate_fixed_epoch_candidate_origin", side_effect=marker) as verify, \
                 patch.object(producer, "load_closed_batch") as resume:
                with self.assertRaises(ValueError) as caught:
                    producer.produce(root, root / "tmp/output", catalog_manifest_path=root / "catalog",
                        reference_parent_wrapper=root / "baseline", reference_parent_wrapper_sha256="f" * 64,
                        fixed_epoch=origin)
            self.assertIs(caught.exception, marker)
            verify.assert_called_once()
            resume.assert_not_called()
            self.assertFalse((root / "tmp/output").exists())

    def test_new_fixed_epoch_requires_historical_baseline_before_measurement(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            origin: typed_producer.FixedEpochContextInput = {
                "directory": root / "origin", "manifest_sha256": "a" * 64,
                "artifact_path": "candidate.json", "artifact_sha256": "b" * 64,
                "head": "c" * 40, "workers": {},
            }
            with patch.object(platform, "system", return_value="Darwin"), \
                 patch.object(platform, "machine", return_value="arm64"), \
                 patch.object(load_validation, "require_current_cpu_observer_sources"), \
                 patch.object(producer, "_measurement_command") as command:
                with self.assertRaisesRegex(ValueError, "verified baseline wrapper"):
                    producer.produce(root, root / "tmp/output", catalog_manifest_path=root / "catalog",
                                     fixed_epoch=origin)
            command.assert_not_called()
