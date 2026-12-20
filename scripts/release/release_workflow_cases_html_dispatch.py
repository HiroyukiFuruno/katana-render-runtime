from __future__ import annotations

import os
import shlex
import subprocess
import tempfile
from pathlib import Path
from release_workflow_cases_base import ReleaseWorkflowContractBase


class ReleaseWorkflowHtmlDispatchTest(ReleaseWorkflowContractBase):
    def test_html_release_fidelity_check_dispatches_the_policy_selected_recipe(
        self,
    ) -> None:
        root = Path(__file__).parents[2]
        recipe_command = self.just_dry_run("html-release-fidelity-check").strip()
        self.assertEqual(
            recipe_command,
            'recipe="$(python3 scripts/release/html_fidelity_policy.py --format recipe)" '
            '&& root=\'\' && if [ -n "$root" ]; then just "$recipe" "$root"; '
            'else just "$recipe"; fi',
        )

        # 限定CIはPRのheadをcheckoutするため、runnerのGITHUB_SHA（merge SHA）とは異なる。
        checkout_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        environment = dict(os.environ, GITHUB_HEAD_REF="master", PR_HEAD_SHA=checkout_head)
        selection = subprocess.run(
            [
                "python3",
                "scripts/release/html_fidelity_policy.py",
                "--format",
                "recipe",
            ],
            cwd=root,
            env=environment,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        self.assertIn(selection, ("html-fidelity-check", "html-fidelity-interim-check", "html-fidelity-release95-check"))
        policy_path = (root / "scripts/release/html_fidelity_policy.py").resolve()
        isolated_command = recipe_command.replace(
            "python3 scripts/release/html_fidelity_policy.py",
            f"python3 {shlex.quote(str(policy_path))}",
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            isolated_justfile = Path(temporary_directory) / "Justfile"
            isolated_justfile.write_text(
                "\n".join(
                    (
                        "html-release-fidelity-check:",
                        f"    @{isolated_command}",
                        "html-fidelity-check:",
                        "    @echo html-fidelity-check",
                        "html-fidelity-interim-check:",
                        "    @echo html-fidelity-interim-check",
                        "html-fidelity-release95-check:",
                        "    @echo html-fidelity-release95-check",
                        "",
                    )
                ),
                encoding="utf-8",
            )
            dispatched = subprocess.run(
                [
                    "just",
                    "--justfile",
                    str(isolated_justfile),
                    "--working-directory",
                    temporary_directory,
                    "html-release-fidelity-check",
                ],
                cwd=temporary_directory,
                env=environment,
                capture_output=True,
                text=True,
            )
        self.assertEqual(dispatched.returncode, 0, dispatched.stderr)
        self.assertEqual(dispatched.stdout.strip(), selection)

        target = self.just_dry_run(f"{selection}-owned")
        phase, threshold = {
            "html-fidelity-check": ("final", "99"),
            "html-fidelity-interim-check": ("interim", "90"),
            "html-fidelity-release95-check": ("release95", "95"),
        }[selection]
        if phase != "final":
            self.assertIn(f"--phase {phase} --min-score {threshold}", target)
        else:
            self.assertIn(f"--min-score {threshold}", target)
        self.assertEqual(target.count("--min-score"), 1)

    def test_html_diagram_consumers_keep_both_phase_thresholds_and_independent_cases(
        self,
    ) -> None:
        for phase, threshold, parent, output in (
            (
                "final",
                "99",
                "html-fidelity-check",
                "tmp/html-fidelity/diagram-consumer",
            ),
            (
                "interim",
                "90",
                "html-fidelity-interim-check",
                "tmp/html-fidelity/interim/diagram-consumer",
            ),
            (
                "release95",
                "95",
                "html-fidelity-release95-check",
                "tmp/html-fidelity/release95/diagram-consumer",
            ),
        ):
            with self.subTest(phase=phase):
                parent_command = self.just_dry_run(f"{parent}-owned")
                self.assertIn('base="${root:-tmp/html-fidelity}"', parent_command)
                suffix = "diagram-consumer" if phase == "final" else f"{phase}/diagram-consumer"
                self.assertIn(
                    f'just html-diagram-consumer-check {phase} "$base/{suffix}"',
                    parent_command,
                )
                lexer = shlex.shlex(
                    self.just_dry_run("html-diagram-consumer-check", phase, output),
                    posix=True,
                    punctuation_chars=True,
                )
                lexer.whitespace_split = True
                command = list(lexer)
                for option, expected in (
                    ("--phase", phase),
                    ("--min-score", threshold),
                ):
                    self.assertEqual(command[command.index(option) + 1], expected)
                for fixture in ("mermaid-class-diagram", "drawio-class-diagram"):
                    self.assertIn(fixture, command)
