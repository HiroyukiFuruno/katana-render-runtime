from __future__ import annotations

from ci_contract_workflow import expanded_ci, legacy_ci

from ci_quality_cases_evidence_base import PINNED_SETUP_UV_STEP
from ci_quality_cases_evidence_support import WorkflowContractBase


class PreflightWorkflowTests(WorkflowContractBase):
    def test_release_preflight_uses_evidence_then_release_only_target(self) -> None:
        ci_workflow = expanded_ci()
        ci_preflight = ci_workflow[ci_workflow.index("  preflight:\n") :]
        self.assertIn("needs: [validation_scope, test, paired-performance]", ci_preflight)
        self.assertIn("TEST_RESULT: ${{ needs.test.result }}", ci_preflight)
        self.assertIn("PERFORMANCE_RESULT: ${{ needs.paired-performance.result }}", ci_preflight)
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", ci_preflight)
        self.assertIn("startsWith(github.head_ref, 'release/v')", ci_preflight)
        self.assertIn(PINNED_SETUP_UV_STEP, ci_preflight)
        self.assertIn('version: "0.14.0"', ci_preflight)
        self.assertIn("run_html_performance.py --bootstrap verify --acquire-current-producer", legacy_ci())
        self.assertNotIn("--acquire-current-producer", ci_preflight)
        self.assertIn("python3 -B scripts/release/html_owner_proof.py", ci_workflow)
        self.assertIn('just VERSION="${{ steps.release.outputs.version }}" release-preflight-check', ci_preflight)
        self.assertIn("release-preflight-check", ci_preflight)

        workflow = (self.ROOT / ".github/workflows/release-preflight.yml").read_text(encoding="utf-8")
        self.assertIn("  workflow_dispatch:", workflow)
        self.assertNotIn("  pull_request:", workflow)
        self.assertIn("if: github.event_name == 'workflow_dispatch'", workflow)
        self.assertIn("just html-performance-evidence-acquire", workflow)
        self.assertIn("release-check", workflow)
        self.assertNotIn("release-preflight-check", workflow)

    def test_v0427_and_later_skip_legacy_evidence_and_keep_release_check_owner_gate(self) -> None:
        workflow = (self.ROOT / ".github/workflows/release-preflight.yml").read_text(encoding="utf-8")
        self.assertIn(
            "steps.version.outputs.version != 'v0.4.24'",
            workflow,
        )
        self.assertIn('run: just VERSION="${{ steps.version.outputs.version }}" release-check', workflow)

        release_just = (self.ROOT / "scripts/just/release.just").read_text(encoding="utf-8")
        html_just = (self.ROOT / "scripts/just/html-performance.just").read_text(encoding="utf-8")
        self.assertIn("release-check: release-quality release-specific", release_just)
        self.assertIn("release-quality: check html-performance-publication-check", release_just)
        self.assertIn("release-verify: release-target-check html-performance-publication-check", release_just)
        self.assertIn("bash scripts/release/html-publication-source.sh", html_just)
        self.assertIn('[[ "$source" == html-package-owner ]]', html_just)
        self.assertIn("python3 -B scripts/release/module_packages.py html;", html_just)
        self.assertIn("python3 -B scripts/release/html_owner_proof.py;", html_just)

    def test_only_the_legacy_workflow_acquires_the_old_performance_bundle(self) -> None:
        workflow = (self.ROOT / ".github/workflows/release-preflight.yml").read_text()
        self.assertIn('source="$(bash scripts/release/html-publication-source.sh "$RELEASE_VERSION")"', workflow)
        self.assertEqual(workflow.count("just html-performance-evidence-acquire"), 1)
        legacy = workflow.split('if [[ "$source" == legacy-performance ]]; then', 1)[1].split("elif", 1)[0]
        self.assertIn('if [[ "$mode" == required ]]; then\n              just html-performance-evidence-acquire', legacy)
        self.assertIn('elif [[ "$source" != html-package-owner ]]; then', workflow)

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
