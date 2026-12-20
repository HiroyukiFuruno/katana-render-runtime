from __future__ import annotations

from ci_contract_workflow import expanded_ci

from ci_quality_cases_evidence_support import WorkflowContractBase


class V8PlatformWorkflowTests(WorkflowContractBase):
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
        for os_name, condition, suffix in (
            ("macOS arm64", "startsWith(matrix.platform, 'mac-')", ""),
            ("Windows", "matrix.platform == 'win64'", " on Windows"),
        ):
            with self.subTest(platform=os_name):
                name = f"Rebuild V8 static archive on {os_name}"
                setup = self.workflow_step(workflow, name)
                legacy = setup.replace("katana-js-runtime", "katana-render-runtime")
                self.assertNotEqual(legacy, setup)
                with self.assertRaises(AssertionError):
                    self.assert_v8_rebuild_precedes_link_steps(
                        workflow.replace(setup, legacy),
                        name,
                        condition,
                        "Run PlantUML smoke check" + suffix,
                        windows=os_name == "Windows",
                    )
