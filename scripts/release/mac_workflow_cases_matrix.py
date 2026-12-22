from __future__ import annotations


from mac_workflow_cases_base import EVIDENCE, MacWorkflowContractBase, eval_step_if, workflow_job


class MatrixAndToolsCases(MacWorkflowContractBase):
    def test_windows_review_process_tree_tests_run_only_on_windows(self) -> None:
        step = next(
            step for step in self.steps
            if step.get("name") == "Run Windows review process tree tests"
        )
        self.assertEqual(step.get("if"), "matrix.os == 'windows-latest'")
        self.assertEqual(
            step.get("run"),
            "python -m unittest discover -s scripts/hooks -p local_review_windows_job_test.py -v",
        )
        self.assertTrue(eval_step_if(step["if"], "win64", "windows-latest", "failure", "false"))
        self.assertFalse(eval_step_if(step["if"], "mac-arm64", "macos-latest", "failure", "false"))

    def test_macos_installs_imagemagick_before_the_browser_test(self) -> None:
        name = "Install ImageMagick for the macOS browser test"
        names = [step.get("name", "") for step in self.steps]
        self.assertLess(names.index(name), names.index("Run macOS official producer browser test"))
        install = self.steps[names.index(name)]
        self.assertEqual(install["if"], "matrix.platform == 'mac-arm64' && (steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')")
        self.assertEqual(install["run"], "brew install imagemagick")
        self.assertNotIn("continue-on-error", install)

    def test_linux_runtime_asset_lane_installs_pinned_cargo_shear(self) -> None:
        name = "Install cargo-shear for Linux runtime asset validation"
        names = [step.get("name", "") for step in self.steps]
        self.assertLess(names.index(name), names.index("Run runtime asset script tests"))
        self.assertEqual(self.steps[names.index(name)]["if"], "matrix.os == 'ubuntu-latest'")
        section = self.workflow.split(f"      - name: {name}\n", 1)[1].split("\n      - name:", 1)[0]
        self.assertIn("tool: cargo-shear@1.14.1", section)
        self.assertIn("fallback: none", section)

    def test_browser_tests_install_both_required_browser_channels(self) -> None:
        names = [step.get("name", "") for step in self.steps]
        for name, browser_test, command in (
            ("Install Chrome for the macOS official producer browser test",
             "Run macOS official producer browser test", "bunx playwright install chrome chromium"),
            ("Install Google Chrome for independent HTML reference",
             "Run runtime asset script tests", "bunx playwright install --with-deps chrome chromium"),
        ):
            with self.subTest(step=name):
                index = names.index(name)
                self.assertLess(index, names.index(browser_test))
                self.assertEqual(self.steps[index]["run"], command)

    def test_linux_imagemagick_installation_is_outside_mac_reuse_scope(self) -> None:
        install = next(
            step for step in self.steps
            if step.get("name") == "Install pinned ImageMagick for HTML comparison"
        )
        self.assertEqual(install.get("if"), "matrix.os == 'ubuntu-latest'")
        self.assertNotIn(install["name"], EVIDENCE.MAC_WORKFLOW_STEP_COMMANDS)
        self.assertNotIn("continue-on-error", install)
        for platform, os_name, expected in (
            ("linux64", "ubuntu-latest", True),
            ("mac-arm64", "macos-latest", False),
            ("win64", "windows-latest", False),
        ):
            for outcome, reuse in (("success", "true"), ("failure", "false")):
                with self.subTest(platform=platform, outcome=outcome):
                    self.assertEqual(
                        eval_step_if(install["if"], platform, os_name, outcome, reuse), expected
                    )
        names = [step.get("name", "") for step in self.steps]
        self.assertLess(names.index(install["name"]), names.index("Run runtime asset script tests"))

    def test_required_matrix_and_draft_job_gate_remain_intact(self) -> None:
        for entry in (
            "- {os: ubuntu-latest, platform: linux64, python: python3, check_name: 'ubuntu-latest, linux64'}",
            "- {os: macos-latest, platform: mac-arm64, python: python3, check_name: 'mac-arm64'}",
            "- {os: windows-latest, platform: win64, python: python, check_name: 'windows-latest, win64'}",
        ):
            self.assertIn(entry, self.workflow)
        self.assertIn("format('Test and Build ({0})', matrix.check_name)", self.test_job)
        graphviz = next(
            step for step in self.steps
            if step.get("name") == "Install Graphviz for PlantUML on macOS"
        )
        self.assertEqual(
            graphviz.get("if"),
            "matrix.platform == 'mac-arm64' && (steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')",
        )
        self.assertIn("github.event.pull_request.draft == false", self.test_job)
        self.assertIn("    needs: [validation_scope, static-quality]\n", self.test_job)
        paired_job = workflow_job(self.workflow, "paired-performance")
        self.assertIn("needs: [validation_scope, test]", paired_job)
        preflight_job = workflow_job(self.workflow, "preflight")
        self.assertIn("needs: [validation_scope, test, paired-performance]", preflight_job)
        self.assertIn('test "$TEST_RESULT" = success && test "$PERFORMANCE_RESULT" = success', preflight_job)
        self.assertIn("github.event.pull_request.draft == false", preflight_job)
        self.assertNotIn("SKIP", self.workflow)
