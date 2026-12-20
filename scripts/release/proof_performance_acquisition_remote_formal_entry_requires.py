from __future__ import annotations

import json
import subprocess
from unittest.mock import patch
import html_performance_remote_evidence as remote_evidence
import html_performance_remote_admission as remote_admission
import html_performance_attestation as attestation
import verify_html_performance_evidence as canonical_gate
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_acquisition_test_fixture import PerformanceAcquisitionTestFixture
from performance_gate_fixture import gate


class PerformanceAcquisitionTestRemoteFormalEntryRequiresCases(PerformanceAcquisitionTestFixture):
    def test_remote_formal_entry_requires_the_full_recomputed_result_to_match_receipt(self) -> None:
        first = gate.read_json(self.fixture.expected_paths[0])
        candidate = gate._object(gate._object(first["arms"], "fixture arms")["candidate"], "candidate arm")
        build: JsonObject = {"binarySha256": candidate["binary_sha256"],
                             "sourceSnapshotSha256": candidate["source_snapshot_sha256"]}
        result: JsonObject = {"head": self.fixture.head, "performanceNonregression": True,
                              "memoryPolicyVersion": "html-memory-v6",
                              "htmlStage90": {"acceptance": True, "fontIdentityEquivalence": "established"}}
        with patch.object(attestation, "verify_remote_attestation"), \
             patch.object(remote_evidence, "extract_remote_transport"), \
             patch.object(remote_evidence, "validate_producer_verification_receipt", return_value=result), \
             patch.object(remote_evidence, "validate_remote_candidate_build", return_value=build), \
             patch.object(remote_evidence, "validate_remote_history_baseline", return_value={}), \
             patch_evidence(canonical_gate, "_require_catalog_attempt_set"), \
             patch_evidence(canonical_gate, "_verify", return_value=result) as verify:
            verified = remote_admission.verify_authenticated_remote(
                self.fixture.bundle, self.fixture.root / "artifact.zip", self.fixture.root,
                self.repository, {}, "artifact", self.fixture.head)
            self.assertEqual(verified, result)
            self.assertIsInstance(verify.call_args.kwargs["remote_context"], remote_admission.RemoteEvidenceContext)
            self.assertEqual(verify.call_args.kwargs["memory_policy_version"], "html-memory-v6")
            verify.return_value = {**result, "head": "b" * 40}
            with self.assertRaisesRegex(ValueError, "remote formal result differs"):
                remote_admission.verify_authenticated_remote(
                    self.fixture.bundle, self.fixture.root / "artifact.zip", self.fixture.root,
                    self.repository, {}, "artifact", self.fixture.head)

    def test_attestation_requires_exact_signed_run_attempt_and_subject(self) -> None:
        archive = self.fixture.root.parent / "attested.zip"
        archive.write_bytes(b"signed artifact")
        name = "paired-artifact"
        run: JsonObject = {"id": 101, "run_attempt": 2, "head_sha": "a" * 40,
                           "event": "push", "head_branch": "release/v0.4.24"}
        statement: JsonObject = {"predicateType": "https://slsa.dev/provenance/v1",
            "subject": [{"name": name, "digest": {"sha256": gate.sha256(archive)}}],
            "predicate": {"runDetails": {"metadata": {
                "invocationId": "https://github.com/owner/repo/actions/runs/101/attempts/2"}}}}
        source_ref = "refs/heads/release/v0.4.24"
        workflow_uri = "https://github.com/owner/repo/.github/workflows/test-and-build.yml@" + source_ref
        certificate: JsonObject = {"runInvocationURI": "https://github.com/owner/repo/actions/runs/101/attempts/2",
            "sourceRepositoryDigest": "a" * 40, "buildSignerDigest": "b" * 40, "buildConfigDigest": "c" * 40,
            "sourceRepositoryURI": "https://github.com/owner/repo", "sourceRepositoryRef": source_ref,
            "runnerEnvironment": "github-hosted", "buildSignerURI": workflow_uri, "buildConfigURI": workflow_uri}
        row: JsonObject = {"attestation": {"bundle": True}, "verificationResult": {
            "signature": {"certificate": certificate}, "verifiedTimestamps": [], "statement": statement}}
        def verified() -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess([], 0, stdout=json.dumps([row]), stderr="")
        with patch.object(gate.subprocess, "run", side_effect=lambda *_args, **_kwargs: verified()) as command, \
             patch.object(attestation, "_require_reviewed_workflow_blob"):
            attestation.verify_remote_attestation(archive, self.fixture.root, self.repository, run, name, "a" * 40)
            argv = command.call_args.args[0]
            self.assertIn("--deny-self-hosted-runners", argv)
            run["run_attempt"] = 3
            with self.assertRaisesRegex(ValueError, "certificate run or subject differs"):
                attestation.verify_remote_attestation(archive, self.fixture.root, self.repository, run, name, "a" * 40)
            run["run_attempt"] = 2
            with self.assertRaisesRegex(ValueError, "certificate run or subject differs"):
                attestation.verify_remote_attestation(archive, self.fixture.root, self.repository, run, "other", "a" * 40)

    def test_pr_attestation_uses_merge_certificate_and_independent_checkout_head(self) -> None:
        archive = self.fixture.root.parent / "pr-attested.zip"
        archive.write_bytes(b"signed artifact")
        head, base, merge, signer = (character * 40 for character in "abcd")
        run: JsonObject = {"id": 101, "run_attempt": 1, "head_sha": head, "event": "pull_request",
                           "head_branch": "release/v0.4.24",
                           "pull_requests": [{"number": 7, "base": {"sha": base}, "head": {"sha": head}}]}
        ref = "refs/pull/7/merge"
        uri = "https://github.com/owner/repo/.github/workflows/test-and-build.yml@" + ref
        signer_uri = "https://github.com/owner/repo/.github/workflows/test-and-build.yml@refs/heads/release/v0.4.24"
        certificate: JsonObject = {"runInvocationURI": "https://github.com/owner/repo/actions/runs/101/attempts/1",
            "sourceRepositoryDigest": merge, "buildSignerDigest": signer, "buildConfigDigest": merge,
            "sourceRepositoryURI": "https://github.com/owner/repo", "sourceRepositoryRef": ref,
            "runnerEnvironment": "github-hosted", "buildSignerURI": signer_uri, "buildConfigURI": uri}
        statement: JsonObject = {"predicateType": "https://slsa.dev/provenance/v1",
            "subject": [{"name": "artifact", "digest": {"sha256": gate.sha256(archive)}}],
            "predicate": {"runDetails": {"metadata": {"invocationId": certificate["runInvocationURI"]}}}}
        row: JsonObject = {"attestation": {"bundle": True}, "verificationResult": {
            "signature": {"certificate": certificate}, "verifiedTimestamps": [], "statement": statement}}
        completed = subprocess.CompletedProcess([], 0, stdout=json.dumps([row]), stderr="")
        commit: JsonObject = {"sha": merge, "parents": [{"sha": base}, {"sha": head}]}
        with patch.object(gate.subprocess, "run", return_value=completed), \
             patch.object(attestation, "_github_json", return_value=commit), \
             patch.object(attestation, "_require_reviewed_workflow_blob") as workflow:
            attestation.verify_remote_attestation(archive, self.fixture.root, self.repository, run, "artifact", head)
            self.assertEqual({call.args[2] for call in workflow.call_args_list}, {merge, signer})
            certificate["runInvocationURI"] = "https://github.com/owner/repo/actions/runs/102/attempts/1"
            completed.stdout = json.dumps([row])
            with self.assertRaisesRegex(ValueError, "certificate run or subject differs"):
                attestation.verify_remote_attestation(archive, self.fixture.root, self.repository, run, "artifact", head)

    def test_producer_receipt_requires_bound_head_role_scope_and_manifest(self) -> None:
        directory = self.fixture.root.parent / "receipt-fixture"
        directory.mkdir()
        manifest = directory / "bundle.json"
        manifest.write_text(json.dumps({"schema": "krr-html-performance-release-bundle-v1",
                                        "head": self.fixture.head, "files": [], "attempts": [{}] * 84}))
        result: JsonObject = {"head": self.fixture.head, "conditions": 84, "candidateConditions": 84,
                              "checks": 1680, "performanceNonregression": True,
                              "htmlStage90": {"acceptance": True, "fontIdentityEquivalence": "established"}}
        receipt: JsonObject = {"schema": "krr-html-performance-producer-verification-v1",
                               "role": "producer-formal-verification", "head": self.fixture.head,
                               "bundleManifestSha256": gate.sha256(manifest), "result": result}
        path = directory / "producer-verification.json"
        path.write_text(json.dumps(receipt))
        self.assertEqual(remote_evidence.validate_producer_verification_receipt(directory, self.fixture.head), result)
        for field, value in (("role", "other"), ("head", "b" * 40), ("bundleManifestSha256", "0" * 64)):
            with self.subTest(field=field):
                changed = dict(receipt)
                changed[field] = value
                path.write_text(json.dumps(changed))
                with self.assertRaises(ValueError):
                    remote_evidence.validate_producer_verification_receipt(directory, self.fixture.head)
        path.write_text(json.dumps(receipt))
        manifest.write_text(manifest.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "receipt identity differs"):
            remote_evidence.validate_producer_verification_receipt(directory, self.fixture.head)

    def test_completed_acquisition_rejects_new_pending_during_download(self) -> None:
        self.assert_download_race_rejected("new_pending")

    def test_completed_acquisition_rejects_new_success_during_download(self) -> None:
        self.assert_download_race_rejected("new_success")

    def test_completed_acquisition_rejects_same_id_rerun_during_download(self) -> None:
        self.assert_download_race_rejected("same_id_rerun")

    def test_completed_acquisition_rejects_same_second_during_download(self) -> None:
        self.assert_download_race_rejected("same_second")

    def test_producer_acquisition_rejects_new_pending_during_download(self) -> None:
        self.assert_download_race_rejected("producer_new_pending")
