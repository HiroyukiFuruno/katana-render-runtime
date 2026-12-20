from __future__ import annotations

import argparse
import copy
from ci_quality_cases_evidence_base import MODULE, REPOSITORY, BASE, HEAD, HEAD_REF, WORKFLOW_RUNS_PATH, ARTIFACTS_PATH, ARTIFACT_URL, object_mapping, mapping_field, sequence_field, mapping_item, fixture_download, historical_run_pages, immutable_base_evidence_archive, payloads
from ci_quality_cases_evidence_support import run_main_with_fixture_responses, EvidenceVerificationBase


class RunBindingAndPaginationTests(EvidenceVerificationBase):
    def test_rejects_duplicate_required_step(self) -> None:
        responses = payloads()
        job = mapping_item(
            sequence_field(responses["repos/owner/repository/actions/runs/123/jobs?per_page=100&page=1"], "jobs"),
            0,
        )
        steps = sequence_field(job, "steps")
        steps.append(copy.deepcopy(steps[0]))
        with self.assertRaisesRegex(MODULE.EvidenceError, "missing or duplicated"):
            self.verify(responses)

    def test_rejects_base_head_mismatch(self) -> None:
        responses = payloads()
        run = mapping_item(sequence_field(responses[WORKFLOW_RUNS_PATH], "workflow_runs"), 0)
        pull = mapping_item(sequence_field(run, "pull_requests"), 0)
        mapping_field(pull, "base")["sha"] = "d" * 40
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "current-base"):
            self.verify(responses)

    def test_rejects_mutated_run_relation_without_matching_immutable_base_evidence(self) -> None:
        responses = payloads()
        artifact = mapping_item(sequence_field(responses[ARTIFACTS_PATH], "artifacts"), 0)
        responses[ARTIFACT_URL] = immutable_base_evidence_archive(base_sha="c" * 40)
        artifact["size_in_bytes"] = len(fixture_download(responses, ARTIFACT_URL))
        # GitHub may rewrite this relation after master advances.  The artifact
        # was emitted by the CI generation and remains the binding authority.
        with self.assertRaisesRegex(MODULE.EvidenceError, "immutable base evidence does not match"):
            self.verify(responses)

    def test_rejects_paginated_or_incomplete_response(self) -> None:
        responses = payloads()
        object_mapping(responses[WORKFLOW_RUNS_PATH])["total_count"] = 2
        with self.assertRaisesRegex(MODULE.EvidenceError, "incomplete or paginated"):
            self.verify(responses)

    def test_rejects_short_page_even_when_later_page_compensates(self) -> None:
        responses = payloads()
        first_path = WORKFLOW_RUNS_PATH
        run = mapping_item(sequence_field(responses[first_path], "workflow_runs"), 0)
        responses[first_path] = {"total_count": 101, "workflow_runs": [copy.deepcopy(run)]}
        responses[f"{first_path[:-1]}2"] = {
            "total_count": 101,
            "workflow_runs": [{"id": index, "head_sha": "c" * 40} for index in range(100)],
        }
        with self.assertRaisesRegex(MODULE.EvidenceError, "incomplete or paginated"):
            self.verify(responses)

    def test_rejects_historical_runs_returned_by_head_filter(self) -> None:
        responses = payloads()
        first_path = WORKFLOW_RUNS_PATH
        responses[first_path], responses[f"{first_path[:-1]}2"] = historical_run_pages()
        with self.assertRaisesRegex(MODULE.EvidenceError, "head filter returned"):
            self.verify(responses)

    def test_main_rejects_historical_runs_returned_by_head_filter(self) -> None:
        responses = payloads()
        first_path = WORKFLOW_RUNS_PATH
        responses[first_path], responses[f"{first_path[:-1]}2"] = historical_run_pages()
        args = argparse.Namespace(
            repository=REPOSITORY,
            pull_request=90,
            base_sha=BASE,
            head_sha=HEAD,
            head_ref=HEAD_REF,
            workflow=MODULE.WORKFLOW_PATH,
        )
        self.assertEqual(run_main_with_fixture_responses(responses, args), 1)

    def test_rejects_historical_run_before_later_malformed_run(self) -> None:
        responses = payloads()
        first_path = WORKFLOW_RUNS_PATH
        malformed = copy.deepcopy(mapping_item(sequence_field(payloads()[first_path], "workflow_runs"), 0))
        malformed["pull_requests"] = []
        responses[first_path] = {
            "total_count": 101,
            "workflow_runs": [{"id": index, "head_sha": "c" * 40} for index in range(100)],
        }
        responses[f"{first_path[:-1]}2"] = {
            "total_count": 102,
            "workflow_runs": [malformed, {"id": 1000, "head_sha": "c" * 40}],
        }
        with self.assertRaisesRegex(MODULE.EvidenceError, "head filter returned") as error:
            self.verify(responses)
        self.assertNotIsInstance(error.exception, MODULE.EvidencePendingError)

    def test_rejects_unfiltered_historical_page_before_current_head_run(self) -> None:
        responses = payloads()
        first_path = WORKFLOW_RUNS_PATH
        historical = {"id": 999, "head_sha": "c" * 40}
        responses[first_path] = {
            "total_count": 101,
            "workflow_runs": [copy.deepcopy(historical) for _ in range(100)],
        }
        responses[f"{first_path[:-1]}2"] = {
            "total_count": 101,
            "workflow_runs": [mapping_item(sequence_field(payloads()[first_path], "workflow_runs"), 0)],
        }
        with self.assertRaisesRegex(MODULE.EvidenceError, "head filter returned"):
            self.verify(responses)

    def test_rejects_duplicate_current_head_runs_across_pages(self) -> None:
        responses = payloads()
        first_path = WORKFLOW_RUNS_PATH
        run = mapping_item(sequence_field(responses[first_path], "workflow_runs"), 0)
        responses[first_path] = {
            "total_count": 101,
            "workflow_runs": [copy.deepcopy(run) for _ in range(100)],
        }
        responses[f"{first_path[:-1]}2"] = {
            "total_count": 101,
            "workflow_runs": [copy.deepcopy(run)],
        }
        with self.assertRaisesRegex(MODULE.EvidenceError, "duplicated run ids"):
            self.verify(responses)
