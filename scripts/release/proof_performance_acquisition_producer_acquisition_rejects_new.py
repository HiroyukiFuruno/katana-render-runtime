from __future__ import annotations

from proof_performance_acquisition_test_fixture import PerformanceAcquisitionTestFixture
from performance_gate_fixture import gate


class PerformanceAcquisitionTestProducerAcquisitionRejectsNewCases(PerformanceAcquisitionTestFixture):
    def test_producer_acquisition_rejects_new_success_during_download(self) -> None:
        self.assert_download_race_rejected("producer_new_success")

    def test_producer_acquisition_rejects_same_id_rerun_during_download(self) -> None:
        self.assert_download_race_rejected("producer_same_id_rerun")

    def test_producer_acquisition_rejects_same_second_during_download(self) -> None:
        self.assert_download_race_rejected("producer_same_second")

    def test_completed_acquisition_rejects_invalid_calendar(self) -> None:
        self.assert_invalid_calendar_rejected("invalid_calendar")

    def test_producer_acquisition_rejects_invalid_calendar(self) -> None:
        self.assert_invalid_calendar_rejected("producer_invalid_calendar")

    def test_later_attempt_of_older_run_blocks_old_success(self) -> None:
        with self.assertRaisesRegex(gate.PendingEvidence, "still running"):
            self.acquire_case("older_run_rerun")
        self.assertFalse(self.destination.exists())

    def test_current_producer_success_before_workflow_completion(self) -> None:
        self.acquire_case("producer_success")
        self.assertEqual(gate._verify_legacy_diagnostic(self.destination, self.fixture.root)["checks"], 60)

    def test_current_producer_can_use_verified_local_evidence(self) -> None:
        self.acquire_case("producer_local_success")
        self.assertEqual(gate.read_json(self.destination / "acquisition.json")["kind"],
                         "owner-local-html-performance")
        self.assertFalse(any(path.endswith("/artifacts?per_page=100") for path in self.calls))

    def test_current_producer_prefers_ci_artifact_when_ci_did_not_reuse_local_evidence(self) -> None:
        self.acquire_case("producer_local_not_used")
        self.assertTrue(any(path.endswith("/artifacts?per_page=100") for path in self.calls))

    def test_completed_pr_can_use_verified_local_evidence(self) -> None:
        self.acquire_case("manual_local_success")
        self.assertEqual(gate.read_json(self.destination / "acquisition.json")["kind"],
                         "owner-local-html-performance")
        self.assertFalse(any(path.endswith("/artifacts?per_page=100") for path in self.calls))

    def test_completed_master_can_use_verified_merged_local_evidence(self) -> None:
        self.acquire_case("master_local_success")
        self.assertEqual(gate.read_json(self.destination / "acquisition.json"), {
            "repository": self.repository,
            "head": self.fixture.head,
            "runId": 101,
            "runAttempt": 1,
            "kind": "owner-local-html-performance",
        })
        self.assertFalse(any(path.endswith("/artifacts?per_page=100") for path in self.calls))

    def test_completed_master_rejects_invalid_reported_local_evidence(self) -> None:
        with self.assertRaisesRegex(ValueError, "master CI local evidence is invalid"):
            self.acquire_case("master_local_invalid")
        self.assertFalse(self.destination.exists())

    def test_completed_pr_local_proof_requires_matching_pr_and_successful_jobs(self) -> None:
        with self.assertRaises(ValueError):
            self.acquire_case("manual_local_skipped_dependency")
        self.assertFalse(self.destination.exists())

    def test_completed_pr_expired_or_unavailable_proof_uses_artifact(self) -> None:
        for case in ("manual_local_expired", "manual_local_api_failure", "manual_local_push",
                     "manual_local_wrong_head", "manual_local_no_pr", "manual_local_multiple_pr",
                     "manual_local_wrong_repo"):
            with self.subTest(case=case):
                self.destination = self.fixture.root.parent / case
                self.calls.clear()
                self.acquire_case(case)
                self.assertTrue(any(path.endswith("/artifacts?per_page=100") for path in self.calls))

    def test_local_evidence_still_requires_every_completed_dependency(self) -> None:
        with self.assertRaisesRegex(ValueError, "dependency did not succeed"):
            self.acquire_case("producer_local_skipped_dependency")
        self.assertFalse(self.destination.exists())

    def test_current_producer_requires_exact_pr_head(self) -> None:
        with self.assertRaisesRegex(ValueError, "PR head/base binding"):
            self.acquire_case("producer_wrong_head")
        self.assertFalse(self.destination.exists())

    def test_current_producer_cannot_be_used_by_publication_job(self) -> None:
        with self.assertRaisesRegex(ValueError, "only for PR preflight"):
            self.acquire_case("producer_wrong_job")
        self.assertFalse(self.destination.exists())

    def test_current_producer_requires_every_completed_dependency(self) -> None:
        with self.assertRaisesRegex(ValueError, "dependency did not succeed"):
            self.acquire_case("producer_skipped_dependency")
        self.assertFalse(self.destination.exists())

    def test_matching_run_artifact_and_raw_bundle_pass(self) -> None:
        self.acquire_case("success")
        self.assertEqual(gate._verify_legacy_diagnostic(self.destination, self.fixture.root)["checks"], 60)
        self.assertEqual(gate.read_json(self.destination / "acquisition.json"), {"repository": self.repository, "head": self.fixture.head, "runId": 101, "runAttempt": 1, "artifactId": 202, "artifactDigest": self.artifact_digest})

    def test_pending_run_does_not_download_artifact(self) -> None:
        with self.assertRaisesRegex(gate.PendingEvidence, "still running"):
            self.acquire_case("pending")
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(self.destination.exists())

    def test_failed_run_does_not_download_artifact(self) -> None:
        with self.assertRaisesRegex(ValueError, "CI attempt failed"):
            self.acquire_case("failed")
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(self.destination.exists())

    def test_foreign_repository_is_not_current_source_evidence(self) -> None:
        with self.assertRaisesRegex(gate.PendingEvidence, "has not started"):
            self.acquire_case("foreign_repository")
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(self.destination.exists())

    def test_artifact_digest_mismatch_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "artifact digest absent/mismatch"):
            self.acquire_case("digest_mismatch")
        self.assertFalse((self.destination / "bundle.json").exists())

    def test_remote_transport_rejects_wrong_head_changed_payload_and_extra_files(self) -> None:
        for case, message in (("remote_wrong_head", "remote bundle HEAD differs"),
                              ("remote_changed_payload", "transport file hash mismatch"),
                              ("remote_extra_file", "remote bundle archive inventory differs")):
            with self.subTest(case=case):
                self.destination = self.fixture.root.parent / case
                with self.assertRaisesRegex(ValueError, message):
                    self.acquire_case(case)

    def test_zip_traversal_is_rejected_before_extraction(self) -> None:
        with self.assertRaisesRegex(ValueError, "unsafe/duplicate archive path"):
            self.acquire_case("zip_traversal")
        self.assertFalse((self.fixture.root.parent / "escape").exists())
        self.assertFalse((self.destination / "bundle.json").exists())
