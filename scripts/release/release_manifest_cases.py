from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from release_case import (
    SCRIPT,
    REPOSITORY_ROOT,
    VERIFY_RELEASE_TARGET,
    REQUIRED_RELEASE_COMMITS,
    REQUIRED_CANDIDATE_ANCESTORS,
    PUBLISHED_V0427_SNAPSHOT,
    isolated_git_environment,
    ReleaseCase,
)


class ManifestTests(ReleaseCase):
    def test_rejects_reviewed_release_head_missing_the_required_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            repository = Path(temporary_directory)
            subprocess.run(
                ["git", "init", "-q"],
                cwd=repository,
                check=True,
                capture_output=True,
                text=True,
                env=isolated_git_environment(),
            )

            def git(*args: str) -> str:
                return subprocess.run(
                    ["git", *args],
                    cwd=repository,
                    check=True,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                ).stdout.strip()

            source_repository = self.source_git("rev-parse", "--show-toplevel")
            git(
                "fetch",
                "-q",
                source_repository,
                f"{PUBLISHED_V0427_SNAPSHOT}:refs/heads/release",
            )
            release_head = git("rev-parse", "refs/heads/release")
            accepted = self.run_check("v0.4.27", "v0.4.26", release_head, repository)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            git(
                "read-tree",
                f"{release_head}^{{tree}}",
            )
            altered_blob = subprocess.run(
                ["git", "hash-object", "-w", "--stdin"],
                cwd=repository,
                check=True,
                capture_output=True,
                input=b"intentionally altered release payload\n",
                env=isolated_git_environment(),
            ).stdout.decode("ascii").strip()
            git("update-index", "--cacheinfo", f"100644,{altered_blob},docs/release.md")
            altered_tree = git("write-tree")
            manifest_mismatch = git(
                "-c",
                "user.name=release-target-test",
                "-c",
                "user.email=release-target-test@example.invalid",
                "commit-tree",
                altered_tree,
                "-p",
                release_head,
                "-m",
                "release descendant with a mismatched manifest",
            )
            git("update-ref", "refs/heads/manifest-mismatch", manifest_mismatch)
            for required_commit in REQUIRED_CANDIDATE_ANCESTORS:
                self.assertEqual(
                    subprocess.run(
                        [
                            "git",
                            "merge-base",
                            "--is-ancestor",
                            required_commit,
                            manifest_mismatch,
                        ],
                        cwd=repository,
                        check=False,
                        capture_output=True,
                        text=True,
                        env=isolated_git_environment(),
                    ).returncode,
                    0,
                    required_commit,
                )

            result = self.run_check("v0.4.27", "v0.4.26", "manifest-mismatch", repository)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("required release content manifest", result.stderr)

    def test_printed_manifest_matches_the_checked_in_release_head(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--target-version",
                "v0.4.27",
                "--head-ref",
                "HEAD",
                "--print-release-manifest",
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=REPOSITORY_ROOT,
            env=isolated_git_environment(),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.strip(), VERIFY_RELEASE_TARGET.release_manifest_sha256("HEAD")
        )

    def test_manifest_rewriter_updates_a_single_digest_and_snapshot(self) -> None:
        digest = f'REQUIRED_RELEASE_MANIFEST_SHA256 = "{"0" * 64}"\n'
        snapshot = f'RELEASE_VALIDATION_SNAPSHOT = "{"0" * 40}"\n'
        source = f"before\n{digest}{snapshot}after\n"
        rewrite = VERIFY_RELEASE_TARGET.rewrite_required_release_manifest
        updated = rewrite(source, "f" * 64, "a" * 40)
        self.assertEqual(updated, source.replace("0" * 64, "f" * 64).replace("0" * 40, "a" * 40))
        with self.assertRaises(ValueError):
            rewrite(source + digest, "f" * 64, "a" * 40)
        with self.assertRaises(ValueError):
            rewrite(source + snapshot, "f" * 64, "a" * 40)
        with self.assertRaises(ValueError):
            rewrite(digest, "f" * 64, "a" * 40)
        with self.assertRaises(ValueError):
            rewrite(snapshot, "f" * 64, "a" * 40)
        with self.assertRaises(ValueError):
            rewrite(source, "F" * 64, "a" * 40)
        with self.assertRaises(ValueError):
            rewrite(source, "f" * 64, "A" * 40)

    def test_manifest_update_rejects_a_head_without_the_required_source_commit(self) -> None:
        parent = self.source_git("rev-parse", f"{REQUIRED_RELEASE_COMMITS[0]}^")
        self.assertEqual(
            self.source_git("merge-base", "--is-ancestor", REQUIRED_CANDIDATE_ANCESTORS[0], parent),
            "",
        )
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--target-version",
                "v0.4.27",
                "--head-ref",
                parent,
                "--update-release-manifest",
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=REPOSITORY_ROOT,
            env=isolated_git_environment(),
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("manifest update failed", result.stderr)

    def test_rejects_release_candidate_before_the_pr_default_base(self) -> None:
        parent = self.source_git("rev-parse", f"{REQUIRED_CANDIDATE_ANCESTORS[0]}^")
        result = self.run_check("v0.4.27", "v0.4.26", parent)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(REQUIRED_CANDIDATE_ANCESTORS[0], result.stderr)

    def test_rejects_head_missing_current_release_candidate_ancestor(self) -> None:
        required_commit = REQUIRED_RELEASE_COMMITS[0]
        parent = self.source_git("rev-parse", f"{required_commit}^")
        result = self.run_check("v0.4.27", "v0.4.26", parent)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(required_commit, result.stderr)
    def test_preflight_runs_the_release_target_gate_once_through_release_check(self) -> None:
        workflow = (SCRIPT.parents[2] / ".github/workflows/release-preflight.yml").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("- name: Release target check", workflow)
        start = workflow.index("- name: Release check")
        end = workflow.find("\n      - name:", start + 1)
        body = workflow[start:] if end == -1 else workflow[start:end]
        self.assertIn("if: github.event_name == 'workflow_dispatch'", body)
        self.assertIn("timeout-minutes: 100", body)
        self.assertIn("env:\n          GH_TOKEN: ${{ github.token }}", body)
        self.assertIn('run: just VERSION="${{ steps.version.outputs.version }}" release-check', body)
