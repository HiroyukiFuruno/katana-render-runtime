from __future__ import annotations

import base64
import hashlib
import os
import platform
import subprocess
from unittest.mock import Mock
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import html_performance_reference as reference
import html_performance_remote_evidence as remote_evidence
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_runtime_sync_preflight_test_fixture import RuntimeSyncPreflightTestFixture
from producer_gate_fixture import producer


class RuntimeSyncPreflightTestPublicProducerRejectsUnacceptedCases(RuntimeSyncPreflightTestFixture):
    def test_public_producer_rejects_unaccepted_html84_before_build(self) -> None:
        manifest = self.root / "catalog-stage90-captures.json"
        pins: tuple[producer.FilePin, producer.FilePin] = (
            {"path": str(manifest), "sha256": "a" * 64},
            {"path": str(self.root / "plan.json"), "sha256": "b" * 64},
        )
        binary_refs = gate.CatalogBinaryRefs(pins[0], pins[1], pins[0], pins[1])
        validation = {"acceptance": False, "fontIdentityEquivalence": "not-established"}
        validator = ["bun", "run", "scripts/html/fidelity-acceptance-cli.ts",
                     "catalog-stage90-validate-captures", pins[0]["path"], pins[1]["path"]]
        completed = subprocess.CompletedProcess(validator, 0, stdout=b"{}", stderr=b"")
        for with_wrapper in (False, True):
            with self.subTest(with_wrapper=with_wrapper), \
                 patch.object(platform, "system", return_value="Darwin"), \
                 patch.object(platform, "machine", return_value="arm64"), \
                 patch.object(producer, "load_catalog_conditions",
                              return_value=([], *pins, binary_refs)), \
                 patch.object(producer, "source", return_value={"head": "a" * 40}), \
                 patch.object(producer, "_measurement_command", return_value=completed) as run, \
                 patch.object(producer, "_validate_catalog_capture_envelope", return_value=validation), \
                 patch.object(producer, "load_reference_parent") as load_reference, \
                 patch.object(reference, "active_reference_at_commit") as select_reference, \
                 patch.object(producer, "command") as build:
                with self.assertRaisesRegex(ValueError, "HTML84 visual acceptance is not established"):
                    producer.produce(
                        self.root, self.output, catalog_manifest_path=manifest,
                        reference_parent_wrapper=self.root / "wrapper.json" if with_wrapper else None,
                        reference_parent_wrapper_sha256="c" * 64 if with_wrapper else None,
                    )
                run.assert_called_once_with(
                    validator, cwd=self.root, role="preflight",
                    log_directory=self.output.parent / f"{self.output.name}.lifecycle",
                )
                load_reference.assert_not_called()
                select_reference.assert_not_called()
                build.assert_not_called()
                self.assertFalse(self.output.exists())

    def test_private_catalog_diagnostic_keeps_unaccepted_state_explicit(self) -> None:
        diagnostic = {"acceptance": False, "fontIdentityEquivalence": "not-established"}
        gate._require_html84_acceptance(diagnostic, diagnostic=True)
        with self.assertRaisesRegex(ValueError, "HTML84 visual acceptance is not established"):
            gate._require_html84_acceptance(diagnostic)

    def test_resume_rejects_changed_or_dirty_program_before_inventory(self) -> None:
        def checkout(checksum: str, status: bytes) -> gate.JsonObject:
            path = str(self.root / "scripts/program.py")
            material = f"{path}\0{checksum}\0{1}\n"
            return {"schema": "krr-html-performance-live-source-observation-v1", "root": str(self.root),
                "head": "a" * 40, "indexSha256": "c" * 64,
                "statusBase64": base64.b64encode(status).decode(),
                "manifest": {"schema": "krr-native-build-source-manifest-v1",
                    "files": [{"path": path, "sha256": checksum, "size": 1}],
                    "digest": hashlib.sha256(material.encode()).hexdigest()}}
        old = checkout("a" * 64, b"")
        cases = ((checkout("b" * 64, b""), "live program source differs from Git"),
                 (checkout("a" * 64, b" M scripts/program.py\0"), "uncommitted changes"))
        receipt: gate.JsonObject = {"epochContextRef": {"path": "/epoch", "sha256": "e" * 64},
                                    "completeConditionIds": []}
        resumed = Mock(spec=gate.Bundle)
        resumed.json.return_value = {"programSource": old}
        origin = Mock(spec=gate.Bundle)
        origin.relative_reference.return_value = {"path": "/artifact", "sha256": "f" * 64}
        origin.json.side_effect = [{"sourceBeforeRef": "source"}, {"head": "a" * 40}]
        fixed: typed_producer.FixedEpochContextInput = {"directory": self.root,
            "manifest_sha256": "1" * 64, "artifact_path": "artifact", "artifact_sha256": "2" * 64,
            "head": "a" * 40, "workers": {}}
        manifest = self.root / "catalog.json"
        pin: typed_producer.FilePin = {"path": str(manifest), "sha256": "d" * 64}
        binary_refs = gate.CatalogBinaryRefs(pin, pin, pin, pin)
        for live, message in cases:
            with self.subTest(message=message), patch.dict(os.environ), \
                 patch.object(platform, "system", return_value="Darwin"), \
                 patch.object(platform, "machine", return_value="arm64"), \
                 patch.object(producer, "load_closed_batch", return_value=(receipt, resumed, [])), \
                 patch.object(producer, "_require_cpu_busy_resume"), \
                 patch.object(producer, "load_catalog_conditions", return_value=([], pin, pin, binary_refs)), \
                 patch.object(producer, "_make_git_query", return_value=None), \
                 patch.object(remote_evidence, "validate_fixed_epoch_candidate_origin"), \
                 patch_evidence(gate, "Bundle", return_value=origin), \
                 patch.object(producer, "_live_checkout", return_value=live), \
                 patch_evidence(gate, "committed_records", return_value={"scripts/program.py": ("a" * 64, 1)}), \
                 patch_evidence(gate, "_git_output", return_value=b"100644 blob abc\tscripts/program.py\0"), \
                 patch.object(producer, "inventory") as inventory, \
                 patch.object(producer, "context") as context:
                origin.json.side_effect = [{"sourceBeforeRef": "source"}, {"head": "a" * 40}]
                with self.assertRaisesRegex(ValueError, message):
                    producer.produce(self.root, self.output, catalog_manifest_path=manifest,
                                     resume_batch=self.root / "closed", fixed_epoch=fixed)
                inventory.assert_not_called()
                context.assert_not_called()

    def test_stale_runtime_check_propagates_before_output_build_or_measurement(self) -> None:
        check = ["just", "runtime-bundle-check"]
        failed = subprocess.CalledProcessError(31, check)
        with patch.object(platform, "system", return_value="Darwin"), \
             patch.object(platform, "machine", return_value="arm64"), \
             patch.object(producer, "source", return_value={"head": "initial"}) as source, \
             patch.object(producer, "_measurement_command", side_effect=failed) as run, \
             patch.object(producer, "write") as write, \
             patch.object(producer, "command") as command:
            with self.assertRaises(subprocess.CalledProcessError) as caught:
                producer.produce(self.root, self.output, _allow_legacy_diagnostic=True)
            self.assertIs(caught.exception, failed)
            self.assertEqual(caught.exception.returncode, 31)
            run.assert_called_once_with(check, cwd=self.root, role="preflight",
                                        log_directory=self.output.parent / f"{self.output.name}.lifecycle")
            source.assert_called_once()
            self.assertEqual(source.call_args.args, (self.root,))
            self.assertTrue(callable(source.call_args.kwargs["git_query"]))
            write.assert_not_called()
            command.assert_not_called()
            self.assertFalse(self.output.exists())

    def test_source_change_during_successful_sync_check_rejects_inventory(self) -> None:
        check = ["just", "runtime-bundle-check"]
        with patch.object(platform, "system", return_value="Darwin"), \
             patch.object(platform, "machine", return_value="arm64"), \
             patch.object(producer, "source", side_effect=[{"head": "initial"}, {"head": "changed"}]) as source, \
             patch.object(producer, "_measurement_command", return_value=subprocess.CompletedProcess(check, 0)) as run, \
             patch.object(producer, "write") as write, \
             patch.object(producer, "command") as command:
            with self.assertRaisesRegex(ValueError, "source changed during runtime bundle check"):
                producer.produce(self.root, self.output, _allow_legacy_diagnostic=True)
            run.assert_called_once_with(check, cwd=self.root, role="preflight",
                                        log_directory=self.output.parent / f"{self.output.name}.lifecycle")
            self.assertEqual(source.call_count, 2)
            write.assert_not_called()
            command.assert_not_called()
            self.assertFalse(self.output.exists())
