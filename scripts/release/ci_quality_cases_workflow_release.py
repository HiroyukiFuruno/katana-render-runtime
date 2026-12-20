from __future__ import annotations

from ci_quality_cases_evidence_base import PINNED_SETUP_UV_STEP
from ci_quality_cases_evidence_support import WorkflowContractBase


class PreflightWorkflowTests(WorkflowContractBase):
    def test_release_preflight_uses_evidence_then_release_only_target(self) -> None:
        ci_workflow = (self.ROOT / ".github/workflows/test-and-build.yml").read_text(encoding="utf-8")
        ci_preflight = ci_workflow[ci_workflow.index("  preflight:\n") :]
        self.assertIn("needs: [validation_scope, test, paired-performance]", ci_preflight)
        self.assertIn("TEST_RESULT: ${{ needs.test.result }}", ci_preflight)
        self.assertIn("PERFORMANCE_RESULT: ${{ needs.paired-performance.result }}", ci_preflight)
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", ci_preflight)
        self.assertIn("startsWith(github.head_ref, 'release/v')", ci_preflight)
        self.assertIn(PINNED_SETUP_UV_STEP, ci_preflight)
        self.assertIn('version: "0.13.0"', ci_preflight)
        self.assertIn("run_html_performance.py --bootstrap verify --acquire-current-producer", ci_preflight)
        self.assertIn("release-preflight-check", ci_preflight)

        workflow = (self.ROOT / ".github/workflows/release-preflight.yml").read_text(encoding="utf-8")
        self.assertIn("  workflow_dispatch:", workflow)
        self.assertNotIn("  pull_request:", workflow)
        self.assertIn("if: github.event_name == 'workflow_dispatch'", workflow)
        self.assertIn("just html-performance-evidence-acquire", workflow)
        self.assertIn("release-check", workflow)
        self.assertNotIn("release-preflight-check", workflow)

    def test_ci_cancels_older_runs_for_the_same_pull_request(self) -> None:
        workflow = (self.ROOT / ".github/workflows/test-and-build.yml").read_text(encoding="utf-8")
        self.assertIn("concurrency:\n", workflow)
        concurrency = workflow[workflow.index("concurrency:\n") : workflow.index("\njobs:")]
        group_expression = "${{ github.workflow }}-${{ github.ref }}"

        self.assertLess(workflow.index("concurrency:\n"), workflow.index("jobs:\n"))
        self.assertIn(f"group: {group_expression}", concurrency)
        self.assertIn("cancel-in-progress: true", concurrency)
        pull_request_trigger = workflow[workflow.index("  pull_request:\n") : workflow.index("  workflow_dispatch:")]
        for event_type in ("synchronize", "ready_for_review", "converted_to_draft"):
            self.assertIn(event_type, pull_request_trigger)
