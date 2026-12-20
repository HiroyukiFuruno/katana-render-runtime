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

    def test_linux_native_and_publication_jobs_install_font_link_dependencies(self) -> None:
        root = Path(__file__).parents[2]
        setup_script = (root / "scripts/release/install-linux-runtime-prerequisites.sh").read_text(
            encoding="utf-8"
        )
        install = re.search(
            r"^sudo apt-get install -y ([^\n]+)$", setup_script, re.MULTILINE
        )
        self.assertIsNotNone(install)
        runtime_packages = {
            "fonts-ipafont-gothic",
            "fonts-noto-cjk",
            "graphviz",
            "libfontconfig-dev",
            "libfreetype-dev",
        }
        assert install is not None
        self.assertEqual(set(shlex.split(install.group(1))), runtime_packages)

        workflows = (
            ("ci", self.ci, 2),
            ("preflight", self.preflight, 1),
            ("release", self.release, 1),
        )
        invocation = "bash scripts/release/install-linux-runtime-prerequisites.sh"
        for name, workflow, invocations in workflows:
            with self.subTest(workflow=name):
                self.assertEqual(workflow.count(invocation), invocations)

        retry_commands = re.findall(
            r"^\s*sudo apt-get install -y ([^\n]+)$", self.retry, re.MULTILINE
        )
        self.assertEqual(len(retry_commands), 1)
        self.assertEqual(
            set(shlex.split(retry_commands[0])),
            {"libfontconfig-dev", "libfreetype-dev"},
        )
        self.assertNotIn(invocation, self.retry)

    def test_owned_svg_model_tests_are_in_both_rustfmt_recipes(self) -> None:
        root = Path(__file__).parents[2]
        vendor = root / "crates/katana-render-runtime/vendor/svg-engine"
        macro = re.compile(r'owned_svg_model_tests!\s*\(\s*"([^"\n]+)"\s*\)')
        referenced = {
            (path.parent / match).resolve()
            for path in vendor.rglob("*.rs")
            for match in macro.findall(path.read_text(encoding="utf-8"))
        }
        self.assertTrue(referenced)
        child = re.compile(r'#\[path\s*=\s*"([^"\n]*_model_tests\.rs)"\]')
        for recipe, extra in (("fmt", []), ("fmt-check", ["--check"])):
            with self.subTest(recipe=recipe):
                prefix = ["rustfmt", "--edition", "2024", *extra]
                commands = [shlex.split(line) for line in self.just_dry_run(recipe).splitlines()]
                targets = {
                    path.resolve()
                    for command in commands
                    if command[: len(prefix)] == prefix
                    and ("--check" in command) == bool(extra)
                    for pattern in command[len(prefix) :]
                    for path in root.glob(pattern)
                }
                self.assertTrue(referenced <= targets, referenced - targets)
                children = {
                    (path.parent / match).resolve()
                    for path in targets
                    for match in child.findall(path.read_text(encoding="utf-8"))
                }
                self.assertTrue(children <= targets, children - targets)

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
