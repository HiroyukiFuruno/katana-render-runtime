from __future__ import annotations

import copy
from ci_quality_cases_evidence_base import MODULE, REPOSITORY, BASE, HEAD, RUN_ID, WORKFLOW_RUNS_PATH, object_mapping, mapping_field, sequence_field, mapping_item, immutable_base_evidence_archive, payloads
from ci_quality_cases_evidence_support import EvidenceVerificationBase


class RunChronologyTests(EvidenceVerificationBase):
    def test_marks_ci_run_status_change_during_second_read_as_retryable(self) -> None:
        responses = payloads()
        path = WORKFLOW_RUNS_PATH
        first = object_mapping(responses[path])
        second = copy.deepcopy(first)
        run = mapping_item(sequence_field(second, "workflow_runs"), 0)
        run["status"] = "in_progress"
        run["conclusion"] = None
        responses[path] = [first, second]
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "CI evidence changed"):
            self.verify(responses)

    def test_marks_new_current_head_run_during_second_read_as_retryable(self) -> None:
        responses = payloads()
        path = WORKFLOW_RUNS_PATH
        first = object_mapping(responses[path])
        second = copy.deepcopy(first)
        runs = sequence_field(second, "workflow_runs")
        new_run = copy.deepcopy(mapping_item(runs, 0))
        new_run["id"] = RUN_ID + 1
        new_run["status"] = "in_progress"
        new_run["conclusion"] = None
        second["total_count"] = 2
        runs.append(new_run)
        responses[path] = [first, second]
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "CI evidence changed"):
            self.verify(responses)

    def test_rejects_changed_ci_run_binding_during_second_read(self) -> None:
        responses = payloads()
        path = WORKFLOW_RUNS_PATH
        first = object_mapping(responses[path])
        second = copy.deepcopy(first)
        run = mapping_item(sequence_field(second, "workflow_runs"), 0)
        pull = mapping_item(sequence_field(run, "pull_requests"), 0)
        mapping_field(pull, "base")["sha"] = "c" * 40
        responses[path] = [first, second]
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "CI evidence changed") as error:
            self.verify(responses)
        self.assertIsInstance(error.exception, MODULE.EvidencePendingError)

    def test_rejects_incomplete_ci_run_snapshot_during_second_read(self) -> None:
        responses = payloads()
        path = WORKFLOW_RUNS_PATH
        first = object_mapping(responses[path])
        second = copy.deepcopy(first)
        second["total_count"] = 2
        responses[path] = [first, second]
        with self.assertRaisesRegex(MODULE.EvidenceError, "incomplete or paginated") as error:
            self.verify(responses)
        self.assertNotIsInstance(error.exception, MODULE.EvidencePendingError)

    def test_rejects_duplicate_current_head_run_ids(self) -> None:
        responses = payloads()
        runs = object_mapping(responses[WORKFLOW_RUNS_PATH])
        workflow_runs = sequence_field(runs, "workflow_runs")
        runs["total_count"] = 2
        workflow_runs.append(copy.deepcopy(mapping_item(workflow_runs, 0)))
        with self.assertRaisesRegex(MODULE.EvidenceError, "duplicated run ids"):
            self.verify(responses)

    def test_accepts_latest_successful_current_head_run_after_reopen(self) -> None:
        responses = payloads()
        runs = object_mapping(responses[WORKFLOW_RUNS_PATH])
        workflow_runs = sequence_field(runs, "workflow_runs")
        reopened = copy.deepcopy(mapping_item(workflow_runs, 0))
        reopened["id"] = 124
        reopened["run_attempt"] = 1
        reopened["run_started_at"] = "2026-10-01T12:01:00Z"
        runs["total_count"] = 2
        workflow_runs.append(reopened)
        job = copy.deepcopy(object_mapping(responses["repos/owner/repository/actions/runs/123/jobs?per_page=100&page=1"]))
        mapping_item(sequence_field(job, "jobs"), 0)["run_id"] = 124
        responses["repos/owner/repository/actions/runs/124/jobs?per_page=100&page=1"] = job
        artifact_path = "repos/owner/repository/actions/runs/124/artifacts?per_page=100&page=1"
        artifact_url = "https://api.github.com/artifacts/790"
        archive = immutable_base_evidence_archive(run_id=124)
        responses[artifact_path] = {
            "total_count": 1,
            "artifacts": [{
                "id": 790, "name": "ci-quality-evidence-124-1", "expired": False,
                "size_in_bytes": len(archive), "archive_download_url": artifact_url,
            }],
        }
        responses[artifact_url] = archive
        self.assertEqual(self.verify(responses), {"run_id": "124", "run_attempt": "1", "head_sha": HEAD})

    def test_newest_run_generation_cannot_be_masked_by_older_success(self) -> None:
        responses = payloads()
        runs = object_mapping(responses[WORKFLOW_RUNS_PATH])
        workflow_runs = sequence_field(runs, "workflow_runs")
        pending = copy.deepcopy(mapping_item(workflow_runs, 0))
        pending["id"] = RUN_ID + 1
        pending["run_started_at"] = "2026-10-01T12:01:00Z"
        pending["status"] = "in_progress"
        pending["conclusion"] = None
        runs["total_count"] = 2
        workflow_runs.append(pending)
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "still in progress"):
            self.verify(responses)

    def test_older_run_rerun_supersedes_newer_run_success(self) -> None:
        for status, conclusion, error_type in (
            ("in_progress", None, MODULE.EvidencePendingError),
            ("completed", "failure", MODULE.EvidenceError),
            ("completed", "success", None),
        ):
            with self.subTest(status=status, conclusion=conclusion):
                successful = mapping_item(sequence_field(payloads()[WORKFLOW_RUNS_PATH], "workflow_runs"), 0)
                rerun = copy.deepcopy(successful)
                rerun.update(
                    id=RUN_ID - 1, run_attempt=2,
                    run_started_at="2026-10-01T12:01:00Z",
                    status=status, conclusion=conclusion,
                )
                args = ([rerun, successful], REPOSITORY, 90, BASE, HEAD, MODULE.WORKFLOW_PATH)
                if error_type is None:
                    self.assertEqual(MODULE._verify_runs(*args), rerun)
                else:
                    with self.assertRaises(error_type):
                        MODULE._verify_runs(*args)

    def test_run_chronology_rejects_invalid_or_missing_start_time(self) -> None:
        for started_at in (None, 1, "", "2026-02-30T12:00:00Z", "2026-10-01T12:00:00+00:00"):
            with self.subTest(started_at=started_at):
                run = mapping_item(sequence_field(payloads()[WORKFLOW_RUNS_PATH], "workflow_runs"), 0)
                run["run_started_at"] = started_at
                with self.assertRaisesRegex(MODULE.EvidenceError, "start time is invalid"):
                    MODULE._verify_runs([run], REPOSITORY, 90, BASE, HEAD, MODULE.WORKFLOW_PATH)

    def test_same_second_generations_do_not_select_a_successful_run(self) -> None:
        successful = mapping_item(sequence_field(payloads()[WORKFLOW_RUNS_PATH], "workflow_runs"), 0)
        rerun = copy.deepcopy(successful)
        rerun.update(id=RUN_ID - 1, run_attempt=2, status="in_progress", conclusion=None)
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "start times are ambiguous"):
            MODULE._verify_runs([successful, rerun], REPOSITORY, 90, BASE, HEAD, MODULE.WORKFLOW_PATH)

    def test_rejects_malformed_binding_among_current_head_runs(self) -> None:
        responses = payloads()
        runs = object_mapping(responses[WORKFLOW_RUNS_PATH])
        workflow_runs = sequence_field(runs, "workflow_runs")
        malformed = copy.deepcopy(mapping_item(workflow_runs, 0))
        malformed["id"] = 124
        malformed["pull_requests"] = []
        runs["total_count"] = 2
        workflow_runs.append(malformed)
        with self.assertRaisesRegex(MODULE.EvidenceError, "PR binding is missing or duplicated"):
            self.verify(responses)
