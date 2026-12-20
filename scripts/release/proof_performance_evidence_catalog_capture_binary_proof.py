from __future__ import annotations

import hashlib
import json
import subprocess
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_array
from performance_json_fixture import json_object
from performance_json_fixture import json_text


class PerformanceEvidenceTestCatalogCaptureBinaryProofCases(PerformanceEvidenceTestFixture):
    def test_catalog_capture_binary_proof_rejects_manifest_drift_and_missing_refs(self) -> None:
        manifest, _, _, _, _, _ = self._catalog_capture_proof_fixture()
        bundle = gate.Bundle(self.bundle)
        current_build = json_object(manifest["currentBuild"])
        with self.assertRaisesRegex(ValueError, "does not bind the manifest binary"):
            gate.validate_catalog_binary_proof(
                {**manifest, "binaryPath": str(self.root / "tmp/frozen/other")}, bundle.file,
            )
        with self.assertRaisesRegex(ValueError, "canonical absolute path"):
            gate.validate_catalog_binary_proof(
                {**manifest, "binaryPath": "/captured/source/tmp/../target/capture-test"}, bundle.file,
            )
        with self.assertRaisesRegex(ValueError, "outside target"):
            gate.validate_catalog_binary_proof(
                {**manifest, "binaryPath": str(self.root / "target/debug/capture-test")}, bundle.file,
            )
        bad_current = {**manifest, "currentBuild": {**current_build, "sha256": "0" * 64}}
        with self.assertRaisesRegex(ValueError, "original pin mismatch"):
            gate.validate_catalog_binary_proof(bad_current, bundle.file)
        missing_current = {
            **manifest,
            "currentBuild": {
                **current_build,
                "path": "/captured/missing-current.jsonl",
            },
        }
        with self.assertRaises(KeyError):
            gate.validate_catalog_binary_proof(missing_current, bundle.file)

    def test_catalog_capture_binary_closure_uses_strict_typescript_reader_once(self) -> None:
        manifest, manifest_ref, proof_ref, original_report, binary_ref, current_report = (
            self._catalog_capture_proof_fixture(windows=True)
        )
        bundle = gate.Bundle(self.bundle)
        refs = gate.validate_catalog_binary_proof(manifest, bundle.file)
        self.assertEqual(refs.proof_ref, proof_ref)
        self.assertEqual(refs.build_report_ref, original_report)
        self.assertEqual(refs.binary_ref, binary_ref)
        self.assertEqual(refs.current_build_report_ref, current_report)
        self.assertFalse(Path(json_text(original_report["path"])).exists())
        observed: dict[str, object] = {}

        def validate_request(
            argv: list[str], *, cwd: Path, check: bool, capture_output: bool,
        ) -> subprocess.CompletedProcess[bytes]:
            request_path = Path(argv[-1])
            request_bytes = request_path.read_bytes()
            request = json.loads(request_bytes)
            observed["argv"] = argv
            observed["cwd"] = cwd
            observed["check"] = check
            observed["capture_output"] = capture_output
            observed["request"] = request
            result = {
                "schema": "krr-html84-binary-closure-result-v1",
                "requestSha256": hashlib.sha256(request_bytes).hexdigest(),
                "manifest": request["manifest"],
            }
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(result).encode(), stderr=b"")

        with patch.object(gate.subprocess, "run", side_effect=validate_request) as run:
            result = gate.validate_catalog_binary_closure(self.root, bundle, manifest_ref, refs)

        request = json_object(observed["request"])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(result["schema"], "krr-html84-binary-closure-result-v1")
        self.assertEqual(request["schema"], "krr-html84-binary-closure-request-v1")
        self.assertEqual(request["manifest"], manifest_ref)
        files = [json_object(file) for file in json_array(request["files"])]
        self.assertEqual(len(files), 5)
        self.assertEqual(len({json_text(file["path"]) for file in files}), 5)
        self.assertTrue(all(Path(json_text(file["payloadPath"])).is_file() for file in files))

    def test_catalog_binary_closure_canonicalizes_aliased_temporary_directory(self) -> None:
        manifest, manifest_ref, _, _, _, _ = self._catalog_capture_proof_fixture(windows=True)
        bundle = gate.Bundle(self.bundle)
        refs = gate.validate_catalog_binary_proof(manifest, bundle.file)
        directory = self.root / "physical-temp"
        directory.mkdir()
        alias = self.root / "temporary-alias"
        try:
            alias.symlink_to(directory, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"directory symlinks unavailable: {error}")

        def validate_request(
            argv: list[str], *, cwd: Path, check: bool, capture_output: bool,
        ) -> subprocess.CompletedProcess[bytes]:
            request_path = Path(argv[-1])
            self.assertEqual(request_path, directory.resolve() / "request.json")
            self.assertEqual(request_path.resolve(strict=True), request_path)
            request_bytes = request_path.read_bytes()
            request = json.loads(request_bytes)
            result = {"schema": "krr-html84-binary-closure-result-v1",
                      "requestSha256": hashlib.sha256(request_bytes).hexdigest(),
                      "manifest": request["manifest"]}
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(result).encode(), stderr=b"")

        with patch.object(gate.tempfile, "TemporaryDirectory", return_value=nullcontext(str(alias))), \
             patch.object(gate.subprocess, "run", side_effect=validate_request) as run:
            result = gate.validate_catalog_binary_closure(self.root, bundle, manifest_ref, refs)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(result["manifest"], manifest_ref)

    def test_frozen_binary_transport_survives_removed_target_and_rejects_tampering(self) -> None:
        selected_path = self.root / "target/release/krr-html-performance-harness"
        frozen_source = self.root / "tmp/frozen/krr-html-performance-harness"
        frozen_source.parent.mkdir(parents=True)
        frozen_source.write_bytes(b"frozen candidate binary")
        checksum = gate.sha256(frozen_source)
        frozen_ref = self.add_file(str(frozen_source), "build/candidate-binary", frozen_source.read_bytes())
        selected_pin = {"path": str(selected_path), "sha256": checksum}
        self.save_transport()
        selected_path.unlink(missing_ok=True)
        bundle = gate.Bundle(self.bundle)
        self.assertEqual(gate._canonical_build_path(selected_pin["path"], "selected binary"), selected_path)
        transported = bundle.file(frozen_ref)
        self.assertEqual(gate.sha256(transported), selected_pin["sha256"])
        self.assertFalse(selected_path.exists())
        transported.write_bytes(b"tampered frozen candidate binary")
        with self.assertRaisesRegex(ValueError, "original pin mismatch"):
            bundle.file(frozen_ref)
