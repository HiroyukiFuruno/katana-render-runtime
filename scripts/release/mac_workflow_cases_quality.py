from __future__ import annotations

from draft_ci_contract_test import evaluate
from pathlib import Path
import tempfile

from mac_workflow_cases_base import (
    EVIDENCE,
    MacWorkflowContractBase,
    eval_step_if,
    workflow_job,
    workflow_job_condition,
    workflow_steps,
)


class SourceQualityCases(MacWorkflowContractBase):
    def test_source_quality_is_required_before_native_checks_and_independent_of_mac_proof(self) -> None:
        static_job = workflow_job(self.workflow, "static-quality")
        self.assertIn("    runs-on: ubuntu-latest\n", static_job)
        self.assertIn("    needs: validation_scope\n", static_job)
        self.assertNotIn("continue-on-error:", static_job)
        self.assertNotIn("mac_proof", static_job)
        ready_condition = (
            "needs.validation_scope.outputs.scope == 'full' && "
            "((github.event_name == 'pull_request' && github.event.pull_request.draft == false) || "
            "(github.event_name == 'workflow_dispatch' && github.ref != 'refs/heads/master'))"
        )
        self.assertEqual(workflow_job_condition(static_job), ready_condition)
        self.assertEqual(workflow_job_condition(self.test_job), ready_condition)
        self.assertIn("    needs: [validation_scope, static-quality]\n", self.test_job)
        self.assertNotIn("continue-on-error:", self.test_job.split("    steps:\n", 1)[0])

        static_steps = workflow_steps(static_job)
        self.assertRegex(
            static_job,
            r"(?m)^      - uses: actions/checkout@[^\n]+\n        with:\n          fetch-depth: 0$",
        )
        registration = next(
            step for step in static_steps
            if step.get("name") == "Verify validation registration before scheduling checks"
        )
        revalidation = next(
            step for step in static_steps
            if step.get("name") == "Revalidate admitted source after static checks"
        )
        checks = next(
            step for step in static_steps
            if step.get("name") == "Run independent source checks"
        )
        self.assertLess(static_steps.index(registration), static_steps.index(checks))
        self.assertEqual(
            registration.get("run"),
            "python3 scripts/hooks/full_check_admission.py --run-preflight",
        )
        self.assertEqual(
            checks.get("run"),
            "python3 scripts/hooks/full_check_admission.py --run-source-static",
        )
        self.assertEqual(
            revalidation.get("run"),
            "python3 scripts/hooks/full_check_admission.py --verify-ci-admission",
        )
        self.assertLess(static_steps.index(registration), static_steps.index(checks))
        self.assertLess(static_steps.index(checks), static_steps.index(revalidation))
        self.assertIn(
            "      - name: Run independent source checks\n"
            "        env:\n"
            "          MOON_BASE: ${{ github.event.pull_request.base.sha || github.sha }}\n",
            static_job,
        )
        for step in static_steps:
            self.assertNotIn("continue-on-error", step)
            if step.get("name") == "Verify ready pull-request review state":
                self.assertEqual(step.get("if"), "github.event_name == 'pull_request'")
            else:
                self.assertNotIn("if", step)
            for outcome, reuse in (("success", "true"), ("failure", "false")):
                with self.subTest(step=step.get("name", step), outcome=outcome):
                    self.assertTrue(
                        eval_step_if(step.get("if", "true"), "mac-arm64", "macos-latest", outcome, reuse)
                    )
        for event, draft, ref, expected in (
            ("pull_request", True, "refs/pull/123/merge", False),
            ("pull_request", False, "refs/pull/123/merge", True),
            ("push", True, "refs/heads/master", False),
            ("workflow_dispatch", True, "refs/heads/master", False),
            ("workflow_dispatch", True, "refs/heads/release/ci-evidence-reuse", True),
        ):
            with self.subTest(event=event, draft=draft, ref=ref):
                environment: dict[str, object] = {
                    "github": {
                        "event_name": event,
                        "ref": ref,
                        "event": {"pull_request": {"draft": draft}},
                    },
                    "needs": {"validation_scope": {"outputs": {"scope": "full"}}},
                }
                self.assertEqual(evaluate(workflow_job_condition(static_job), environment), expected)
                self.assertEqual(evaluate(workflow_job_condition(self.test_job), environment), expected)

    def test_source_quality_bypass_changes_fail_closed_for_mac_reuse(self) -> None:
        changes = (
            ("    needs: validation_scope\n", "    needs: []\n"),
            ("    needs: [validation_scope, static-quality]\n", "    needs: [static-quality]\n"),
            (
                "      needs.validation_scope.outputs.scope == 'full' &&\n",
                "      true &&\n",
            ),
            (
                "      - name: Run independent source checks\n",
                "      - name: Run independent source checks\n"
                "        if: steps.mac_proof.outputs.reuse != 'true'\n",
            ),
            (
                "      - name: Run independent source checks\n",
                "      - name: Run independent source checks\n        continue-on-error: true\n",
            ),
            (
                "  test:\n    name: ${{ needs.validation_scope.outputs.scope == 'full' && format('Test and Build ({0})', matrix.check_name) || format('Full checks skipped ({0})', matrix.check_name) }}\n    needs: [validation_scope, static-quality]\n    if: >-\n",
                "  test:\n    name: ${{ needs.validation_scope.outputs.scope == 'full' && format('Test and Build ({0})', matrix.check_name) || format('Full checks skipped ({0})', matrix.check_name) }}\n    needs: [validation_scope, static-quality]\n    if: >-\n      always() &&\n",
            ),
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workflow.yml"
            for before, after in changes:
                with self.subTest(change=after):
                    mutated = self.workflow.replace(before, after, 1)
                    self.assertNotEqual(mutated, self.workflow)
                    path.write_text(mutated, encoding="utf-8")
                    self.assertFalse(EVIDENCE.workflow_scope_supported(path))

    def test_rust_quality_checks_precede_native_build_and_tests(self) -> None:
        names = [step.get("name", "") for step in self.steps]
        quality_checks = (
            "Check formatting",
            "Run Windows format check",
            "Check Rust types",
            "Run linter",
            "Run AST linter",
            "Check dependency boundary",
        )
        quality_positions = [names.index(name) for name in quality_checks]
        self.assertEqual(quality_positions, sorted(quality_positions))
        for name in (
            "Rebuild V8 static archive on macOS arm64",
            "Rebuild V8 static archive on Windows",
            "Run tests",
        ):
            with self.subTest(native_step=name):
                self.assertLess(max(quality_positions), names.index(name))
