from __future__ import annotations


from mac_workflow_cases_base import MACOS_REUSE_REQUIRED_STEPS, MacWorkflowContractBase, eval_step_if


class ParserAndConditionCases(MacWorkflowContractBase):
    def test_reuse_guard_truth_table_uses_actual_step_expressions(self) -> None:
        matrix = (("linux64", "ubuntu-latest"), ("mac-arm64", "macos-latest"), ("win64", "windows-latest"))
        proof_states = (
            ("success", "true", True),
            ("success", "false", False),
            ("failure", "true", False),
            ("skipped", "true", False),
            ("", "true", False),
            ("success", "", False),
        )
        for step in self.steps:
            name = step.get("name", "")
            if name in {
                "Verify optional local macOS evidence",
                "Report reused local macOS evidence",
            } or step.get("uses", "").startswith("actions/checkout@"):
                continue
            expression = step.get("if", "true")
            baseline = eval_step_if(expression, "mac-arm64", "macos-latest", "failure", "false")
            if not baseline:
                continue
            with self.subTest(step=name or step):
                for platform, os_name in matrix:
                    for outcome, reuse, should_run in proof_states:
                        original_run = eval_step_if(
                            expression, platform, os_name, "failure", "false"
                        )
                        expected = original_run and not (
                            platform == "mac-arm64"
                            and should_run
                            and name not in MACOS_REUSE_REQUIRED_STEPS
                        )
                        self.assertEqual(
                            eval_step_if(expression, platform, os_name, outcome, reuse),
                            expected,
                            (name, platform, outcome, reuse),
                        )

    def test_condition_context_models_real_pr_and_skipped_linux_steps(self) -> None:
        self.assertTrue(
            eval_step_if(
                "github.event_name == 'pull_request' && github.ref == 'refs/pull/123/merge' "
                "&& steps.mac_proof.outcome == 'success' "
                "&& steps.mac_proof.outputs.reuse == 'true'",
                "mac-arm64",
                "macos-latest",
                "success",
                "true",
            )
        )
        skipped_linux_only_steps = (
            "matrix.os != 'ubuntu-latest' "
            "&& steps.native_coverage_context.outcome == 'skipped' "
            "&& steps.native_coverage_cache_restore.outputs.cache-hit == '' "
            "&& steps.native_coverage_cache_verify.outputs.verified == '' "
            "&& steps.coverage.outcome == 'skipped'"
        )
        for platform, os_name in (("mac-arm64", "macos-latest"), ("win64", "windows-latest")):
            with self.subTest(platform=platform):
                self.assertTrue(
                    eval_step_if(skipped_linux_only_steps, platform, os_name, "skipped", "")
                )
        pr_linux_context = (
            "github.event_name == 'pull_request' && github.ref == 'refs/pull/123/merge' "
            "&& steps.native_coverage_context.outcome == 'skipped' "
            "&& steps.native_coverage_context.outputs.key == '' "
            "&& steps.native_coverage_cache_restore.outcome == 'skipped' "
            "&& steps.coverage.outcome == 'skipped'"
        )
        self.assertTrue(
            eval_step_if(pr_linux_context, "linux64", "ubuntu-latest", "skipped", "")
        )
        master_linux_context = (
            "github.event_name == 'push' && github.ref == 'refs/heads/master' "
            "&& steps.native_coverage_context.outcome == 'success' "
            "&& steps.native_coverage_cache_restore.outputs.cache-hit == 'false' "
            "&& steps.native_coverage_cache_verify.outcome == 'skipped' "
            "&& steps.coverage.outcome == 'success'"
        )
        self.assertTrue(
            eval_step_if(
                master_linux_context,
                "linux64",
                "ubuntu-latest",
                "skipped",
                "",
                event_name="push",
                ref="refs/heads/master",
            )
        )
        with self.assertRaisesRegex(AssertionError, "unmodeled context path"):
            eval_step_if("steps.future_step.outcome == 'success'", "mac-arm64", "macos-latest", "failure", "false")
