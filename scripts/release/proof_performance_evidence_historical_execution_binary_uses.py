from __future__ import annotations

import hashlib
import json
from unittest.mock import patch
import html_performance_remote_evidence as remote_evidence
import html_performance_remote_admission as remote_admission
import html_performance_fresh_reference as fresh_reference
import html_performance_reference as reference_domain
import verify_html_performance_evidence as canonical_gate
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_object


class PerformanceEvidenceTestHistoricalExecutionBinaryUsesCases(PerformanceEvidenceTestFixture):
    def test_historical_execution_binary_uses_authenticated_original_transport(self) -> None:
        logical = "/captured/original-binary"
        transported = "/captured/old-bundle/payload/binary"
        original = self.add_file(logical, "history/original", b"binary")
        self.add_file(transported, "history/transported", b"binary")
        candidate = self.add_file("/captured/candidate", "history/candidate", b"candidate")
        manifest = self.add_file("/captured/old-bundle/bundle.json", "history/bundle.json", {
            "schema": "krr-html-performance-release-bundle-v1", "head": self.head,
            "files": [{"originalPath": logical, "relativePath": "payload/binary", "sha256": original["sha256"]}],
        })
        wrapper = self.add_file("/captured/wrapper", "history/wrapper", {
            "frozenBinary": original, "sourceBundleManifest": manifest})
        candidate_build = self.add_file("/captured/candidate-build", "history/candidate-build",
                                        {"frozenBinary": candidate})
        self.save_transport()
        role = "reference-history-record"
        expected: JsonObject = {"referenceParent": {"role": role, "armId": role, "recordId": "record",
            "referenceKind": "accepted-history-candidate", "originalArm": "candidate", "publishedSdk": False,
            "wrapperRef": wrapper}, "arms": {role: {"build_artifact_ref": wrapper, "binary_sha256": original["sha256"]},
                "candidate": {"build_artifact_ref": candidate_build}}}
        validated: dict[str, JsonObject] = {"baseline": {"head": self.head, "binarySha256": original["sha256"],
                                                        "buildArtifactSha256": wrapper["sha256"]}}
        bundle = gate.Bundle(self.bundle)
        binaries = gate.execution_binary_refs(bundle, expected, validated)
        self.assertEqual(binaries, {"baseline": {"path": transported, "sha256": original["sha256"]},
                                    "candidate": candidate})
        gate.require_execution_binary_role({"executable": transported, "executable_sha256": original["sha256"]},
                                           binaries["baseline"])
        for role_name, path, sha in (("baseline", logical, original["sha256"]),
                                      ("candidate", transported, candidate["sha256"])):
            with self.subTest(role=role_name), self.assertRaisesRegex(ValueError, "execution binary differs"):
                gate.require_execution_binary_role({"executable": path, "executable_sha256": sha}, binaries[role_name])
        for changed in ({}, {"baseline": {**validated["baseline"], "buildArtifactSha256": "0" * 64}},
                        {"baseline": {**validated["baseline"], "binarySha256": "0" * 64}}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                gate.execution_binary_refs(bundle, expected, changed)
        original_json = bundle.json
        def invalid_mapping(ref: object) -> JsonObject:
            value = json_object(original_json(ref))
            if ref == manifest:
                return {**value, "files": [{"originalPath": logical, "relativePath": "../binary",
                                            "sha256": original["sha256"]}]}
            return value
        with patch.object(bundle, "json", side_effect=invalid_mapping):
            with self.assertRaisesRegex(ValueError, "historical binary transport path differs"):
                gate.execution_binary_refs(bundle, expected, validated)

    def test_remote_candidate_binds_historical_lock_to_selected_git_and_snapshot(self) -> None:
        current_lock = self.root / gate.HARNESS_ROOT / "Cargo.lock"
        old = current_lock.read_bytes() + b"\n# historical fixture\n"
        old_sha = hashlib.sha256(old).hexdigest()
        selection = reference_domain.ActiveReference("active", self.head, "b" * 64, "c" * 64,
                                                     {"lockSha256": old_sha})
        rows = [{"path": gate.HARNESS_ROOT + "Cargo.lock", "sha256": old_sha, "size": len(old)}]
        records = {gate.HARNESS_ROOT + "Cargo.lock": (old_sha, len(old))}
        before = self.add_file("/remote/old-source", "remote/old-source", {"head": self.head, "root": str(self.root)})
        snapshot = self.add_file("/remote/old-snapshot", "remote/old-snapshot", {"records": rows,
            "digest": hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()})
        proof = {"schema": "krr-html-performance-build-artifact-v3", "arm": "candidate", "buildExit": 0,
                 "lockSha256": old_sha, "sourceBeforeRef": before, "sourceSnapshotRef": snapshot}
        ref = self.add_file("/remote/old-build", "remote/old-build", proof)
        self.save_transport()
        bundle = gate.Bundle(self.bundle)
        with patch.object(remote_evidence, "LOCK_SHA", gate.sha256(current_lock)), \
             patch.object(remote_evidence, "_historical_reference_source", return_value=records), \
             patch.object(remote_evidence, "current_source", return_value=records), \
             patch_evidence(canonical_gate, "git", return_value=old.decode()):
            with self.assertRaisesRegex(ValueError, "remote tool launcher"):
                remote_evidence.validate_remote_candidate_build(bundle, self.root, ref, self.head, historical=selection)
            with self.assertRaisesRegex(ValueError, "remote candidate lock differs"):
                remote_evidence.validate_remote_candidate_build(bundle, self.root, ref, self.head)
            wrong = selection._replace(build_pins={"lockSha256": "0" * 64})
            with self.assertRaisesRegex(ValueError, "historical lock pin differs"):
                remote_evidence.validate_remote_candidate_build(bundle, self.root, ref, self.head, historical=wrong)

    def test_fresh_reference_source_proof_inputs_are_bound_to_measurement_context(self) -> None:
        fields = ("controllerSourceBeforeRef", "selectedSourceProofRef", "sourceBeforeRef", "sourceSnapshotRef")
        pins = [self.add_file(f"/fresh/{field}.json", f"fresh/{field}.json", {"field": field}) for field in fields]
        proof: JsonObject = dict(zip(fields, pins, strict=True))
        context = self.add_file("/fresh/context.json", "fresh/context.json", {
            "inputs": [{**pin, "exists": True} for pin in pins]})
        self.save_transport()
        expected: JsonObject = {"referenceParent": {"sourceRefs": pins},
                                "sourcePair": {"before": pins[0]}, "endpointRefs": {"before": context}}
        bundle = gate.Bundle(self.bundle)
        fresh_reference.require_fresh_source_inputs(bundle, expected, proof)
        wrong = dict(proof)
        wrong["sourceSnapshotRef"] = pins[2]
        with self.assertRaisesRegex(ValueError, "role declarations differ"):
            fresh_reference.require_fresh_source_inputs(bundle, expected, wrong)
        expected["sourcePair"] = {"before": pins[1]}
        with self.assertRaisesRegex(ValueError, "controller source differs"):
            fresh_reference.require_fresh_source_inputs(bundle, expected, proof)

    def test_remote_baseline_cannot_switch_to_sdk_or_unselected_history(self) -> None:
        selection = reference_domain.ActiveReference("active", "a" * 40, "b" * 64, "c" * 64, {})
        cases: list[JsonObject] = [{}, {"referenceParent": {"role": "reference-history-other",
                                   "armId": "reference-history-other", "recordId": "other",
                                   "referenceKind": "accepted-history-candidate", "publishedSdk": False,
                                   "originalArm": "candidate"}}]
        with patch.object(reference_domain, "active_reference_at_commit", return_value=selection):
            for expected in cases:
                with self.subTest(expected=expected), \
                     self.assertRaisesRegex(ValueError, "remote baseline is not the active history reference"):
                    remote_evidence.validate_remote_history_baseline(
                        gate.Bundle(self.bundle), self.root, expected, self.head)

    def test_formal_verifier_rejects_untrusted_remote_context(self) -> None:
        with self.assertRaisesRegex(ValueError, "remote evidence context differs"):
            gate._verify(self.bundle, self.root, require_catalog=True, remote_context={})
        with self.assertRaisesRegex(ValueError, "remote evidence context is unauthenticated"):
            remote_admission.RemoteEvidenceContext(self.head, "0" * 64, {}, authority=object())
