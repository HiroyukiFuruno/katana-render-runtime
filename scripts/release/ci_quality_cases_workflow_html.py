from __future__ import annotations

from just_source import read_justfile
from ci_quality_cases_evidence_base import PINNED_SETUP_UV_STEP
from ci_quality_cases_evidence_support import WorkflowContractBase


class HtmlPerformanceWorkflowTests(WorkflowContractBase):
    def test_html_performance_requires_fresh_all84_capture_manifest(self) -> None:
        workflow = (self.ROOT / ".github/workflows/test-and-build.yml").read_text(encoding="utf-8")
        justfile = read_justfile(self.ROOT)
        paired_performance = workflow[workflow.index("  paired-performance:\n") :]
        self.assertIn(PINNED_SETUP_UV_STEP, paired_performance)
        self.assertIn('version: "0.13.0"', paired_performance)
        capture_step = self.workflow_step(workflow, "Capture all 84 HTML catalog conditions")
        measure_step = self.workflow_step(workflow, "Measure all 84 catalog conditions against baseline")

        self.assertIn(
            'output_root="tmp/html-performance-stage90/${{ github.run_id }}-${{ github.run_attempt }}"',
            capture_step,
        )
        self.assertIn(
            'manifest="$output_root/captures/catalog-stage90-captures.json"', capture_step
        )
        self.assertIn("run_id", capture_step)
        self.assertIn("run_attempt", capture_step)
        self.assertIn("tmp/html-performance-stage90/", capture_step)
        self.assertIn('just html-performance-catalog-captures "$output_root"', capture_step)
        self.assertNotIn("catalog-stage90-diagnostic-captures", capture_step)
        self.assertGreater(
            capture_step.index("just html-performance-catalog-captures"),
            capture_step.index("output_root="),
        )
        self.assertGreater(
            capture_step.index('echo "manifest=$manifest"'),
            capture_step.index("just html-performance-catalog-captures"),
        )
        self.assertIn('just html-performance-evidence-produce "${{ steps.html84.outputs.manifest }}"', measure_step)
        self.assertLess(
            workflow.index("Initialize fixed capacity reference before interaction Cargo"),
            workflow.index("Verify real interaction state for measurement fixture"),
        )
        self.assertLess(
            workflow.index("Verify real interaction state for measurement fixture"),
            workflow.index("Capture all 84 HTML catalog conditions"),
        )
        self.assertLess(
            workflow.index("Capture all 84 HTML catalog conditions"),
            workflow.index("Measure all 84 catalog conditions against baseline"),
        )
        recipe_header = next(
            line for line in justfile.splitlines()
            if line.startswith("html-performance-catalog-captures ")
        )
        self.assertEqual(
            recipe_header,
            "html-performance-catalog-captures output_root prior_observation='' prior_finalized='' "
            "chrome_executable='' chrome_sha256='' font_observer='false' diagnostic_conditions='':",
        )
        self.assertIn('capture_args+=("$prior_observation" "$prior_finalized")', justfile)
        self.assertIn("catalog-stage90-plan", justfile)
        self.assertIn("--require-capacity --print-json", justfile)
        self.assertIn(
            'HTML84_CARGO := if RTK == "" { "cargo" } else { RTK + " proxy cargo" }',
            justfile,
        )
        self.assertIn("python3 scripts/build/cargo_capacity_guard.py --root", justfile)
        guarded_build = (
            '--state {{quote(REPO_ROOT + "/tmp/.cargo-capacity-guard-v2.json")}} -- '
            '{{HTML84_CARGO}} test --release -p katana-render-runtime --lib --no-run'
        )
        self.assertIn(guarded_build, justfile)
        self.assertNotIn(
            "{{CARGO}} test -p katana-render-runtime --lib --no-run", justfile
        )
        self.assertIn("--no-run --locked --message-format=json", justfile)
        self.assertIn("catalog-stage90-capture", justfile)
        self.assertIn("refusing symlinked HTML stage90 output parent", justfile)
        self.assertIn("refusing existing HTML stage90 output root", justfile)
        performance_recipe_header = next(
            line for line in justfile.splitlines()
            if line.startswith("html-performance-evidence-produce ")
        )
        self.assertEqual(
            performance_recipe_header,
            "html-performance-evidence-produce catalog_manifest max_conditions='' "
            "condition_id='' resume_batch='' capture_launch_env='':",
        )
        self.assertIn('batch_args+=(--capture-launch-environment "$capture_launch_env")', justfile)
        self.assertIn('--catalog-plan "$manifest"', justfile)
        self.assertNotIn("html-performance-evidence-produce:\n", justfile)
