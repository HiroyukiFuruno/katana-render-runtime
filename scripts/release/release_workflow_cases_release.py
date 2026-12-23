from __future__ import annotations

import re
from pathlib import Path
from just_source import read_justfile
from release_workflow_cases_base import ReleaseWorkflowContractBase


class ReleaseWorkflowReleaseTest(ReleaseWorkflowContractBase):
    def test_preflight_installs_bun_before_performance_evidence(self) -> None:
        self.assertIn(
            "uses: oven-sh/setup-bun@0c5077e51419868618aeaa5fe8019c62421857d6",
            self.preflight,
        )
        self.assertIn("bun-version: 1.4.5", self.preflight)
        self.assertIn("run: bun install --frozen-lockfile", self.preflight)
        self.assertLess(
            self.preflight.index("run: bun install --frozen-lockfile"),
            self.preflight.index("Acquire completed exact-source CI and paired performance evidence"),
        )

    def test_pinned_ci_install_actions_explicitly_name_tools(self) -> None:
        for name, workflow in (("CI", self.ci), ("preflight", self.preflight)):
            steps = re.split(r"(?m)^      - ", workflow)
            installations = [step for step in steps if "uses: taiki-e/install-action@" in step]
            self.assertTrue(installations, name)
            for step in installations:
                with self.subTest(workflow=name, step=step.splitlines()[0]):
                    self.assertRegex(step, r"(?m)^        with:\n          tool: [\w-]+(?:@[\w.-]+)?$")

    def test_post_merge_release_has_no_performance_or_actions_api_validation(self) -> None:
        for workflow in (self.release, self.retry):
            self.assertNotIn("run_html_performance.py", workflow)
            self.assertNotIn("html-performance-evidence-acquire", workflow)
            self.assertNotIn("actions/workflows", workflow)
        self.assertNotIn("verify_completed_release_context.py", self.retry)
        self.assertIn("--publication-target --head", self.release)

    def test_release_performance_jobs_install_pinned_uv_before_wrapper_recipes(self) -> None:
        for label, workflow in (("preflight", self.preflight),):
            with self.subTest(workflow=label):
                self.assertIn(
                    "uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951",
                    workflow,
                )
                self.assertIn('version: "0.14.0"', workflow)
                self.assertIn("just html-performance-evidence-acquire", workflow)

    def test_release_target_check_requires_dependency_freshness_before_tagging(
        self,
    ) -> None:
        justfile = read_justfile(Path(__file__).parents[2])
        freshness = justfile.index(
            "python3 scripts/release/verify_dependency_freshness.py"
        )
        target = justfile.index("python3 scripts/release/verify-release-target.py")
        self.assertLess(freshness, target)
        freshness_steps = (
            (
                self.preflight,
                "Release check",
                'run: just VERSION="${{ steps.version.outputs.version }}" release-check',
            ),
            (
                self.ci,
                "Release preflight checks",
                'run: just VERSION="${{ steps.release.outputs.version }}" release-preflight-check',
            ),
        )
        for workflow, name, command in freshness_steps:
            step = self.workflow_step(workflow, name)
            self.assertIn(command, step, name)
            self.assertIn("env:\n          GH_TOKEN: ${{ github.token }}", step, name)
        self.assertNotIn("- name: Release quality gate", self.preflight)
        self.assertNotIn("- name: Release-specific verification", self.preflight)

    def test_preflight_jobs_install_nextest_before_packaged_runtime_tests(self) -> None:
        integrated_preflight = self.ci.split("\n  preflight:\n", 1)[1]
        for workflow, verification, installation_condition in (
            (
                integrated_preflight,
                "Release preflight checks",
                ["        if: startsWith(github.head_ref, 'release/v')"],
            ),
            (
                self.preflight,
                "Release check",
                ["        if: github.event_name == 'workflow_dispatch' || startsWith(github.head_ref, 'release/v')"],
            ),
        ):
            with self.subTest(verification=verification):
                installation = self.workflow_step(workflow, "Install cargo-nextest")
                self.assertIn("tool: cargo-nextest@0.9.148", installation)
                self.assertEqual(
                    [line for line in installation.splitlines() if line.startswith("        if:")],
                    installation_condition,
                )
                self.assertLess(
                    workflow.index(installation),
                    workflow.index(f"      - name: {verification}\n"),
                )

    def test_release_preflight_uses_read_only_permissions_for_api_lookups(self) -> None:
        permissions = self.preflight[
            self.preflight.index("permissions:") : self.preflight.index("\nenv:")
        ]
        self.assertEqual(
            permissions,
            "permissions:\n  actions: read\n  contents: read\n  pull-requests: read\n",
        )

    def test_public_release_and_cleanup_follow_both_registry_publications(self) -> None:
        publish = self.release.index("- name: Publish crates.io")
        public = self.release.index("- name: Publish complete GitHub Release")
        cleanup = self.release.index("- name: Cleanup published release state")
        self.assertLess(publish, public)
        self.assertLess(public, cleanup)
        conditional = "if: github.event_name == 'pull_request' || inputs.publish_crates == true"
        publication, verification = self.release.split("\n  verify-installation:\n")
        self.assertEqual(publication.count(conditional), 3)
        self.assertEqual(verification.count(conditional), 1)
        self.assertLess(cleanup, len(publication))
        self.assertIn("while IFS= read -r package; do", self.publisher)
        self.assertIn(
            'publish_if_needed "${package}"\n  wait_for_crate "${package}"',
            self.publisher,
        )
        cleanup_step = self.workflow_step(
            self.release, "Cleanup published release state"
        )
        self.assertNotIn("--delete-remote", cleanup_step)

    def test_retry_rejoins_the_same_publication_completion_path(self) -> None:
        publish = self.retry.index("- name: Publish crates.io from release tag")
        public = self.retry.index("- name: Publish complete GitHub Release")
        cleanup = self.retry.index("- name: Cleanup published release state")
        self.assertLess(publish, public)
        self.assertLess(public, cleanup)
        self.assertIn("contents: write", self.retry)
        retry_publish = self.retry[public:cleanup]
        self.assertIn(
            'gh release edit "${TAG}" --repo "${GITHUB_REPOSITORY}" --draft=false --verify-tag',
            retry_publish,
        )
        self.assertNotIn("--latest", retry_publish)
        self.assertIn("python3 scripts/release/cleanup_release_state.py", self.retry)
        cleanup_step = self.workflow_step(self.retry, "Cleanup published release state")
        self.assertNotIn("--delete-remote", cleanup_step)

    def test_publication_checks_use_the_selected_checkout_before_publishing(self) -> None:
        normal = self.workflow_step(self.release, "Verify published renderer provenance and dependency graph")
        retry = self.workflow_step(self.retry, "Verify split renderer dependencies from the immutable tag")
        action = ".github/actions/release-modules"
        self.assertIn(f"uses: ./{action}\n        with:\n          source: .\n", normal)
        self.assertLess(self.release.index(normal), self.release.index("- name: Create release tag"))
        self.assertIn(f"uses: ./release-tools/{action}\n        with:\n          source: release-source\n", retry)
        self.assertIn("if: steps.immutable.outputs.modules == 'true'", retry)
        immutable = self.workflow_step(self.retry, "Verify immutable release source")
        self.assertIn("id: immutable", immutable)
        self.assertIn('dpkg --compare-versions "$version" lt 0.4.27', immutable)
        self.assertLess(self.retry.index(immutable), self.retry.index(retry))
        self.assertLess(self.retry.index(retry), self.retry.index("- name: Publish crates.io from release tag"))

    def test_publication_prepares_catalog_reader_before_checking_renderer_archives(self) -> None:
        path = Path(__file__).parents[2] / ".github/actions/release-modules/action.yml"
        steps = (path.read_text(encoding="utf-8")).split("\n    - name: ")
        self.assertEqual(len(steps), 4)
        _, setup, install, verify = steps
        self.assertIn("uses: oven-sh/setup-bun@0c5077e51419868618aeaa5fe8019c62421857d6", setup)
        self.assertIn("bun-version: 1.4.5", setup)
        for step in (install, verify):
            self.assertIn("working-directory: ${{ inputs.source }}", step)
        self.assertIn("run: bun install --frozen-lockfile", install)
        self.assertNotIn("GH_TOKEN:", install)
        self.assertIn("GH_TOKEN: ${{ github.token }}", verify)
        self.assertIn("python3 -B scripts/release/module_graph.py", verify)
        self.assertIn("python3 -B scripts/release/module_proof.py check", verify)
