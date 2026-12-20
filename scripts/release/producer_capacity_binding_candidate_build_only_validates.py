from __future__ import annotations

import platform
import subprocess
from pathlib import Path
from unittest.mock import patch
from collections.abc import Sequence
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_capacity_binding_unit_tests_fixture import CapacityBindingUnitTestsFixture
from producer_gate_fixture import producer


class CapacityBindingUnitTestsCandidateBuildOnlyValidatesCases(CapacityBindingUnitTestsFixture):
    def test_candidate_build_only_validates_bundle_without_html_acceptance(self) -> None:
        initial: gate.JsonObject = {"head": "a" * 40, "files": [], "inventoryDigest": "b" * 64}
        facts: gate.JsonObject = {"binarySha256": "c" * 64, "buildArtifactSha256": "d" * 64}
        output = self.root / "tmp/candidate-proof"
        binding = self.binding()

        def build(_root: Path, _harness: Path, arm: str, _binding: object,
                  _records: gate.SourceRecords, build_output: Path) -> typed_producer.ArmBuildResult:
            self.assertEqual(arm, "candidate")
            binary = build_output / "binary" / "krr-html-performance-harness"
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b"candidate binary")
            raw = build_output / "cargo.jsonl"
            raw.write_bytes(b"build raw")
            return typed_producer.ArmBuildResult([], binary, gate.sha256(binary),
                {"schema": "krr-html-performance-build-artifact-v2", "arm": arm},
                [{"path": str(raw), "sha256": gate.sha256(raw)}])

        def git_query(_root: Path, _args: Sequence[str],
                      _input_bytes: bytes | None, _text: bool) -> str:
            return ""

        with patch.object(platform, "system", return_value="Darwin"), \
             patch.object(platform, "machine", return_value="arm64"), \
             patch.object(producer, "_make_git_query",
                          return_value=git_query), \
             patch.object(producer, "source", side_effect=[initial, initial, initial, initial]), \
             patch.object(producer, "_measurement_command",
                          return_value=subprocess.CompletedProcess(
                              ["just", "runtime-bundle-check"], 0, b"", b"",
                          )) as command, \
             patch.object(producer, "load_capacity_binding", return_value=binding), \
             patch.object(producer, "guarded_arm_build", side_effect=build) as build_call, \
             patch_evidence(gate, "current_source", return_value={}), \
             patch_evidence(gate, "LOCK_SHA", self.lock_sha), \
             patch_evidence(gate, "validate_candidate_build_proof",
                          return_value=facts) as validate, \
             patch.object(producer, "_validate_catalog_capture_envelope",
                          side_effect=AssertionError), \
             patch_evidence(gate, "verify", side_effect=AssertionError), \
             patch.object(producer, "await_quiet", side_effect=AssertionError):
            result = producer.produce_candidate_build_proof(
                self.root, output, self.document, gate.sha256(self.document),
            )

        self.assertEqual(build_call.call_args.args[2], "candidate")
        self.assertEqual(command.call_args.args[0], ["just", "runtime-bundle-check"])
        self.assertEqual(validate.call_count, 1)
        self.assertIs(validate.call_args.kwargs["git_query"], git_query)
        self.assertEqual(result["htmlPerformanceAcceptance"], "not-evaluated")
        self.assertNotIn("performanceAccepted", result)
        self.assertNotIn("acceptance", result)
        self.assertEqual(result["candidateBuildFacts"], facts)
        binary_pin = gate._object(result["candidateProbeBinary"], "candidate binary pin")
        binary_path = Path(gate._text(binary_pin["path"], "candidate binary path"))
        self.assertEqual(binary_path.read_bytes(), b"candidate binary")
