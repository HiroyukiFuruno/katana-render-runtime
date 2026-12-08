from __future__ import annotations

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

from draft_ci_contract_test import evaluate


ROOT = Path(__file__).parents[2]
CI_PATH = ROOT / ".github/workflows/test-and-build.yml"
EVIDENCE_PATH = ROOT / "scripts/release/local_macos_evidence.py"
EVIDENCE_SPEC = importlib.util.spec_from_file_location("local_macos_evidence", EVIDENCE_PATH)
assert EVIDENCE_SPEC and EVIDENCE_SPEC.loader
EVIDENCE = importlib.util.module_from_spec(EVIDENCE_SPEC)
EVIDENCE_SPEC.loader.exec_module(EVIDENCE)

# WHY: 証拠再利用時もmacOS browser契約検査に必要な実行環境を準備する。
MACOS_REUSE_REQUIRED_STEPS = {
    "Install Bun",
    "Install JavaScript dependencies",
    "Install just",
    "Install Chrome for the macOS official producer browser test",
    "Install ImageMagick for the macOS browser test",
    "Run macOS official producer browser test",
}

def workflow_job(workflow: str, job_name: str) -> str:
    jobs = workflow.split("jobs:\n", 1)[1]
    marker = f"  {job_name}:\n"
    start = jobs.index(marker)
    remainder = jobs[start + len(marker) :]
    next_job = re.search(r"^  [A-Za-z0-9_-]+:\s*$", remainder, re.MULTILINE)
    return remainder[: next_job.start()] if next_job else remainder


def workflow_steps(job: str) -> list[dict[str, str]]:
    steps: list[dict[str, str]] = []
    current: list[str] = []
    step_section = job.split("    steps:\n", 1)[1]
    for line in step_section.splitlines():
        if line.startswith("      - "):
            if current:
                steps.append(parse_step(current))
            current = [line]
        elif current and (line.startswith("        ") or not line):
            current.append(line)
        elif current:
            steps.append(parse_step(current))
            current = []
    if current:
        steps.append(parse_step(current))
    return steps


def workflow_job_condition(job: str) -> str:
    lines = job.splitlines()
    condition = lines.index("    if: >-")
    expression: list[str] = []
    for line in lines[condition + 1 :]:
        if not line.startswith("      "):
            break
        expression.append(line.strip())
    return " ".join(expression)


def parse_step(lines: list[str]) -> dict[str, str]:
    step: dict[str, str] = {}
    marker = re.match(r"\s*-\s+(name|uses):\s*(.*)$", lines[0])
    if marker:
        step[marker.group(1)] = marker.group(2).strip()
    for index, line in enumerate(lines):
        match = re.match(r"\s{8}(name|id|if|run|continue-on-error):\s*(.*)$", line)
        if match:
            key, value = match.group(1), match.group(2).strip()
            if key == "if" and value in {">-", ">"}:
                folded: list[str] = []
                for continuation in lines[index + 1 :]:
                    if not continuation.startswith("          "):
                        break
                    folded.append(continuation.strip())
                value = " ".join(folded)
            step[key] = value
    return step


def eval_step_if(
    expression: str,
    platform: str,
    os_name: str,
    outcome: str,
    reuse: str,
    html_phase: str = "final",
    *,
    event_name: str = "pull_request",
    ref: str | None = None,
) -> bool:
    actual_ref = ref or (
        "refs/pull/123/merge" if event_name == "pull_request" else "refs/heads/master"
    )
    mac_job = platform == "mac-arm64" and event_name == "pull_request"
    linux_job = (
        platform == "linux64"
        and os_name == "ubuntu-latest"
        and event_name in {"push", "workflow_dispatch"}
        and actual_ref == "refs/heads/master"
    )
    values = {
        "matrix.platform": platform,
        "matrix.os": os_name,
        "steps.mac_proof.outcome": outcome if mac_job else "skipped",
        "steps.mac_proof.outputs.reuse": reuse if mac_job else "",
        "steps.html_policy.outputs.phase": html_phase,
        "steps.native_coverage_context.outcome": "success" if linux_job else "skipped",
        "steps.native_coverage_context.outputs.context": "context.json" if linux_job else "",
        "steps.native_coverage_context.outputs.key": "coverage-key" if linux_job else "",
        "steps.native_coverage_cache_restore.outcome": "success" if linux_job else "skipped",
        "steps.native_coverage_cache_restore.outputs.cache-hit": "false" if linux_job else "",
        "steps.native_coverage_cache_verify.outcome": "skipped",
        "steps.native_coverage_cache_verify.outputs.verified": "",
        "steps.coverage.outcome": "success" if linux_job else "skipped",
    }
    translated = re.sub(
        r"\b(?:matrix|steps)(?:\.[A-Za-z_][A-Za-z0-9_-]*)+\b",
        lambda match: repr(_required_condition_value(values, match.group())),
        expression,
    )
    environment: dict[str, object] = {
        "github": {
            "event_name": event_name,
            "ref": actual_ref,
            "event": {"pull_request": {"draft": False}},
        }
    }
    translated = translated.replace("success()", "true")
    translated = translated.replace("failure()", "false")
    translated = translated.replace("cancelled()", "false")
    return evaluate(translated, environment)


def _required_condition_value(values: dict[str, str], path: str) -> str:
    if path not in values:
        raise AssertionError(f"workflow condition uses an unmodeled context path: {path}")
    return values[path]


class LocalMacOSWorkflowContractTest(unittest.TestCase):
    workflow: ClassVar[str]
    test_job: ClassVar[str]
    steps: ClassVar[list[dict[str, str]]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.workflow = CI_PATH.read_text(encoding="utf-8")
        cls.test_job = workflow_job(cls.workflow, "test")
        cls.steps = workflow_steps(cls.test_job)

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

    def test_mac_quality_steps_exactly_cover_the_evidence_command_map(self) -> None:
        mac_applicable_names = {
            step["name"]
            for step in self.steps
            if step.get("name")
            and any(
                eval_step_if(step.get("if", "true"), "mac-arm64", "macos-latest", outcome, reuse)
                for outcome, reuse in (("failure", "false"), ("success", "true"))
            )
        }
        self.assertEqual(mac_applicable_names, set(EVIDENCE.MAC_WORKFLOW_STEP_COMMANDS))
        mac_quality_names = {
            name
            for name, command_ids in EVIDENCE.MAC_WORKFLOW_STEP_COMMANDS.items()
            if command_ids
        }
        self.assertTrue(mac_quality_names)
        mapped_commands = {
            command_id
            for command_ids in EVIDENCE.MAC_WORKFLOW_STEP_COMMANDS.values()
            for command_id in command_ids
        }
        self.assertEqual(mapped_commands, {command_id for command_id, _ in EVIDENCE.COMMANDS})

    def test_html_evidence_uploads_follow_the_selected_phase(self) -> None:
        final_upload = next(
            step for step in self.steps
            if step.get("name") == "Upload independent HTML comparison evidence"
        )
        interim_upload = next(
            step for step in self.steps
            if step.get("name") == "Upload interim HTML comparison evidence"
        )
        for platform, os_name, phase, expected_final, expected_interim in (
            ("linux64", "ubuntu-latest", "final", True, False),
            ("linux64", "ubuntu-latest", "interim", False, True),
            ("mac-arm64", "macos-latest", "final", False, False),
            ("win64", "windows-latest", "interim", False, False),
        ):
            with self.subTest(platform=platform, phase=phase):
                self.assertEqual(
                    eval_step_if(
                        final_upload["if"], platform, os_name, "failure", "false", phase
                    ),
                    expected_final,
                )
                self.assertEqual(
                    eval_step_if(
                        interim_upload["if"], platform, os_name, "failure", "false", phase
                    ),
                    expected_interim,
                )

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

    def test_unknown_mac_quality_step_disables_evidence_scope_reuse(self) -> None:
        self.assertTrue(EVIDENCE.workflow_scope_supported(CI_PATH))
        injected_step = (
            "      - name: New Mac quality task\n"
            "        if: (matrix.platform != 'mac-arm64' || steps.mac_proof.outcome != 'success' || steps.mac_proof.outputs.reuse != 'true')\n"
            "        run: just new-quality-check\n\n"
        )
        mutated = self.workflow.replace("      - name: Run tests\n", injected_step + "      - name: Run tests\n", 1)
        self.assertNotEqual(mutated, self.workflow)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "workflow.yml"
            path.write_text(mutated, encoding="utf-8")
            self.assertFalse(EVIDENCE.workflow_scope_supported(path))

            extra_command = self.workflow.replace(
                "        run: just unit-test\n",
                "        run: just unit-test && just unreviewed-check\n",
                1,
            )
            self.assertNotEqual(extra_command, self.workflow)
            path.write_text(extra_command, encoding="utf-8")
            self.assertFalse(EVIDENCE.workflow_scope_supported(path))

    def test_proof_step_is_optional_and_report_remains_after_it(self) -> None:
        proof = next(step for step in self.steps if step.get("id") == "mac_proof")
        report = next(step for step in self.steps if step.get("name") == "Report reused local macOS evidence")
        self.assertEqual(proof.get("continue-on-error"), "true")
        self.assertIn("github.event_name == 'pull_request'", proof["if"])
        self.assertIn("--verify", self.workflow)
        self.assertIn("steps.mac_proof.outcome == 'success'", report["if"])
        self.assertIn("steps.mac_proof.outputs.reuse == 'true'", report["if"])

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

    def test_previous_workflow_hash_cannot_satisfy_the_current_scope(self) -> None:
        previous_hashes = (
            "abb4783fe6442cb41afe87d699eed779c9af840fad4089c409912cd0099ccda6",
            "90af766fe88afe6b31e957248c2e3aa3d66b4c3505d0b7a6ffc6e4d649c35c27",
            "3001411b004161561ddc1ef97bcada596271597df40b58656e3669a010cbb7d1",
            "0910109559adc7c9ee68cc6a7d2001996c732ec70670b2df0a061d354a2d1cc5",
            "3079f7d72844b4d7f5c0bcb6308a552715302b3840b205fb51f19e139da22c50",
            "44d135c35f89f5865af191b12cead8c3f45749272268a12efd1394c3a290b36a",
            "8840314e973333983ccae5b338338dfde0c19c264ac16f4d7662aecf5fbcc795",
            "a632de2fa6c15e435dd820bcdd0eca7f2f8c08d8ec7a5a6ecbd4055d55de8290",
            "ae6a1e690eda17aed4d42a13145c29c1b9869301c2aadeeddbaf60366c4013be",
            "b7226b9b6c7cc4d5b7e4e43d198fd934fff68e165d4f148202f9d1ba86ded672",
            "bfc837380ceca4025bf9f8e4c6fec7e666a74c25c8c242755de949dbc1d0718b",
            "eeb6ee4a7b8941b543715f07596c47f0bee8563d25450ef640176390fbad8502",
            "c3899cef46f58b9478e84f88c21686f5ba0e7488381ed6b7fb7e78ef224bdeb8",
        )
        current_hash = EVIDENCE.workflow_digest(CI_PATH)
        self.assertTrue(EVIDENCE.workflow_scope_supported(CI_PATH))
        self.assertEqual(current_hash, EVIDENCE.SUPPORTED_WORKFLOW_SHA256)
        for previous_hash in previous_hashes:
            with self.subTest(previous_hash=previous_hash):
                self.assertNotEqual(current_hash, previous_hash)
                self.assertNotEqual(EVIDENCE.scope_digest(previous_hash), EVIDENCE.scope_digest(current_hash))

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

    def test_macos_installs_imagemagick_before_the_browser_test(self) -> None:
        name = "Install ImageMagick for the macOS browser test"
        names = [step.get("name", "") for step in self.steps]
        self.assertLess(names.index(name), names.index("Run macOS official producer browser test"))
        install = self.steps[names.index(name)]
        self.assertEqual(install["if"], "matrix.platform == 'mac-arm64'")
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
            "- os: ubuntu-latest\n            platform: linux64\n            check_name: ubuntu-latest, linux64",
            "- os: macos-latest\n            platform: mac-arm64\n            check_name: mac-arm64",
            "- os: windows-latest\n            platform: win64\n            check_name: windows-latest, win64",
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


if __name__ == "__main__":
    unittest.main()
