from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_array_at
from performance_json_fixture import json_object


class PerformanceEvidenceTestV3RuntimeReceiptsBindCases(PerformanceEvidenceTestFixture):
    def test_v3_runtime_receipts_bind_attempt_identity_and_environment(self) -> None:
        metadata_keys = sorted(("KRR_PERF_RUSTC", "KRR_PERF_CARGO", "KRR_PERF_ENVIRONMENT_SHA256",
                                "KRR_PERF_LOCK_PATH", "KRR_PERF_SOURCE_SNAPSHOT_PATH"))
        values = {"KRR_PERF_RUSTC": "rustc -vV", "KRR_PERF_CARGO": "cargo -vV",
                  "KRR_PERF_ENVIRONMENT_SHA256": "a" * 64, "KRR_PERF_LOCK_PATH": "/fixed/lock",
                  "KRR_PERF_SOURCE_SNAPSHOT_PATH": "/fixed/snapshot"}
        names = sorted(["PATH", *metadata_keys])
        context: JsonObject = {"workerEnvironment": {"metadata": values,
            "nonMetadataEnvironmentSha256": "b" * 64, "nonMetadataKeyNames": ["PATH"],
            "nonMetadataKeyNamesSha256": gate._v3_json_digest(["PATH"])}, "systemWorkers": {}}
        expected: JsonObject = {"provenance": {"rustc": values["KRR_PERF_RUSTC"],
            "cargo": values["KRR_PERF_CARGO"]}, "endpointRefs": {"before": {"sha256": "a" * 64}},
            "catalogCondition": {"fixture_path": "/fixed/input"}, "operationPlanRef": {"path": "/fixed/plan"},
            "viewport": {"width": 800, "height": 600, "scale": 1}}
        files: dict[str, JsonObject] = {}
        order: list[JsonObject] = []
        for role, checksum in (("baseline", "c"), ("candidate", "d")):
            pin: JsonObject = {"path": f"/fixed/{role}", "sha256": checksum * 64}
            identity: JsonObject = {**pin, "device": 1, "inode": 2, "mode": 0o100755,
                                    "size": 10, "mtimeNs": "3", "ctimeNs": "4"}
            execution: JsonObject = {"schema": "krr-html-worker-runtime-execution-v1",
                "binaryIdentityBefore": identity, "binaryIdentityAfter": identity,
                "actualEnvironmentSha256": "e" * 64, "keyNames": names,
                "keyNamesSha256": gate._v3_json_digest(names), "nonMetadataEnvironmentSha256": "b" * 64,
                "metadataKeys": metadata_keys, "metadataValuesSha256": gate._v3_json_digest(values)}
            json_object(context["systemWorkers"])[role] = {"worker": pin, "stamp": [1, 2, 0o100755, 10, 3, 4]}
            life: JsonObject = {"role": "worker", "exitCode": 0, "identity": {"pid": 123},
                "groupClosed": True, "rawFdsClosed": True, "failure": None, "cleanupFailure": None,
                "argv": [pin["path"], "--worker", "0", "/fixed/input", "/fixed/output",
                         "/fixed/plan", "800", "600", "1"], "runtimeExecution": execution}
            files[f"/{role}-lifecycle"] = life
            attempt: JsonObject = {"sample": 0, "actualExit": 0, "workerStarted": True,
                "binarySha256Before": pin["sha256"], "binarySha256After": pin["sha256"],
                "lifecycle": {"path": f"/{role}-lifecycle"}, "runtimeExecution": execution}
            files[f"/{role}-attempt"] = dict(attempt)
            attempt["attemptRecord"] = {"path": f"/{role}-attempt"}
            order.append({"arm": role, "executable": pin["path"], "output": "/fixed/output",
                          "workerAttempts": [attempt]})
        bundle = Mock(spec=gate.Bundle)
        bundle.file.side_effect = lambda ref: Path(str(json_object(ref)["path"]))
        manifest: JsonObject = {"order": order}
        with patch_evidence(gate, "read_json", side_effect=lambda path: files[str(path)]):
            gate._v3_worker_runtime_execution(bundle, expected, manifest, context)
            candidate = gate._objects(order[1]["workerAttempts"], "candidate attempts")[0]
            candidate_lifecycle = files["/candidate-lifecycle"]
            candidate_execution = json_object(candidate["runtimeExecution"])
            self.assertEqual(gate.validate_worker_runtime_environment(
                candidate_execution, non_metadata_environment_sha="b" * 64,
                metadata_values=values,
            ), "e" * 64)
            with self.assertRaisesRegex(ValueError, "process environment differs"):
                gate.validate_worker_runtime_environment(
                    candidate_execution, non_metadata_environment_sha="0" * 64,
                    metadata_values=values,
                )
            with self.assertRaisesRegex(ValueError, "process environment differs"):
                gate.validate_worker_runtime_environment(
                    candidate_execution, non_metadata_environment_sha="b" * 64,
                    metadata_values=values, non_metadata_key_names=["OTHER"],
                )
            with self.assertRaisesRegex(ValueError, "metadata values differ"):
                gate.validate_worker_runtime_environment(
                    candidate_execution, non_metadata_environment_sha="b" * 64,
                    metadata_values={},
                )
            self.assertEqual(
                gate.validate_v3_worker_runtime_execution(
                    expected, context, "candidate", candidate, candidate_lifecycle,
                    expected_environment_sha="e" * 64,
                ),
                "e" * 64,
            )
            with self.assertRaisesRegex(ValueError, "environment changed"):
                gate.validate_v3_worker_runtime_execution(
                    expected, context, "candidate", candidate, candidate_lifecycle,
                    expected_environment_sha="f" * 64,
                )
            baseline = gate._objects(order[0]["workerAttempts"], "test worker attempts")[0]
            execution = json_object(baseline["runtimeExecution"])
            execution["metadataValuesSha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "process environment differs"):
                gate._v3_worker_runtime_execution(bundle, expected, manifest, context)
            execution["metadataValuesSha256"] = gate._v3_json_digest(values)
            del execution["binaryIdentityBefore"]
            with self.assertRaisesRegex(ValueError, "runtime execution differs"):
                gate._v3_worker_runtime_execution(bundle, expected, manifest, context)

    def test_bundle_relative_build_artifact_pin_requires_matching_transport_sha(self) -> None:
        bundle = gate.Bundle(self.bundle)
        row = json_object(json_array_at(self.transport, "files")[0])
        reference = bundle.relative_reference(row["relativePath"], row["sha256"])
        self.assertEqual(bundle.file(reference).read_bytes(),
                         (self.bundle / str(row["relativePath"])).read_bytes())
        with self.assertRaisesRegex(ValueError, "bundle-relative file pin mismatch"):
            bundle.relative_reference(row["relativePath"], "0" * 64)

    def test_bundle_original_path_rejects_relative_and_duplicate_logical_paths(self) -> None:
        def invalid_bundle(original_paths: list[str]) -> Path:
            directory = self.root / "invalid-original-paths"
            rows = []
            for index, original in enumerate(original_paths):
                relative = f"payload/{index}.bin"
                payload = directory / relative
                payload.parent.mkdir(parents=True, exist_ok=True)
                payload.write_bytes(f"payload-{index}".encode())
                rows.append({"originalPath": original, "relativePath": relative,
                             "sha256": gate.sha256(payload)})
            (directory / "bundle.json").write_text(json.dumps({
                "schema": "krr-html-performance-release-bundle-v1", "files": rows,
            }))
            return directory

        with self.assertRaisesRegex(ValueError, "duplicate/nonabsolute original path"):
            gate.Bundle(invalid_bundle(["relative/source.json"]))
        with self.assertRaisesRegex(ValueError, "duplicate/nonabsolute original path"):
            gate.Bundle(invalid_bundle(["/captured/duplicate.json", "/captured/duplicate.json"]))

    def test_catalog_capture_binary_proof_transports_one_bound_closure(self) -> None:
        manifest, _, proof_ref, original_report, binary_ref, current_report = (
            self._catalog_capture_proof_fixture()
        )
        refs = gate.validate_catalog_binary_proof(
            manifest, gate.Bundle(self.bundle).file,
        )
        self.assertEqual(refs.proof_ref, proof_ref)
        self.assertEqual(refs.build_report_ref, original_report)
        self.assertEqual(refs.binary_ref, binary_ref)
        self.assertEqual(refs.current_build_report_ref, current_report)
