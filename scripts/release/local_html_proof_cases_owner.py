from __future__ import annotations

from ci_contract_workflow import legacy_ci
from unittest.mock import patch
import local_html_performance_evidence as proof
import local_macos_evidence as mac
import time

from local_html_proof_fixture import LocalHtmlProofCase


class HtmlProofOwnerTests(LocalHtmlProofCase):
    def test_owner_api_double_read_rejects_duplicates_and_changes(self) -> None:
        owner = "owner"
        with patch.object(mac, "workflow_scope_supported", return_value=True), \
             patch.object(mac, "gh_token", return_value="token"), \
             patch.object(mac, "api_request", return_value={}), \
             patch.object(mac, "canonical_owner", return_value=owner), \
             patch.object(mac, "validate_pr", return_value=("b" * 40, "c" * 40)), \
             patch.object(mac, "base_is_merged", return_value=True), \
             patch.object(mac, "workflow_digest", return_value=self.workflow), \
             patch.object(time, "time", return_value=self.now), \
             patch.object(mac, "read_comments_api") as read:
            read.side_effect = [[self.comment], [self.comment]]
            self.assertTrue(proof.verify_from_api("owner/repo", 3, "b" * 40, "c" * 40))
            read.side_effect = [[self.comment, self.comment], [self.comment, self.comment]]
            self.assertFalse(proof.verify_from_api("owner/repo", 3, "b" * 40, "c" * 40))
            read.side_effect = [[self.comment], []]
            self.assertFalse(proof.verify_from_api("owner/repo", 3, "b" * 40, "c" * 40))

    def test_expired_local_proof_requires_new_ci_measurement(self) -> None:
        step = {"name": "Report local HTML performance evidence", "conclusion": "success"}
        job: dict[str, object] = {"name": "Native paired HTML time and RSS nonregression", "steps": [step]}
        with self.assertRaisesRegex(ValueError, "rerun the required CI job"):
            proof.require_fresh_measurement_if_local_expired([job])
        step["conclusion"] = "skipped"
        proof.require_fresh_measurement_if_local_expired([job])

    def test_paired_workflow_falls_back_when_local_evidence_is_missing(self) -> None:
        from local_macos_workflow_contract_test import workflow_job, workflow_steps
        workflow = legacy_ci()
        paired = workflow_job(workflow, "paired-performance")
        steps = {step.get("name"): step for step in workflow_steps(paired)}
        self.assertEqual(steps["Verify optional local HTML performance evidence"].get("continue-on-error"), "true")
        performance_required = "steps.html_performance_policy.outputs.mode == 'required'"
        self.assertEqual(steps["Verify optional local HTML performance evidence"].get("if"),
                         f"github.event_name == 'pull_request' && ({performance_required} || "
                         "steps.html_performance_policy.outputs.mode == 'deferred-to-issue-106')")
        self.assertNotIn('--verify-merged-head "$GITHUB_SHA"', paired)
        expected = "steps.html_local_proof.outcome != 'success' || steps.html_local_proof.outputs.reuse != 'true'"
        for name in (
            "Install Rust toolchain",
            "Capture all 84 HTML catalog conditions",
            "Verify all 84 HTML images and font identities",
        ):
            self.assertEqual(steps[name].get("if"), expected)
        for name in (
            "Measure all 84 catalog conditions against baseline",
            "Upload immutable source and run bound paired evidence",
            "Attest immutable paired performance artifact",
        ):
            self.assertEqual(steps[name].get("if"), f"{performance_required} && ({expected})")
        self.assertIn("needs: [validation_scope, test, paired-performance]", workflow_job(workflow, "preflight"))

    def test_merged_proof_reuses_the_exact_binding_and_host_policy(self) -> None:
        base, head, merge = "b" * 40, "c" * 40, "d" * 40
        binding = 3, base, head
        with (patch.object(mac, "workflow_scope_supported", return_value=True),
              patch.object(mac, "gh_token", return_value="token"),
              patch.object(proof, "verified_merged_pr_binding", return_value=binding) as resolved,
              patch.object(proof, "verify_from_api", return_value=True) as verify):
            self.assertTrue(proof.verify_merged_from_api("owner/repo", merge, hosted_macos="26.7.2"))
            verify.assert_called_once_with("owner/repo", 3, base, head, hosted_macos="26.7.2", merge_head=merge,
                                           visual=False)
            self.assertEqual(resolved.call_count, 2)
            resolved.side_effect = [binding, (4, base, head)]
            self.assertFalse(proof.verify_merged_from_api("owner/repo", merge))
            resolved.side_effect = ValueError("different tree")
            verify.reset_mock()
            self.assertFalse(proof.verify_merged_from_api("owner/repo", merge))
            verify.assert_not_called()

    def test_merged_proof_rejects_a_closed_unmerged_or_different_pull(self) -> None:
        base, head, merge = "b" * 40, "c" * 40, "d" * 40
        repository = {"full_name": "owner/repo"}
        pull = {"number": 3, "state": "closed", "merged": True, "draft": False,
                "merge_commit_sha": merge,
                "base": {"ref": "master", "sha": base, "repo": repository},
                "head": {"ref": "release/v0.4.24", "sha": head, "repo": repository}}
        self.assertEqual(mac.validate_pr(pull, "owner/repo", 3, merge_head=merge), (base, head))
        with self.assertRaises(mac.EvidenceError):
            mac.validate_pr(pull, "owner/repo", 3)
        for change in ({"merged": False}, {"draft": True}, {"merge_commit_sha": head}, {"state": "open"}):
            with self.assertRaises(mac.EvidenceError):
                mac.validate_pr({**pull, **change}, "owner/repo", 3, merge_head=merge)
