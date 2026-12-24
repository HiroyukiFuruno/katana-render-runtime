from __future__ import annotations

import re
import shlex
import subprocess
import tempfile
from pathlib import Path
from release_workflow_cases_base import ReleaseWorkflowContractBase


class ReleaseWorkflowCoreTest(ReleaseWorkflowContractBase):
    def test_full_ci_has_no_master_push_trigger(self) -> None:
        triggers = self.ci.split("\non:\n", 1)[1].split("\nconcurrency:", 1)[0]
        self.assertNotIn("\n  push:", "\n" + triggers)
        self.assertIn("\n  pull_request:", "\n" + triggers)

    def test_merged_release_publishes_without_repeating_preflight(self) -> None:
        triggers = self.release.split("\non:\n", 1)[1].split("\nconcurrency:", 1)[0]
        self.assertIn("\n  pull_request:\n    types: [closed]", "\n" + triggers)
        self.assertNotIn("workflow_run", self.release)
        self.assertIn("github.event.pull_request.merged == true", self.release)
        self.assertNotIn("release-verify", self.release)
        self.assertNotIn("html-performance-evidence-acquire", self.release)

    def assert_apt_packages(self, source: str, expected: set[str]) -> None:
        installs = re.findall(r"^\s*sudo apt-get install -y ([^\n]+)$", source, re.MULTILINE)
        self.assertEqual(len(installs), 1)
        self.assertEqual(set(shlex.split(installs[0])), expected)

    def test_linux_native_and_publication_jobs_install_font_link_dependencies(self) -> None:
        root = Path(__file__).parents[2]
        script = "scripts/release/install-linux-runtime-prerequisites.sh"
        invocation = f"bash {script}"
        libraries = {"libfontconfig-dev", "libfreetype-dev"}
        runtime = libraries | {"graphviz", "fontconfig"}
        self.assert_apt_packages((root / script).read_text(encoding="utf-8"), runtime)
        self.assert_apt_packages(self.retry, libraries)
        self.assertNotIn(invocation, self.retry)
        self.assertEqual(self.ci.count(invocation), 2)

        github = root / ".github"
        standard = "Install Linux runtime test prerequisites"
        paths = (
            ("actions/native-checks/action.yml", standard),
            ("actions/preflight-tools/action.yml", standard),
            ("workflows/release.yml", standard),
            ("workflows/release-preflight.yml", standard),
            ("workflows/os-limited-fix.yml", "Install Linux runtime prerequisites"),
            ("workflows/published-install.yml", "Install Linux rendering prerequisites"),
        )
        revisions = set()
        for name, step in paths:
            with self.subTest(workflow=name):
                workflow = (github / name).read_text(encoding="utf-8")
                install = self.workflow_step(workflow, step)
                if name == "workflows/published-install.yml":
                    self.assertNotIn(invocation, workflow)
                    self.assert_apt_packages(install, runtime)
                else:
                    self.assertEqual(workflow.count(invocation), 1)
                    self.assertIn(f"run: {invocation}", install)
                revisions.add(self.font_action_revision(workflow, install))
        self.assertEqual(len(revisions), 1)

    def font_action_revision(self, workflow: str, install: str) -> str:
        name = "Install verified Linux rendering fonts"
        self.assertEqual(workflow.count(name), 1)
        fonts = self.workflow_step(workflow, name)
        self.assertTrue(workflow.split(install, 1)[1].lstrip("\n").startswith(fonts))
        condition = re.compile(r"^        if: (.+)$", re.MULTILINE)
        self.assertEqual(condition.findall(install), condition.findall(fonts))
        self.assertNotIn("with:", fonts)
        self.assertNotIn("continue-on-error:", fonts)
        ref = re.search(
            r"^        uses: HiroyukiFuruno/katana-render-validation/\.github/actions/"
            r"linux-fonts@([0-9a-f]{40})$", fonts, re.MULTILINE,
        )
        self.assertIsNotNone(ref)
        assert ref is not None
        return ref.group(1)

    def test_format_recipes_cover_the_workspace_and_harness_after_svg_transfer(self) -> None:
        harness = "scripts/html/performance-harness/Cargo.toml"
        for recipe, extra in (("fmt", []), ("fmt-check", ["--", "--check"])):
            with self.subTest(recipe=recipe):
                commands = [
                    shlex.split(line) for line in self.just_dry_run("CARGO=cargo", recipe).splitlines()
                ]
                self.assertFalse(any("svg_engine_" in token for line in commands for token in line))
                self.assertIn(["cargo", "fmt", "--all", *extra], commands)
                if extra:
                    self.assertIn(["just", "performance-harness-fmt-check"], commands)
                    commands = [
                        shlex.split(line)
                        for line in self.just_dry_run("CARGO=cargo", "performance-harness-fmt-check").splitlines()
                    ]
                expected = ["fmt", "--manifest-path", harness, "--all", *extra]
                self.assertIn(["cargo", *expected], commands)

    def test_ubuntu_capacity_reference_precedes_cached_target_checks_and_coverage(
        self,
    ) -> None:
        name = "Initialize fixed capacity reference"
        step = self.workflow_step(self.ci, name)
        self.assertIn("if: matrix.os == 'ubuntu-latest'", step)
        self.assertEqual(
            shlex.split(step.split("run:", 1)[1].strip()),
            [
                "python3",
                "scripts/build/initialize_ci_capacity_state.py",
                "--root",
                "$PWD",
            ],
        )
        for later in ("Check Rust types", "Run coverage"):
            with self.subTest(later=later):
                self.assertLess(
                    self.ci.index(f"- name: {name}\n"),
                    self.ci.index(f"- name: {later}\n"),
                )

    def test_html_fidelity_recipes_preserve_bash_status_from_their_just_dry_run(
        self,
    ) -> None:
        root = Path(__file__).parents[2]
        for recipe in ("html-fidelity-check", "html-fidelity-interim-check", "html-fidelity-release95-check"):
            with self.subTest(recipe=recipe):
                command = next(
                    line.strip()
                    for line in self.just_dry_run(f"{recipe}-owned").splitlines()
                    if "status=0;" in line
                )
                terminal = command.rsplit(";", 1)[-1].strip()
                self.assertEqual(terminal, 'exit "$status"')
                for expected_status in (0, 1):
                    with self.subTest(status=expected_status):
                        completed = subprocess.run(
                            ["bash", "-c", f"status={expected_status}; {terminal}"],
                            cwd=root,
                            capture_output=True,
                            text=True,
                        )
                        self.assertEqual(completed.returncode, expected_status)

    def test_explicit_visual_runs_use_the_managed_output_owner(self) -> None:
        for recipe in ("html-fidelity-check", "html-fidelity-interim-check", "html-fidelity-release95-check"):
            with self.subTest(recipe=recipe):
                command = self.just_dry_run(recipe, "tmp/html-fidelity-runs/example")
                self.assertIn("managed_validation_output.py --family html-fidelity", command)
                self.assertIn(f"-- just {recipe}-owned", command)
        for family in ("drawio-full", "drawio-ci"):
            recipe = family.replace("drawio-", "drawio-compare-")
            with self.subTest(recipe=recipe):
                command = self.just_dry_run(recipe)
                self.assertIn(f"managed_validation_output.py --family {family}", command)
                self.assertIn(f"-- just {recipe}-owned", command)
        stage = self.just_dry_run("html-performance-catalog-captures", "tmp/html-performance-stage90/example")
        self.assertIn("managed_validation_output.py --family html-stage90", stage)
        self.assertIn("--keep-previous", stage)
        self.assertIn("-- just html-performance-catalog-captures-owned", stage)

    def test_html_fidelity_fresh_root_rejects_reuse_and_invalid_paths(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            command = self.just_dry_run(
                "html-fidelity-fresh-root", "tmp/html-fidelity-runs/example"
            ).strip()
            first = subprocess.run(["bash", "-c", command], cwd=root, capture_output=True)
            self.assertEqual(first.returncode, 0)
            marker = root / "tmp/html-fidelity-runs/example/marker"
            marker.write_text("preserved", encoding="utf-8")
            second = subprocess.run(["bash", "-c", command], cwd=root, capture_output=True)
            self.assertNotEqual(second.returncode, 0)
            self.assertEqual(marker.read_text(encoding="utf-8"), "preserved")
            invalid = self.just_dry_run(
                "html-fidelity-fresh-root", "tmp/html-fidelity-runs/../other"
            ).strip()
            rejected = subprocess.run(["bash", "-c", invalid], cwd=root, capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
