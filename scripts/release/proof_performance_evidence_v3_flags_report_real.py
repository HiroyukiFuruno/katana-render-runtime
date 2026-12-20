from __future__ import annotations

from unittest.mock import Mock
from unittest.mock import patch
import html_performance_remote_evidence as remote_evidence
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_object


class PerformanceEvidenceTestV3FlagsReportRealCases(PerformanceEvidenceTestFixture):
    def test_v3_flags_report_real_cache_and_checkout_changes(self) -> None:
        source = {"path": "/fixed/source", "sha256": "a" * 64}
        snapshot = {"path": "/fixed/snapshot", "sha256": "b" * 64}
        artifact = {"path": "/fixed/artifact", "sha256": "c" * 64}
        fixed = remote_evidence.FixedEpochCandidateOrigin(
            self.head, "d" * 64, "b" * 64, "e" * 64, "c" * 64, "f" * 64, "1" * 64,
        )
        origin: JsonObject = {"bundleManifest": {"path": "/fixed/bundle.json", "sha256": "2" * 64},
            "artifact": artifact, "head": self.head, "source": source, "snapshot": snapshot,
            "binarySha256": fixed.binary_sha256, "lockSha256": fixed.lock_sha256}
        before: JsonObject = {"schema": "krr-html-performance-context-epoch-v3", "epochOrigin": origin,
            "liveCheckout": {"head": "before"}, "inputs": [], "registry": {"version": 1},
            "cache": {"version": 1}, "cacheUnion": {"registry": {"version": 1}, "target": {"version": 1}},
            "scope": {}, "config": [], "preference": {}, "toolContext": {},
            "workerEnvironment": {}, "systemWorkers": {}}
        end: JsonObject = {**before, "liveCheckout": {"head": "after"}, "cache": {"version": 2},
            "cacheUnion": {"registry": {"version": 1}, "target": {"version": 2}}}
        result: JsonObject = {key: True for key in gate.ENDPOINT_FLAGS}
        for key in ("sourceBeforeEqualsEnd", "cacheBeforeEqualsEnd", "cacheUnionBeforeEqualsEnd"):
            result[key] = False
        expected: JsonObject = {"sourcePair": {"schema": "krr-html-performance-source-epoch-v3",
            "epochSourcePair": {"before": source, "snapshot": snapshot}}, "arms": {
                "candidate": {"build_artifact_ref": artifact, "binary_sha256": fixed.binary_sha256,
                    "source_snapshot_sha256": fixed.snapshot_sha256, "lock_sha256": fixed.lock_sha256}}}
        bundle = Mock(spec=gate.Bundle)
        proof: JsonObject = {key: {} for key in ("buildEnvironmentSha256", "toolVersions", "cargoConfigPins",
                                                  "cargoLauncher", "rustcLauncher", "guardPython")}
        bundle.json.side_effect = lambda reference: proof if reference == artifact else {"head": self.head}
        with patch.object(remote_evidence, "validate_fixed_epoch_candidate_origin_reader",
                          return_value=fixed) as verify:
            gate._v3_origin_and_endpoints(bundle, self.root, expected, result, before, end, git_query=None)
            self.assertEqual(verify.call_args.args,
                             (bundle, self.root, origin["bundleManifest"], artifact, self.head))
            bundle.file.side_effect = ValueError("origin bytes differ")
            with self.assertRaisesRegex(ValueError, "origin bytes differ"):
                gate._v3_origin_and_endpoints(bundle, self.root, expected, result, before, end, git_query=None)
            bundle.file.side_effect = None
            forged = {**result, "cacheBeforeEqualsEnd": True}
            with self.assertRaisesRegex(ValueError, "endpoint flag differs"):
                gate._v3_origin_and_endpoints(bundle, self.root, expected, forged, before, end, git_query=None)
            changed_inputs = {**end, "inputs": [{"path": "/changed"}]}
            with self.assertRaisesRegex(ValueError, "endpoint flag differs"):
                gate._v3_origin_and_endpoints(bundle, self.root, expected, result, before, changed_inputs,
                                               git_query=None)

    def test_v3_worker_observations_reject_non_system_dependencies_and_environment(self) -> None:
        import local_macos_tool_provenance as provenance

        pins: dict[str, JsonObject] = {role: {"path": f"/fixed/{role}", "sha256": checksum * 64}
                                      for role, checksum in (("baseline", "a"), ("candidate", "b"))}
        tool: JsonObject = {"platform": "test", "environmentSha256": "c" * 64}
        snapshot = {"path": "/fixed/snapshot", "sha256": "d" * 64}
        expected: JsonObject = {"sourcePair": {"schema": "krr-html-performance-source-epoch-v3",
                                               "epochSourcePair": {"snapshot": snapshot}}}
        observations: JsonObject = {role: {"schema": "krr-html-system-only-worker-observation-v1",
            "worker": pin, "stamp": [1, 2, 0o100755, 10, 3, 4], "platform": "test",
            "environment_sha256": "c" * 64} for role, pin in pins.items()}
        metadata: JsonObject = {"KRR_PERF_RUSTC": "toolContext.rustc",
            "KRR_PERF_CARGO": "toolContext.cargo", "KRR_PERF_ENVIRONMENT_SHA256": "before-context-sha256",
            "KRR_PERF_LOCK_PATH": str(self.root / gate.HARNESS_ROOT / "Cargo.lock"),
            "KRR_PERF_SOURCE_SNAPSHOT_PATH": snapshot["path"]}
        context: JsonObject = {"toolContext": tool, "liveCheckout": {"root": str(self.root)},
            "systemWorkers": observations, "workerEnvironment": {
                "schema": "krr-html-performance-worker-environment-contract-v1",
                "baseEnvironmentSha256": "c" * 64, "metadata": metadata,
                "nonMetadataEnvironmentSha256": "e" * 64, "nonMetadataKeyNames": ["PATH"],
                "nonMetadataKeyNamesSha256": gate._v3_json_digest(["PATH"])}}
        bundle = Mock(spec=gate.Bundle)
        data = self.root / "transport-worker"
        data.write_bytes(b"test bytes")
        bundle.file.return_value = data
        with patch_evidence(gate, "execution_binary_refs", return_value=pins), \
             patch.object(provenance, "_native_dependencies", return_value=(["/usr/lib/libSystem.B.dylib"], [])) as parse:
            gate._v3_worker_observations(bundle, expected, context, {})
            parse.return_value = (["/tmp/injected.dylib"], [])
            with self.assertRaisesRegex(ValueError, "non-system dependencies"):
                gate._v3_worker_observations(bundle, expected, context, {})
            parse.return_value = ([], [])
            bad_context = {**context, "workerEnvironment": {**json_object(context["workerEnvironment"]),
                           "baseEnvironmentSha256": "0" * 64}}
            with self.assertRaisesRegex(ValueError, "environment contract differs"):
                gate._v3_worker_observations(bundle, expected, bad_context, {})
