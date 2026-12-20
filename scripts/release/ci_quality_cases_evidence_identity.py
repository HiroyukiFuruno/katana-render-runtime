from __future__ import annotations

import copy
from ci_quality_cases_evidence_base import MODULE, object_mapping, mapping_field, payloads
from ci_quality_cases_evidence_support import EvidenceVerificationBase


class PullIdentityTests(EvidenceVerificationBase):
    def test_rejects_release_branch_rename_with_same_head_sha(self) -> None:
        responses = payloads()
        pull = object_mapping(responses["repos/owner/repository/pulls/90"])
        renamed = copy.deepcopy(pull)
        mapping_field(renamed, "head")["ref"] = "release/v0.4.23"
        responses["repos/owner/repository/pulls/90"] = [renamed, renamed]
        with self.assertRaisesRegex(MODULE.EvidenceError, "head ref does not match"):
            self.verify(responses)

    def test_rejects_release_branch_rename_between_pull_snapshot_reads(self) -> None:
        responses = payloads()
        path = "repos/owner/repository/pulls/90"
        first = object_mapping(responses[path])
        renamed = copy.deepcopy(first)
        mapping_field(renamed, "head")["ref"] = "release/v0.4.23"
        responses[path] = [first, renamed]
        with self.assertRaisesRegex(MODULE.EvidenceError, "head ref does not match"):
            self.verify(responses)

    def test_rejects_release_branch_rename_after_ci_job_verification(self) -> None:
        responses = payloads()
        path = "repos/owner/repository/pulls/90"
        initial = object_mapping(responses[path])
        renamed = copy.deepcopy(initial)
        mapping_field(renamed, "head")["ref"] = "release/v0.4.23"
        responses[path] = [initial, initial, renamed, renamed]
        with self.assertRaisesRegex(MODULE.EvidenceError, "head ref does not match"):
            self.verify(responses)

    def test_rejects_fork_head_repository(self) -> None:
        responses = payloads()
        pull = object_mapping(responses["repos/owner/repository/pulls/90"])
        mapping_field(mapping_field(pull, "head"), "repo")["full_name"] = "fork/repository"
        with self.assertRaisesRegex(MODULE.EvidenceError, "head repository does not match"):
            self.verify(responses)

    def test_rejects_fork_head_repository_between_pull_snapshot_reads(self) -> None:
        responses = payloads()
        path = "repos/owner/repository/pulls/90"
        initial = object_mapping(responses[path])
        fork = copy.deepcopy(initial)
        mapping_field(mapping_field(fork, "head"), "repo")["full_name"] = "fork/repository"
        responses[path] = [initial, fork]
        with self.assertRaisesRegex(MODULE.EvidenceError, "head repository does not match"):
            self.verify(responses)

    def test_rejects_fork_head_repository_after_ci_job_verification(self) -> None:
        responses = payloads()
        path = "repos/owner/repository/pulls/90"
        initial = object_mapping(responses[path])
        fork = copy.deepcopy(initial)
        mapping_field(mapping_field(fork, "head"), "repo")["full_name"] = "fork/repository"
        responses[path] = [initial, initial, fork, fork]
        with self.assertRaisesRegex(MODULE.EvidenceError, "head repository does not match"):
            self.verify(responses)

    def test_rejects_replaced_pull_request_after_ci_job_verification(self) -> None:
        responses = payloads()
        path = "repos/owner/repository/pulls/90"
        initial = object_mapping(responses[path])
        replaced = copy.deepcopy(initial)
        replaced["number"] = 91
        responses[path] = [initial, initial, replaced, replaced]
        with self.assertRaisesRegex(MODULE.EvidenceError, "identity/state changed"):
            self.verify(responses)

    def test_marks_benign_pull_snapshot_decoration_change_as_retryable(self) -> None:
        responses = payloads()
        path = "repos/owner/repository/pulls/90"
        first = object_mapping(responses[path])
        second = copy.deepcopy(first)
        second["mergeable_state"] = "unknown"
        responses[path] = [first, second]
        with self.assertRaisesRegex(MODULE.EvidencePendingError, "pull request snapshot changed"):
            self.verify(responses)
