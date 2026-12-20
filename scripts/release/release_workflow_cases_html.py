from __future__ import annotations

import shlex
import subprocess
import tempfile
import textwrap
from pathlib import Path
from release_workflow_cases_base import ReleaseWorkflowContractBase


class ReleaseWorkflowHtmlTest(ReleaseWorkflowContractBase):
    def test_html_fidelity_interaction_uses_owner_with_krr_report(self) -> None:
        report = "tmp/html-interaction/explicit-report.json"
        for rtk in ("", "rtk"):
            with self.subTest(rtk=rtk):
                dry_run = self.just_dry_run(
                    f"RTK={rtk}", f"HTML_INTERACTION_REPORT={report}", "html-interaction-check",
                )
                prefix = "rtk proxy " if rtk else ""
                self.assertIn('html_root="$(python3 -B scripts/release/module_packages.py html-root)"', dry_run)
                self.assertIn(
                    f'KRR_HTML_INTERACTION_REPORT="$report" {prefix}cargo test --release --locked '
                    '-p katana-render-html --lib --manifest-path "$html_root/Cargo.toml" '
                    '--target-dir "${CARGO_TARGET_DIR:-target}" interaction_state_is_derived_from_the_runtime_snapshot',
                    dry_run,
                )
                self.assertIn(f'report="{report}"', dry_run)
                self.assertIn(f'report="{Path(__file__).parents[2]}/$report"', dry_run)
                self.assertIn('--krr-report "$report"', dry_run)

    def test_html_fidelity_recipes_skip_heavy_followups_after_failure(self) -> None:
        root = Path(__file__).parents[2]
        for recipe in ("html-fidelity-check", "html-fidelity-interim-check", "html-fidelity-release95-check"):
            with self.subTest(recipe=recipe):
                command = next(
                    line.strip()
                    for line in self.just_dry_run(f"{recipe}-owned").splitlines()
                    if "status=0;" in line
                )
                command = 'root=""; base="tmp/html-fidelity"; status=0;' + command.split("status=0;", 1)[1]
                with tempfile.TemporaryDirectory() as temporary_directory:
                    calls = Path(temporary_directory) / "calls"
                    stub = textwrap.dedent(
                        f'''\
                        CALLS={shlex.quote(str(calls))}
                        FAIL_STAGE=""
                        record_stage() {{ printf '%s\\n' "$1" >> "$CALLS"; }}
                        just() {{
                          case "$*" in
                            *browser-contract-test*) stage=browser ;;
                            *html-diagram-consumer-check*) stage=diagram ;;
                            *html-dynamic-fidelity*) stage=dynamic ;;
                            *html-input-state-fidelity*) stage=input ;;
                            *) stage=unknown ;;
                          esac
                          record_stage "$stage"
                          [[ "$stage" == "$FAIL_STAGE" ]] && return 1
                          return 0
                        }}
                        bun() {{
                          case "$*" in
                            *visual-state-fidelity_test.ts*|*interim-feature-results_test.ts*) stage=feature ;;
                            *fidelity-suite.ts*) stage=fidelity ;;
                            *reports-final*) stage=reports ;;
                            *reports-interim*) stage=reports ;;
                            *reports-release95*) stage=reports ;;
                            *) stage=unknown ;;
                          esac
                          record_stage "$stage"
                          [[ "$stage" == "$FAIL_STAGE" ]] && return 1
                          return 0
                        }}
                        '''
                    )
                    expected = [
                        "browser",
                        "feature",
                        "fidelity",
                        "diagram",
                        "dynamic",
                        "input",
                        "reports",
                    ]
                    for failure in ["", *expected]:
                        with self.subTest(failure=failure):
                            script = f'{stub}FAIL_STAGE={shlex.quote(failure)}\n{command}'
                            completed = subprocess.run(
                                ["bash", "-c", script],
                                cwd=root,
                                capture_output=True,
                                text=True,
                            )
                            expected_exit = 0 if not failure else 1
                            self.assertEqual(
                                completed.returncode, expected_exit, completed.stderr
                            )
                            observed = calls.read_text(encoding="utf-8").splitlines()
                            calls.write_text("", encoding="utf-8")
                            if not failure:
                                expected_calls = expected
                            else:
                                failure_index = expected.index(failure)
                                expected_calls = expected[: max(4, failure_index + 1)]
                            self.assertEqual(observed, expected_calls)

    def test_html_fidelity_uses_release_profile_for_probe_and_libtest_inputs(
        self,
    ) -> None:
        cases = (
            (
                "html-fidelity-probe-build",
                ("--retain-build-profile release", "build --release"),
            ),
            (
                "html-fidelity-check-owned",
                ("cargo test --release -p katana-render-html", "toc-test-build.jsonl"),
            ),
            (
                "html-fidelity-interim-check-owned",
                ("cargo test --release -p katana-render-html", "toc-test-build.jsonl"),
            ),
            (
                "html-fidelity-release95-check-owned",
                ("cargo test --release -p katana-render-html", "toc-test-build.jsonl"),
            ),
            (
                "html-dynamic-fidelity-check",
                ("cargo test --release -p katana-render-html", 'output="$base/dynamic"'),
            ),
            (
                "html-dynamic-fidelity-interim-check",
                (
                    "cargo test --release -p katana-render-html",
                    'output="$base/dynamic-interim"',
                ),
            ),
            (
                "html-dynamic-fidelity-release95-check",
                (
                    "cargo test --release -p katana-render-html",
                    'output="$base/dynamic-release95"',
                ),
            ),
            (
                "html-input-state-fidelity-check",
                (
                    "cargo test --release -p katana-render-html",
                    'output="$base/input-state"',
                ),
            ),
            (
                "html-input-state-fidelity-interim-check",
                (
                    "cargo test --release -p katana-render-html",
                    'output="$base/input-state-interim"',
                ),
            ),
            (
                "html-input-state-fidelity-release95-check",
                (
                    "cargo test --release -p katana-render-html",
                    'output="$base/input-state-release95"',
                ),
            ),
            (
                "html-performance-catalog-captures-owned",
                ("cargo test --release -p katana-render-runtime", "test-build.jsonl"),
                ("tmp/html-performance-stage90/contract",),
            ),
        )
        self.assertIn("target/release/examples/html_fidelity_probe", self.justfile)
        for case in cases:
            recipe, required, *arguments = case
            with self.subTest(recipe=recipe):
                dry_run = self.just_dry_run(
                    recipe,
                    *(arguments[0] if arguments else ()),
                )
                if recipe not in ("html-fidelity-probe-build", "html-performance-catalog-captures-owned"):
                    self.assertIn(
                        'html_root="$(python3 -B scripts/release/module_packages.py html-root)"',
                        dry_run,
                    )
                    self.assertIn('--manifest-path "$html_root/Cargo.toml"', dry_run)
                    self.assertIn('--target-dir "${CARGO_TARGET_DIR:-target}"', dry_run)
                for fragment in required:
                    self.assertIn(fragment, dry_run)
