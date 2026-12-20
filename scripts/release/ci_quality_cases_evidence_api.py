from __future__ import annotations

import argparse
import copy
import http.client
import io
from unittest import mock
from ci_quality_cases_evidence_base import MODULE, REPOSITORY, BASE, HEAD, HEAD_REF, RUN_ID, WORKFLOW_RUNS_PATH, object_mapping, sequence_field, mapping_item, payloads
from ci_quality_cases_evidence_support import run_main_with_fixture_responses, EvidenceVerificationBase


class JobAndTransportTests(EvidenceVerificationBase):
    def test_marks_pending_current_head_run_as_retryable(self) -> None:
        responses = payloads()
        run = mapping_item(sequence_field(responses[WORKFLOW_RUNS_PATH], "workflow_runs"), 0)
        run["status"] = "in_progress"
        run["conclusion"] = None
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "still in progress"):
            self.verify(responses)

    def test_marks_absent_current_head_run_as_retryable(self) -> None:
        responses = payloads()
        responses[WORKFLOW_RUNS_PATH] = {"total_count": 0, "workflow_runs": []}
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "expected at least one current-head CI run"):
            self.verify(responses)

    def test_marks_ci_job_status_change_during_second_read_as_retryable(self) -> None:
        responses = payloads()
        path = "repos/owner/repository/actions/runs/123/jobs?per_page=100&page=1"
        first = object_mapping(responses[path])
        second = copy.deepcopy(first)
        job = mapping_item(sequence_field(second, "jobs"), 0)
        job["status"] = "in_progress"
        job["conclusion"] = None
        responses[path] = [first, second]
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "CI evidence changed"):
            self.verify(responses)

    def test_rejects_changed_ci_job_binding_during_second_read(self) -> None:
        responses = payloads()
        path = "repos/owner/repository/actions/runs/123/jobs?per_page=100&page=1"
        first = object_mapping(responses[path])
        second = copy.deepcopy(first)
        mapping_item(sequence_field(second, "jobs"), 0)["run_id"] = RUN_ID + 1
        responses[path] = [first, second]
        with self.assertRaisesRegex(MODULE.EvidenceError, "bound to another workflow run") as error:
            self.verify(responses)
        self.assertNotIsInstance(error.exception, MODULE.EvidencePendingError)

    def test_rejects_completed_failed_current_head_run_without_retry(self) -> None:
        responses = payloads()
        run = mapping_item(sequence_field(responses[WORKFLOW_RUNS_PATH], "workflow_runs"), 0)
        run["conclusion"] = "failure"
        with self.assertRaisesRegex(MODULE.EvidenceError, "completed unsuccessfully") as error:
            self.verify(responses)
        self.assertNotIsInstance(error.exception, MODULE.EvidencePendingError)

    def test_main_returns_retryable_exit_only_for_pending_evidence(self) -> None:
        responses = payloads()
        run = mapping_item(sequence_field(responses[WORKFLOW_RUNS_PATH], "workflow_runs"), 0)
        run["status"] = "in_progress"
        run["conclusion"] = None
        args = argparse.Namespace(
            repository=REPOSITORY,
            pull_request=90,
            base_sha=BASE,
            head_sha=HEAD,
            head_ref=HEAD_REF,
            workflow=MODULE.WORKFLOW_PATH,
        )
        self.assertEqual(
            run_main_with_fixture_responses(responses, args, stub_html_source=True),
            MODULE.PENDING_EVIDENCE_EXIT,
        )

    def test_marks_interrupted_api_read_as_retryable(self) -> None:
        interrupted = http.client.IncompleteRead(b'{"partial":', 20)
        with mock.patch.object(MODULE.request, "urlopen", side_effect=interrupted):
            with self.assertRaisesRegex(MODULE.EvidencePendingError, "transport was interrupted"):
                MODULE._api_fetch("repos/owner/repository/pulls/90")

    def test_marks_retryable_url_transport_error_as_retryable(self) -> None:
        interrupted = MODULE.error.URLError(ConnectionResetError(104, "connection reset"))
        with mock.patch.object(MODULE.request, "urlopen", side_effect=interrupted):
            with self.assertRaisesRegex(MODULE.EvidencePendingError, "temporarily unavailable"):
                MODULE._api_fetch("repos/owner/repository/pulls/90")

    def test_rejects_non_retryable_api_response_without_retry(self) -> None:
        rejected = MODULE.error.HTTPError(
            "https://api.github.com/repos/owner/repository/pulls/90",
            401,
            "Unauthorized",
            {},
            io.BytesIO(),
        )
        try:
            with mock.patch.object(MODULE.request, "urlopen", side_effect=rejected):
                with self.assertRaisesRegex(MODULE.EvidenceError, "HTTP status 401") as error:
                    MODULE._api_fetch("repos/owner/repository/pulls/90")
        finally:
            rejected.close()
        self.assertNotIsInstance(error.exception, MODULE.EvidencePendingError)

    def test_marks_retryable_api_response_as_retryable(self) -> None:
        unavailable = MODULE.error.HTTPError(
            "https://api.github.com/repos/owner/repository/pulls/90",
            503,
            "Unavailable",
            {},
            io.BytesIO(),
        )
        try:
            with mock.patch.object(MODULE.request, "urlopen", side_effect=unavailable):
                with self.assertRaisesRegex(MODULE.EvidencePendingError, "temporarily unavailable"):
                    MODULE._api_fetch("repos/owner/repository/pulls/90")
        finally:
            unavailable.close()

    def test_rejects_malformed_api_json_without_retry(self) -> None:
        response = mock.MagicMock()
        response.read.return_value = b"{"
        response.__enter__.return_value = response
        with mock.patch.object(MODULE.request, "urlopen", return_value=response):
            with self.assertRaisesRegex(MODULE.EvidenceError, "malformed JSON") as error:
                MODULE._api_fetch("repos/owner/repository/pulls/90")
        self.assertNotIsInstance(error.exception, MODULE.EvidencePendingError)
