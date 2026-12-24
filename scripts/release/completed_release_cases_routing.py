from __future__ import annotations

from ci_contract_workflow import expanded_ci, legacy_ci

from completed_release_cases_base import ReleaseCompletionRoutingBase
from pathlib import Path
import subprocess
import tempfile

class ReleaseCompletionRoutingTest(ReleaseCompletionRoutingBase):
    def test_public_release_is_merge_event_driven_and_merge_sha_bound(self) -> None:
        self.assertIn("  pull_request:\n    types: [closed]", self.release)
        self.assertNotIn("workflow_run", self.release)
        self.assertIn(
            "github.event.pull_request.head.repo.full_name == github.repository",
            self.release,
        )
        self.assertIn("--publication-target --head", self.release)
        self.assertIn("ref: ${{ needs.release-context.outputs.sha }}", self.release)

    def test_pr_preflight_is_same_ci_dependency_without_duplicate_context(self) -> None:
        self.assertIn(
            "    needs: [validation_scope, test, paired-performance]",
            self.ci,
        )
        self.assertIn("--acquire-current-producer", legacy_ci())
        self.assertNotIn("--acquire-current-producer", expanded_ci())
        self.assertIn("scripts/release/html_owner_proof.py", expanded_ci())
        self.assertIn("Release preflight checks", self.ci)
        self.assertNotIn("  pull_request:", self.preflight)
        self.assertNotIn("for attempt", self.preflight)
        self.assertIn(
            'run: just VERSION="${{ steps.version.outputs.version }}" release-check',
            self.preflight,
        )

    def test_public_manual_and_retry_never_accept_running_workflow(self) -> None:
        justfile = self.justfile
        for text in (justfile, self.release, self.preflight, self.retry):
            self.assertNotIn("--wait-for-ci", text)
            self.assertNotIn("--acquire-current-producer", text)
        self.assertNotIn("verify_completed_release_context.py", self.retry)
        self.assertNotIn("run_html_performance.py", self.retry)
        self.assertIn("Verify immutable release source", self.retry)

    def test_both_publication_routes_preserve_tag_package_publish_order(self) -> None:
        for workflow, tag, publish in (
            (self.release, "Create release tag", "Publish crates.io"),
            (self.retry, "Verify immutable release source", "Publish crates.io from release tag"),
        ):
            with self.subTest(publication=publish):
                self.assertLess(workflow.index(tag), workflow.index(publish))
                public = workflow.index("Publish complete GitHub Release")
                cleanup = workflow.index("Cleanup published release state")
                self.assertLess(workflow.index(publish), public)
                self.assertLess(public, cleanup)

    def test_retry_context_reads_pull_requests_with_explicit_permission(self) -> None:
        permissions = self.retry[
            self.retry.index("permissions:") : self.retry.index("\nenv:")
        ]
        self.assertNotIn("  actions: read\n", permissions)
        self.assertIn("  contents: write\n", permissions)
        self.assertIn("  pull-requests: read\n", permissions)

    def test_release_recipes_enforce_the_performance_gate_for_every_version(self) -> None:
        justfile = self.justfile
        for recipe in ("release-verify", "release-quality"):
            with self.subTest(recipe=recipe):
                self.assertRegex(
                    justfile,
                    rf"(?m)^{recipe}:[^\n]*[ \t]html-performance-publication-check(?:[ \t]|$)",
                )
        recipe_body = justfile.split("\nhtml-performance-publication-check:\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("bash scripts/release/html-performance-publication-mode.sh", recipe_body)
        self.assertIn('"$mode" == deferred-to-issue-106', recipe_body)
        self.assertIn("just html-performance-nonregression-check", recipe_body)

    def test_v026_performance_deferral_rejects_changed_render_inputs_and_other_versions(self) -> None:
        source = (self.root / "scripts/release/html-performance-publication-mode.sh").read_text()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args: str) -> str:
                return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()

            git("init", "-q")
            cargo = root / "Cargo.toml"
            cargo.write_text("original\n")
            git("add", "Cargo.toml")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")
            pinned = "faa330763b28dca0ca93816730490d420acdc88c"
            self.assertIn(pinned, source)
            script = root / "policy.sh"
            script.write_text(source.replace(pinned, git("rev-parse", "HEAD")))

            def mode(version: str) -> str:
                return subprocess.run(["bash", str(script), version], cwd=root, check=True,
                                      capture_output=True, text=True).stdout.strip()

            self.assertEqual(mode("v0.4.26"), "deferred-to-issue-106")
            self.assertEqual(mode("v0.4.27"), "required")
            cargo.write_text("changed\n")
            self.assertEqual(mode("v0.4.26"), "required")
            git("add", "Cargo.toml")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "change")
            self.assertEqual(mode("v0.4.26"), "required")

    def test_html_publication_source_has_a_strict_shared_version_boundary(self) -> None:
        script = self.root / "scripts/release/html-publication-source.sh"
        cases = {
            "legacy-performance": ("0.3.99", "v0.4.0", "v0.4.19", "v0.4.24", "0.4.25", "v0.4.26"),
            "html-package-owner": ("v0.4.27", "0.4.28", "v0.4.100", "0.5.0", "v1.0.0"),
        }
        for expected, versions in cases.items():
            for version in versions:
                with self.subTest(version=version):
                    result = subprocess.run(["bash", str(script), version], check=True,
                                            capture_output=True, text=True)
                    self.assertEqual(result.stdout.strip(), expected)
        for version in ("", "v0.4", "v0.4.030", "v0.4.27-beta", "v-1.4.0", "vv0.4.27"):
            with self.subTest(version=version):
                rejected = subprocess.run(["bash", str(script), version], capture_output=True, text=True)
                self.assertEqual(rejected.returncode, 2)
                self.assertEqual(rejected.stdout, "")
