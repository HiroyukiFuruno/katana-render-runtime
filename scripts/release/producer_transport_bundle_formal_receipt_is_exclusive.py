from __future__ import annotations

import errno
import os
import stat
import platform
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import html_performance_frozen_binary as binary_freeze
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from producer_transport_bundle_unit_tests_fixture import TransportBundleUnitTestsFixture
from producer_gate_fixture import producer


class TransportBundleUnitTestsFormalReceiptIsExclusiveCases(TransportBundleUnitTestsFixture):
    def test_formal_receipt_is_exclusive_and_binds_verified_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary).resolve()
            manifest = bundle / "bundle.json"
            manifest.write_text("{}")
            head = "a" * 40
            result: gate.JsonObject = {"head": head, "conditions": 84, "candidateConditions": 84,
                                       "performanceNonregression": True, "htmlStage90": {
                                           "acceptance": True, "fontIdentityEquivalence": "established"}}
            producer.write_formal_verification_receipt(bundle, head, result)
            receipt = gate.read_json(bundle / "producer-verification.json")
            self.assertEqual(receipt["bundleManifestSha256"], gate.sha256(manifest))
            self.assertEqual(receipt["result"], result)
            with self.assertRaises(FileExistsError):
                producer.write_formal_verification_receipt(bundle, head, result)

    def test_capacity_inputs_are_transported_with_recorded_pins(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            binding = self.capacity_binding(root)
            capacity_input = producer.write(root / "capacity-inputs.json", {
                "stateRef": {"path": str(binding.state), "sha256": binding.state_sha256},
                "protectedRegistryRef": {"path": str(binding.registry), "sha256": binding.registry_sha256},
            })
            incomplete = root / "incomplete"
            producer.write_transport_bundle(incomplete, "a" * 40, [capacity_input], [])
            missing = gate.Bundle(incomplete)
            with self.assertRaises(KeyError):
                gate._recorded_capacity_state(missing, missing.json(capacity_input))
            refs = [capacity_input, *producer.capacity_transport_refs(binding)]
            directory = root / "complete"
            producer.write_transport_bundle(directory, "a" * 40, refs, [])
            bundle = gate.Bundle(directory)
            value = bundle.json(capacity_input)
            self.assertEqual(gate._recorded_capacity_state(bundle, value),
                             (binding.state, binding.state_sha256))
            self.assertEqual(bundle.file(value["protectedRegistryRef"]).read_text(), binding.registry.name)
            self.assertEqual(bundle.file(refs[1]).read_text(), binding.document.name)
            bundle.file(value["stateRef"]).write_text("changed")
            with self.assertRaisesRegex(ValueError, "original pin mismatch"):
                gate._recorded_capacity_state(bundle, value)

    def test_shared_bundle_writer_keeps_release_bundle_schema(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = root / "source.json"
            source.write_text("{}")
            pin: typed_producer.FilePin = {"path": str(source), "sha256": gate.sha256(source)}
            attempts: list[dict[str, typed_producer.FilePin]] = [
                {"expected": pin, "result": pin, "pairManifest": pin}]
            bundle = root / "bundle"
            relative_paths = producer.write_transport_bundle(bundle, "a" * 40, [pin, pin], attempts)
            manifest = gate.Bundle(bundle)
            self.assertEqual(manifest.manifest["schema"], "krr-html-performance-release-bundle-v1")
            self.assertEqual(manifest.manifest["head"], "a" * 40)
            self.assertEqual(manifest.manifest["attempts"], attempts)
            self.assertEqual(len(gate._array(manifest.manifest["files"], "bundle files")), 1)
            self.assertEqual(relative_paths[str(source)], "payload/0/source.json")
            self.assertEqual(manifest.file(pin).read_text(), "{}")

    def test_shared_bundle_writer_preserves_executable_and_private_modes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            executable = root / "candidate"
            private = root / "private.raw"
            executable.write_bytes(b"candidate bytes")
            private.write_bytes(b"private bytes")
            executable.chmod(0o555)
            private.chmod(0o600)
            pins: list[typed_producer.FilePin] = [
                {"path": str(path), "sha256": gate.sha256(path)}
                for path in (executable, private)
            ]
            bundle = root / "bundle"
            relative_paths = producer.write_transport_bundle(bundle, "a" * 40, pins, [])
            transported_executable = bundle / relative_paths[str(executable)]
            transported_private = bundle / relative_paths[str(private)]
            self.assertEqual(stat.S_IMODE(transported_executable.stat().st_mode), 0o555)
            self.assertEqual(stat.S_IMODE(transported_private.stat().st_mode), 0o600)
            if os.name != "nt":
                self.assertTrue(os.access(transported_executable, os.X_OK))
                self.assertFalse(os.access(transported_private, os.X_OK))
            self.assertEqual(gate.sha256(transported_executable), pins[0]["sha256"])
            self.assertEqual(gate.sha256(transported_private), pins[1]["sha256"])

    def test_historical_transport_preserves_logical_pin_and_rejects_changed_payload(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            payload = root / "old-payload"
            payload.write_bytes(b"original")
            logical = str(root / "original-path")
            pin: typed_producer.FilePin = {"path": logical, "sha256": gate.sha256(payload)}
            producer.write_transport_bundle(root / "bundle", "a" * 40, [pin], [],
                                            source_paths={logical: payload})
            self.assertEqual(gate.Bundle(root / "bundle").file(pin).read_bytes(), b"original")
            payload.write_bytes(b"modified")
            with self.assertRaises(ValueError):
                producer.write_transport_bundle(root / "changed", "a" * 40, [pin], [],
                                                source_paths={logical: payload})

    @unittest.skipUnless(platform.system() == "Darwin", "macOS clone contract")
    def test_transport_clone_is_independent_and_keeps_source_stamp(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = root / "source"
            target = root / "target"
            source.write_bytes(b"original")
            before = source.lstat()
            producer._clone_transport_file(source, target, gate.sha256(source))
            after = source.lstat()
            self.assertEqual(binary_freeze.file_identity(before), binary_freeze.file_identity(after))
            self.assertEqual(before.st_mode, after.st_mode)
            self.assertNotEqual((before.st_dev, before.st_ino), (target.stat().st_dev, target.stat().st_ino))
            target.write_bytes(b"clone changed")
            self.assertEqual(source.read_bytes(), b"original")
            source.write_bytes(b"source changed")
            self.assertEqual(target.read_bytes(), b"clone changed")
            with self.assertRaises(ValueError):
                producer._clone_transport_file(source, target, gate.sha256(source))
            with self.assertRaises(ValueError):
                producer._clone_transport_file(source, source, gate.sha256(source))

    @unittest.skipUnless(platform.system() == "Darwin", "macOS clone contract")
    def test_transport_copy_failure_is_not_suppressed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = root / "source"
            target = root / "target"
            source.write_bytes(b"original")
            with patch("reflink_copy.reflink_or_copy",
                       side_effect=OSError(errno.ENOTSUP, "copy unsupported")):
                with self.assertRaises(OSError):
                    producer._clone_transport_file(source, target, gate.sha256(source))
            self.assertFalse(target.exists())
