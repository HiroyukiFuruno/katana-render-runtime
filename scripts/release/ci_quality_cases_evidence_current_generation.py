from __future__ import annotations

import copy
from ci_quality_cases_evidence_base import MODULE, REPOSITORY, BASE, HEAD, HEAD_REF, RUN_ID, WORKFLOW_RUNS_PATH, ARTIFACTS_PATH, ARTIFACT_URL, object_mapping, mapping_field, sequence_field, mapping_item, integer_field, payloads
from ci_quality_cases_evidence_support import SequenceFetcher, EvidenceVerificationBase


class GenerationFenceTests(EvidenceVerificationBase):
    def test_queries_only_current_head_runs_without_historical_pages(self) -> None:
        responses = payloads()
        fetcher = SequenceFetcher(responses)
        result = MODULE.verify_quality_evidence(
            fetcher,
            SequenceFetcher(responses),
            repository=REPOSITORY,
            pull_request=90,
            base_sha=BASE,
            head_sha=HEAD,
            head_ref=HEAD_REF,
        )
        self.assertEqual(result["run_id"], str(RUN_ID))
        self.assertEqual(fetcher.calls.count(WORKFLOW_RUNS_PATH), 4)
        self.assertFalse(any("actions/workflows" in path and "page=2" in path for path in fetcher.calls))

    def test_accepts_exact_same_head_quality_evidence(self) -> None:
        self.assertEqual(self.verify(), {"run_id": "123", "run_attempt": "1", "head_sha": HEAD})

    def test_rejects_stable_duplicate_named_artifact(self) -> None:
        responses = payloads()
        metadata = object_mapping(responses[ARTIFACTS_PATH])
        artifacts = sequence_field(metadata, "artifacts")
        duplicate = copy.deepcopy(mapping_item(artifacts, 0))
        duplicate["id"] = integer_field(duplicate, "id") + 1
        artifacts.append(duplicate)
        metadata["total_count"] = 2
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "absent or ambiguous"):
            self.verify(responses)

    def test_rejects_stable_incomplete_artifact_page(self) -> None:
        responses = payloads()
        object_mapping(responses[ARTIFACTS_PATH])["total_count"] = 2
        with self.assertRaisesRegex(MODULE.EvidenceError, "incomplete or paginated"):
            self.verify(responses)

    def test_rejects_stable_expired_artifact(self) -> None:
        responses = payloads()
        mapping_item(sequence_field(responses[ARTIFACTS_PATH], "artifacts"), 0)["expired"] = True
        with self.assertRaisesRegex(MODULE.EvidenceError, "metadata is invalid"):
            self.verify(responses)

    def test_rejects_stable_noninteger_artifact_id(self) -> None:
        responses = payloads()
        mapping_item(sequence_field(responses[ARTIFACTS_PATH], "artifacts"), 0)["id"] = True
        with self.assertRaisesRegex(MODULE.EvidenceError, "metadata is invalid"):
            self.verify(responses)

    def test_rereads_pull_identity_after_ci_job_verification(self) -> None:
        responses = payloads()
        fetcher = SequenceFetcher(responses)
        MODULE.verify_quality_evidence(
            fetcher,
            SequenceFetcher(responses),
            repository=REPOSITORY,
            pull_request=90,
            base_sha=BASE,
            head_sha=HEAD,
            head_ref=HEAD_REF,
        )
        pull_path = "repos/owner/repository/pulls/90"
        self.assertEqual(fetcher.calls[-4:-2], [pull_path, pull_path])
        self.assertLess(
            fetcher.calls.index("repos/owner/repository/actions/runs/123/jobs?per_page=100&page=1"),
            len(fetcher.calls) - 2,
        )

    def test_final_fence_rejects_new_generation_after_job_verification(self) -> None:
        for rerun in (False, True):
            for status, conclusion, error_type, message in (
                ("in_progress", None, MODULE.EvidencePendingError, "still in progress"),
                ("completed", "failure", MODULE.EvidenceError, "completed unsuccessfully"),
                ("completed", "success", MODULE.EvidencePendingError, "generation changed"),
            ):
                with self.subTest(rerun=rerun, status=status, conclusion=conclusion):
                    responses = payloads()
                    initial = object_mapping(responses[WORKFLOW_RUNS_PATH])
                    final = copy.deepcopy(initial)
                    workflow_runs = sequence_field(final, "workflow_runs")
                    newer = copy.deepcopy(mapping_item(workflow_runs, 0))
                    newer.update(status=status, conclusion=conclusion)
                    newer["run_started_at"] = "2026-10-01T12:01:00Z"
                    if rerun:
                        newer["run_attempt"] = integer_field(newer, "run_attempt") + 1
                        final["workflow_runs"] = [newer]
                    else:
                        newer["id"] = integer_field(newer, "id") + 1
                        workflow_runs.append(newer)
                        final["total_count"] = integer_field(final, "total_count") + 1
                    responses[WORKFLOW_RUNS_PATH] = [initial, initial, final, final]
                    with self.assertRaisesRegex(error_type, message):
                        self.verify(responses)

    def test_final_fence_reads_generation_after_artifact_and_jobs(self) -> None:
        responses = payloads()
        fetcher = SequenceFetcher(responses)
        MODULE.verify_quality_evidence(
            fetcher, fetcher, repository=REPOSITORY, pull_request=90,
            base_sha=BASE, head_sha=HEAD, head_ref=HEAD_REF,
        )
        self.assertEqual(fetcher.calls[-2:], [WORKFLOW_RUNS_PATH, WORKFLOW_RUNS_PATH])
        self.assertLess(fetcher.calls.index(ARTIFACT_URL), len(fetcher.calls) - 4)
        self.assertLess(
            max(index for index, path in enumerate(fetcher.calls) if "/jobs?" in path),
            len(fetcher.calls) - 4,
        )

    def test_rejects_changed_second_read(self) -> None:
        responses = payloads()
        original = object_mapping(responses["repos/owner/repository/pulls/90"])
        changed = copy.deepcopy(original)
        mapping_field(changed, "head")["sha"] = "c" * 40
        responses["repos/owner/repository/pulls/90"] = [original, changed]
        with self.assertRaisesRegex(MODULE.EvidenceError, "head SHA does not match"):
            self.verify(responses)
