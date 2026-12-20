from __future__ import annotations

import platform
import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import html_performance_host_load_validation as load_validation
import html_performance_remote_evidence as remote_evidence
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_catalog_producer_operation_test_fixture import CatalogProducerOperationTestFixture
from producer_gate_fixture import producer


class CatalogProducerOperationTestFixedEpochChecksOriginalCases(CatalogProducerOperationTestFixture):
    def test_fixed_epoch_checks_original_source_end_before_live_observation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            origin: typed_producer.FixedEpochContextInput = {
                "directory": root / "origin", "manifest_sha256": "a" * 64,
                "artifact_path": "candidate.json", "artifact_sha256": "b" * 64,
                "head": "c" * 40, "workers": {},
            }
            artifact: gate.JsonObject = {"path": "/old/artifact", "sha256": "b" * 64}
            before_pin: gate.JsonObject = {"path": "/old/source-before.json", "sha256": "d" * 64}
            before: gate.JsonObject = {key: "fixed" for key in gate.SOURCE_KEYS}
            before["stableEndpoints"] = True
            good_end: gate.JsonObject = dict(before)
            marker = ValueError("live observation reached")
            for paths, end, expected in (
                ([], good_end, "missing or ambiguous"),
                (["/old/source-end.json", "/other/source-end.json"], good_end, "missing or ambiguous"),
                (["/old/source-end.json"], {**good_end, gate.SOURCE_KEYS[0]: "changed"}, "endpoints differ"),
                (["/old/source-end.json"], good_end, "live observation reached"),
            ):
                with self.subTest(paths=paths, expected=expected):
                    bundle = Mock()
                    bundle.relative_reference.return_value = artifact
                    bundle.manifest = {"files": [{"originalPath": path, "sha256": "e" * 64}
                                                  for path in paths]}
                    bundle.json.side_effect = lambda pin, end=end: (
                        {"sourceBeforeRef": before_pin} if pin == artifact else before
                        if pin == before_pin else end
                    )
                    with patch.object(platform, "system", return_value="Darwin"), \
                         patch.object(platform, "machine", return_value="arm64"), \
                         patch.object(load_validation, "require_current_cpu_observer_sources"), \
                         patch.object(producer, "load_catalog_conditions", return_value=([], {}, {}, None)), \
                         patch.object(remote_evidence, "validate_fixed_epoch_candidate_origin"), \
                         patch_evidence(gate, "Bundle", return_value=bundle), \
                         patch.object(producer, "_live_checkout", side_effect=marker) as live, \
                         patch.object(producer, "_measurement_command") as measurement:
                        with self.assertRaisesRegex(ValueError, expected):
                            producer.produce(root, root / "tmp/output", catalog_manifest_path=root / "catalog",
                                reference_parent_wrapper=root / "baseline",
                                reference_parent_wrapper_sha256="f" * 64, fixed_epoch=origin)
                    self.assertEqual(live.call_count, int(expected == "live observation reached"))
                    measurement.assert_not_called()
                    self.assertFalse((root / "tmp/output").exists())

    def test_reference_parent_cli_forwards_explicit_wrapper_pin(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            output = root / "tmp/evidence"
            capacity = root / "capacity.json"
            manifest = root / "catalog-stage90-captures.json"
            wrapper = root / "reference-parent-wrapper.json"
            with patch.object(sys, "argv", [
                "produce_html_performance_evidence.py", "--repo", str(root),
                "--output", str(output), "--capacity-binding", str(capacity),
                "--capacity-binding-sha256", "h" * 64, "--catalog-plan", str(manifest),
                "--reference-parent-wrapper", str(wrapper),
                "--reference-parent-wrapper-sha256", "i" * 64,
            ]), patch.object(producer, "produce") as run:
                producer.main()
            run.assert_called_once_with(
                root, output, capacity, "h" * 64, manifest,
                reference_parent_wrapper=wrapper,
                reference_parent_wrapper_sha256="i" * 64,
            )

    def test_reference_parent_loader_failure_happens_before_measurements(self) -> None:
        initial: gate.JsonObject = {"head": "a" * 40, "files": [], "inventoryDigest": "b" * 64}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            wrapper = root / "reference-parent-wrapper.json"
            with patch.object(platform, "system", return_value="Darwin"), \
                 patch.object(platform, "machine", return_value="arm64"), \
                 patch.object(load_validation, "require_current_cpu_observer_sources"), \
                 patch.object(producer, "_make_git_query", return_value=lambda *_args: ""), \
                 patch.object(producer, "source", return_value=initial), \
                 patch.object(producer, "load_catalog_conditions",
                              return_value=(None, None, None, None)), \
                 patch.object(producer, "load_reference_parent",
                              side_effect=ValueError("reference parent rejected")), \
                 patch.object(producer, "_measurement_command") as command:
                with self.assertRaisesRegex(ValueError, "reference parent rejected"):
                    producer.produce(
                        root, root / "tmp/evidence", root / "capacity.json", "j" * 64,
                        root / "catalog.json", reference_parent_wrapper=wrapper,
                        reference_parent_wrapper_sha256="k" * 64,
                    )
            command.assert_not_called()
