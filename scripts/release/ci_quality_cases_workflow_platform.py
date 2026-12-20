from __future__ import annotations

from ci_contract_workflow import expanded_ci

from ci_quality_cases_evidence_support import WorkflowContractBase


class V8PlatformWorkflowTests(WorkflowContractBase):
    def test_v8_reset_is_shared_before_type_check(self) -> None:
        self.assert_v8_reset_precedes_type_check(
            expanded_ci(),
            self.V8_RESET_CONDITION,
            "Rebuild V8 static archive on macOS arm64",
        )

    def test_macos_arm64_rebuilds_v8_before_linking(self) -> None:
        workflow = expanded_ci()
        self.assert_v8_rebuild_precedes_link_steps(
            workflow,
            "Rebuild V8 static archive on macOS arm64",
            "startsWith(matrix.platform, 'mac-')",
            "Run PlantUML smoke check",
        )

    def test_windows_rebuilds_v8_before_linking(self) -> None:
        workflow = expanded_ci()
        self.assert_v8_rebuild_precedes_link_steps(
            workflow,
            "Rebuild V8 static archive on Windows",
            "matrix.platform == 'win64'",
            "Run PlantUML smoke check on Windows",
            windows=True,
        )

    def test_v8_rebuild_order_contract_rejects_linking_before_archive_repair(self) -> None:
        workflow = expanded_ci()
        setup_name = "Rebuild V8 static archive on macOS arm64"
        setup_start = workflow.index(f"      - name: {setup_name}\n")
        setup_end = workflow.index("\n      - name:", setup_start + 1)
        setup = workflow[setup_start:setup_end + 1]
        mutated = workflow[:setup_start] + workflow[setup_end + 1:]
        run_tests_end = mutated.index("\n      - name:", mutated.index("      - name: Run tests\n"))
        mutated = mutated[:run_tests_end + 1] + setup + mutated[run_tests_end + 1:]
        with self.assertRaises(AssertionError):
            self.assert_v8_rebuild_precedes_link_steps(
                mutated,
                setup_name,
                "startsWith(matrix.platform, 'mac-')",
                "Run PlantUML smoke check",
            )

    def test_recovery_rejects_cleaning_the_previous_owner(self) -> None:
        workflow = expanded_ci()
        reset_name = "Reset V8 build state on macOS and Windows"
        reset = self.workflow_step(workflow, reset_name)
        legacy = reset.replace("katana-js-runtime", "katana-render-runtime")
        self.assertNotEqual(legacy, reset)
        with self.assertRaises(AssertionError):
            self.assert_v8_reset_precedes_type_check(
                workflow.replace(reset, legacy),
                self.V8_RESET_CONDITION,
                "Rebuild V8 static archive on macOS arm64",
            )

    def test_v8_reset_after_type_check_is_rejected(self) -> None:
        workflow = expanded_ci()
        reset_name = "Reset V8 build state on macOS and Windows"
        start = workflow.index(f"      - name: {reset_name}\n")
        end = workflow.index("\n      - name:", start + 1)
        reset = workflow[start:end + 1]
        mutated = workflow[:start] + workflow[end + 1:]
        type_check_end = mutated.index("\n      - name:", mutated.index("      - name: Check Rust types\n"))
        mutated = mutated[:type_check_end + 1] + reset + mutated[type_check_end + 1:]
        with self.assertRaises(AssertionError):
            self.assert_v8_reset_precedes_type_check(
                mutated,
                self.V8_RESET_CONDITION,
                "Rebuild V8 static archive on macOS arm64",
            )
