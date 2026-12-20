from __future__ import annotations

import unittest
from typing import ClassVar

from ci_contract_workflow import expanded_ci
from draft_ci_conditions import (
    PR_EVENTS, ROOT, VERIFIER, context, evaluate as evaluate, trigger_types, workflow_job_if,
)


class DraftCiContractTest(unittest.TestCase):
    ci_test: ClassVar[str]
    scoped_ci_test: ClassVar[str]
    scoped_static: ClassVar[str]
    preflight: ClassVar[str]

    ci_path = ".github/workflows/test-and-build.yml"
    preflight_path = ".github/workflows/release-preflight.yml"

    @classmethod
    def setUpClass(cls) -> None:
        cls.ci_test = workflow_job_if(cls.ci_path, "test")
        cls.scoped_ci_test = workflow_job_if(cls.ci_path, "scoped-test")
        cls.scoped_static = workflow_job_if(cls.ci_path, "scoped-static-quality")
        cls.preflight = workflow_job_if(cls.ci_path, "preflight")

    def test_pull_request_triggers_cover_ready_and_manual_runs_skip_master(self) -> None:
        self.assertEqual(trigger_types(self.ci_path), PR_EVENTS)
        workflow = expanded_ci()
        self.assertNotIn("  push:", workflow)
        self.assertIn("  workflow_dispatch:", workflow)
        self.assertNotIn("  pull_request:", (ROOT / self.preflight_path).read_text())
        self.assertIn("  workflow_dispatch:", (ROOT / self.preflight_path).read_text())

    def test_ci_job_truth_table_routes_automation_only_to_substantive_scoped_checks(self) -> None:
        draft_events = ("opened", "synchronize", "converted_to_draft")
        ready_events = ("opened", "synchronize", "reopened", "ready_for_review")
        cases = tuple(
            (context("pull_request", draft=True, action=action), False, False)
            for action in draft_events
        ) + tuple(
            (context("pull_request", draft=False, action=action), True, False)
            for action in ready_events
        ) + (
            (context("workflow_dispatch", ref="refs/heads/release/v1.2.3"), True, False),
            (context("workflow_dispatch", ref="refs/heads/master"), False, False),
            (context("push", ref="refs/heads/master"), False, False),
            (
                context(
                    "pull_request",
                    head_ref="release/ci-evidence-reuse",
                    validation_scope="automation",
                ),
                False,
                True,
            ),
        )
        for event, full_expected, scoped_expected in cases:
            with self.subTest(event=event):
                self.assertEqual(evaluate(self.ci_test, event), full_expected)
                self.assertEqual(evaluate(self.scoped_ci_test, event), scoped_expected)
                self.assertEqual(evaluate(self.scoped_static, event), scoped_expected)

    def test_automation_scope_is_limited_to_same_repository_nonversioned_prs(self) -> None:
        workflow = expanded_ci()
        scope = workflow[workflow.index("  validation_scope:") : workflow.index("\n  static-quality:")]
        self.assertIn("github.event.pull_request.head.repo.full_name", scope)
        self.assertIn('"$PR_HEAD_REF" == release/ci-*', scope)
        self.assertIn("scripts/hooks/validation_scope.py --base", scope)
        self.assertIn("test \"$scope\" = automation || test \"$scope\" = full", scope)
        scoped = workflow[workflow.index("  scoped-static-quality:") : workflow.index("\n  paired-performance:")]
        self.assertEqual(scoped.count("bash scripts/hooks/check_automation_changes.sh"), 1)
        self.assertIn("ref: ${{ github.event.pull_request.head.sha || github.sha }}", scoped)
        self.assertEqual(scoped.count("git diff --check \"$PR_BASE_SHA\" \"$PR_HEAD_SHA\""), 2)
        matrix = scoped[scoped.index("  scoped-test:\n") : scoped.index("  scoped-preflight:\n")]
        self.assertLess(
            matrix.index("git config --global core.longpaths true"),
            matrix.index("uses: actions/checkout@"),
        )

    def test_ready_pr_review_gate_precedes_full_static_quality(self) -> None:
        workflow = expanded_ci()
        static = workflow[workflow.index("  static-quality:") : workflow.index("\n  test:")]
        self.assertIn("full_check_admission.py --verify-ready-pr-review", static)
        self.assertLess(
            static.index("full_check_admission.py --verify-ready-pr-review"),
            static.index("full_check_admission.py --run-preflight"),
        )
        self.assertLess(
            static.index("full_check_admission.py --run-source-static"),
            static.index("Revalidate admitted source after static checks"),
        )

    def test_evidence_and_preflight_truth_table_gates_draft_and_release_eligibility(self) -> None:
        draft_events = ("opened", "synchronize", "converted_to_draft")
        ready_events = ("opened", "synchronize", "reopened", "ready_for_review")
        release_cases = tuple(
            (context("pull_request", draft=True, action=action), False)
            for action in draft_events
        ) + tuple(
            (context("pull_request", draft=False, action=action), True)
            for action in ready_events
        ) + (
            (context("pull_request", head_repo="fork/repo"), False),
            (context("pull_request", head_ref="release/ci-mixed"), True),
            (context("pull_request", head_ref="release/ci-only", validation_scope="automation"), False),
            (context("pull_request", evidence_result="failure"), True),
            (context("pull_request", evidence_result="skipped"), True),
            (context("workflow_dispatch"), False),
        )
        for event, expected in release_cases:
            with self.subTest(job="preflight", event=event):
                self.assertEqual(evaluate(self.preflight, event), expected)

        draft_guard = "github.event.pull_request.draft == false && "
        preflight_mutant = self.preflight.replace(draft_guard, "")
        draft_event = context("pull_request", draft=True)
        self.assertTrue(evaluate(preflight_mutant, draft_event))

    def test_preflight_rejects_non_success_results_before_checkout(self) -> None:
        workflow = expanded_ci()
        scoped = workflow.split("  scoped-preflight:\n", 1)[1].split("  paired-performance:\n", 1)[0]
        full = workflow.split("\n  preflight:\n", 1)[1]
        for job, command in (
            (scoped, 'run: test "$TEST_RESULT" = success'),
            (full, 'run: test "$TEST_RESULT" = success && test "$PERFORMANCE_RESULT" = success'),
        ):
            with self.subTest(command=command):
                self.assertIn("always() &&", job)
                self.assertLess(job.index(command), job.index("uses: actions/checkout@"))

    def test_nonversioned_full_pr_requires_unchanged_version_and_skips_packaging(self) -> None:
        workflow = expanded_ci()
        preflight = workflow[workflow.index("  preflight:\n") :]
        self.assertIn("Verify unchanged version for non-release PR", preflight)
        self.assertIn('test "$base_version" = "$head_version"', preflight)
        self.assertIn(
            "      - name: Release preflight checks\n"
            "        if: startsWith(github.head_ref, 'release/v')",
            preflight,
        )

    def test_skipped_or_missing_ubuntu_job_cannot_satisfy_quality_evidence(self) -> None:
        skipped_job = {
            "run_id": 42,
            "name": VERIFIER.JOB_NAME,
            "status": "completed",
            "conclusion": "skipped",
            "steps": [],
        }
        with self.assertRaisesRegex(VERIFIER.EvidenceError, "completed unsuccessfully"):
            VERIFIER._verify_jobs({"total_count": 1, "jobs": [skipped_job]}, 42, ())
        with self.assertRaisesRegex(VERIFIER.EvidenceError, "expected exactly one Ubuntu CI job"):
            VERIFIER._verify_jobs({"total_count": 0, "jobs": []}, 42, ())


if __name__ == "__main__":
    unittest.main()
