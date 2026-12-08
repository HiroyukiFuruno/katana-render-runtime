#!/usr/bin/env python3
"""Regression tests for the consecutive KRR release target guard."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from importlib import util
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).with_name("verify-release-target.py")
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
MODULE_SPEC = util.spec_from_file_location("verify_release_target", SCRIPT)
assert MODULE_SPEC is not None and MODULE_SPEC.loader is not None
VERIFY_RELEASE_TARGET = util.module_from_spec(MODULE_SPEC)
sys.modules[MODULE_SPEC.name] = VERIFY_RELEASE_TARGET
MODULE_SPEC.loader.exec_module(VERIFY_RELEASE_TARGET)
REQUIRED_RELEASE_COMMITS = VERIFY_RELEASE_TARGET.REQUIRED_RELEASE_COMMITS
REQUIRED_CANDIDATE_ANCESTORS = (
    VERIFY_RELEASE_TARGET.REQUIRED_RELEASE_CANDIDATE_ANCESTORS
)
# Git履歴fixtureは祖先・version・内容契約を検証し、完全品質の証跡には使わない。
REJECTED_STALE_V0425_VALIDATION_SNAPSHOT = "536658729364519837b50b10e1fb2ad8139ced1e"
REJECTED_V0425_VALIDATION_SNAPSHOT = "db20e187c39e56589dadb2356da150bd3e820987"
PUBLISHED_V0423_SNAPSHOT = "8654789f69d24401b8ae67036db1cdb3e7f4294e"
PUBLISHED_V0425_SNAPSHOT = "23146392c72e320737b30f964e438f828f0ef203"
PUBLISHED_V0426_SNAPSHOT = "e48463b05508d2562193407d2147633b5e546f5c"
PUBLISHED_V0426_RELEASE_MANIFEST = "ecbfdf2f9f13a6e8347a2b576b7859f73163d934538eec16ae263b01b0c8b27c"
PUBLISHED_V0422_SNAPSHOT = "185d056de67282a4056729296e57c164a6a343d6"
PUBLISHED_V0422_RELEASE_BASE = "7f984d16400fe3e097a3380dd7641d78c5852352"
PUBLISHED_V0422_RELEASE_MANIFEST = "1ddeddc37c0735a7278755f26f8985aee9176fc978b437766d57be7d0e342d9e"
PUBLISHED_V0422_REQUIRED_PINS = (
    "1bc497bdfd3b8c4318e9ee1609d147b6925b43e5",
    "d0ab9c408e9b876f130dbd5a8f33051cc44b5242",
    "78ed1b87cc94bcdd158b42e7c00e69e882bbb094",
    "a8481e9c13ceb43d9e08388958c32f507f9ddb85",
    "f5ff74ecf7287375bc0e835e8db374766145a55b",
    "4d1ec0a03c6fd95a8ca9f4c1ad8a30d4ad84f76e",
)


def isolated_git_environment() -> dict[str, str]:
    """Keep test repositories independent from a caller's Git worktree."""
    return {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("GIT_")
    }


class VerifyReleaseTargetTests(unittest.TestCase):
    def run_check(
        self,
        target: str,
        latest: str,
        head_ref: str = "HEAD",
        cwd: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--target-version",
                target,
                "--latest-version",
                latest,
                "--head-ref",
                head_ref,
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=cwd,
            env=isolated_git_environment(),
        )

    def source_git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=REPOSITORY_ROOT,
            check=True,
            capture_output=True,
            text=True,
            env=isolated_git_environment(),
        ).stdout.strip()

    def historical_v0422_checker(self) -> str:
        return self.source_git(
            "show",
            f"{PUBLISHED_V0422_SNAPSHOT}:scripts/release/verify-release-target.py",
        )

    def run_historical_check(
        self,
        source: str,
        target: str,
        latest: str,
        head_ref: str = PUBLISHED_V0422_SNAPSHOT,
        cwd: Path = REPOSITORY_ROOT,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                "-c",
                source,
                "--target-version",
                target,
                "--latest-version",
                latest,
                "--head-ref",
                head_ref,
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=cwd,
            env=isolated_git_environment(),
        )

    def test_published_v0422_checker_fixture_preserves_historical_contract(self) -> None:
        source = self.historical_v0422_checker()
        self.assertIn('REQUIRED_TARGET_RELEASE = "v0.4.22"', source)
        self.assertIn(f'REQUIRED_RELEASE_BASE = "{PUBLISHED_V0422_RELEASE_BASE}"', source)
        self.assertIn(
            f'REQUIRED_RELEASE_MANIFEST_SHA256 = "{PUBLISHED_V0422_RELEASE_MANIFEST}"',
            source,
        )
        for commit in PUBLISHED_V0422_REQUIRED_PINS:
            self.assertIn(commit, source)

        accepted = self.run_historical_check(source, "v0.4.22", "v0.4.21")
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        retry = self.run_historical_check(source, "v0.4.22", "v0.4.22")
        self.assertEqual(retry.returncode, 0, retry.stderr)
        for target, latest in (
            ("v0.4.23", "v0.4.22"),
            ("v0.4.22", "v0.4.20"),
            ("v0.5.0", "v0.4.21"),
        ):
            rejected = self.run_historical_check(source, target, latest)
            self.assertNotEqual(rejected.returncode, 0, (target, latest))

        missing_pin_parent = self.source_git(
            "rev-parse", f"{PUBLISHED_V0422_REQUIRED_PINS[0]}^"
        )
        missing_pin = self.run_historical_check(
            source, "v0.4.22", "v0.4.21", missing_pin_parent
        )
        self.assertNotEqual(missing_pin.returncode, 0)

    def test_published_v0422_checker_fixture_prints_its_historical_manifest(self) -> None:
        source = self.historical_v0422_checker()
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                source,
                "--target-version",
                "v0.4.22",
                "--head-ref",
                PUBLISHED_V0422_SNAPSHOT,
                "--print-release-manifest",
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=REPOSITORY_ROOT,
            env=isolated_git_environment(),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), PUBLISHED_V0422_RELEASE_MANIFEST)

    def test_accepts_v0426_after_published_v0425(self) -> None:
        # Exercise the reviewed release candidate, not an unrelated current
        # development HEAD. The actual release recipe still checks its HEAD.
        result = self.run_check(
            "v0.4.26", "v0.4.25", VERIFY_RELEASE_TARGET.RELEASE_VALIDATION_SNAPSHOT
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_current_release_validation_snapshot_passes_release_content_contract(self) -> None:
        result = self.run_check(
            "v0.4.26", "v0.4.25", VERIFY_RELEASE_TARGET.RELEASE_VALIDATION_SNAPSHOT
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_allows_idempotent_retry_after_v0426(self) -> None:
        result = self.run_check(
            "v0.4.26", "v0.4.26", VERIFY_RELEASE_TARGET.RELEASE_VALIDATION_SNAPSHOT
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_published_v0426_snapshot_preserves_historical_manifest(self) -> None:
        source = self.source_git(
            "show",
            f"{PUBLISHED_V0426_SNAPSHOT}:scripts/release/verify-release-target.py",
        )
        self.assertIn(
            f'REQUIRED_RELEASE_MANIFEST_SHA256 = "{PUBLISHED_V0426_RELEASE_MANIFEST}"',
            source,
        )
        for latest in ("v0.4.25", "v0.4.26"):
            result = self.run_historical_check(
                source, "v0.4.26", latest, PUBLISHED_V0426_SNAPSHOT
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_snapshot_fixture_does_not_allow_changed_release_candidate(self) -> None:
        snapshot = VERIFY_RELEASE_TARGET.RELEASE_VALIDATION_SNAPSHOT
        accepted = self.run_check("v0.4.26", "v0.4.25", snapshot)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        # Isolated Git objects + read-only history alternate avoid copying the
        # entire repository. No refs or objects in the checkout are mutated.
        source_objects = Path(self.source_git(
            "rev-parse", "--path-format=absolute", "--git-common-dir"
        )) / "objects"
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)

            def git(*args: str, data: bytes | None = None) -> str:
                return subprocess.run(
                    ["git", *args],
                    cwd=repository,
                    check=True,
                    capture_output=True,
                    input=data,
                    env=isolated_git_environment(),
                ).stdout.decode("utf-8").strip()

            git("init", "--bare", "-q")
            (repository / "objects/info/alternates").write_text(
                str(source_objects) + "\n", encoding="utf-8"
            )
            git("read-tree", f"{snapshot}^{{tree}}")
            changed_blob = git("hash-object", "-w", "--stdin", data=b"# Changed README\n")
            git("update-index", "--cacheinfo", f"100644,{changed_blob},README.md")
            tree = git("write-tree")
            candidate = git(
                "-c", "user.name=Release Fixture",
                "-c", "user.email=fixture@example.invalid",
                "commit-tree", tree, "-p", snapshot, "-m", "changed release candidate",
            )
            git("update-ref", "refs/heads/candidate", candidate)
            result = self.run_check("v0.4.26", "v0.4.25", candidate, repository)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("required release content manifest", result.stderr)

    def test_rejects_v0426_before_v0425_is_published(self) -> None:
        result = self.run_check("v0.4.26", "v0.4.24")
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_skipped_target(self) -> None:
        result = self.run_check("v0.4.27", "v0.4.25")
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_old_target(self) -> None:
        result = self.run_check("v0.4.24", "v0.4.24")
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_published_v0425_as_a_fake_v0426_candidate(self) -> None:
        result = self.run_check(
            "v0.4.26", "v0.4.25", PUBLISHED_V0425_SNAPSHOT
        )
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_the_old_v0426_release_validation_snapshot(self) -> None:
        result = self.run_check(
            "v0.4.26", "v0.4.25", REJECTED_V0425_VALIDATION_SNAPSHOT
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("required release candidate ancestor", result.stderr)

    def test_rejects_stale_v0426_validation_snapshot_missing_later_pins(self) -> None:
        for snapshot in (
            REJECTED_STALE_V0425_VALIDATION_SNAPSHOT,
            "c5215a281321a00a8a9059c7e9fa36c10aa54c3d",
            "dfcc0fd51722c06fcb0cac8fe3b632d20ded3e02",
            "37290cca510ab77b4e109bbfe1575aefa4bfdabd",
            "4176c91217e17aba3122c7fa93b2788cc445f519",
            "ac91d63fc7d584ac4e5a72a6160555d2ea290b1c",
            "7f60e6a70d2e019d6ecbf702851a95332ff48bd6",
            "4a0e78abbcda2cdf65292382e5af8e45c973cc5d",
            "65a3e478885a28103fd7f1fba34101be7491fb9a",
            "947f25252c280803915a86532a0b521cc22ef182",
            "8c2ede677be4099c73220de014f727bc29f1ed95",
            "39c4f93486b04b10f5360c40360f03b803630119",
            "f331fe33bf5c780bbeb9581b454ee51143bd1d24",
            "2c800e5e15b79f0ce5ae83cd80589da7376756e0",
            "4f6e08b836a163f555732ea6c8e8265336fbe6fa",
            "02297d0ed83aac0dabb6a4353f10c5ad541d1d6d",
            "0a2dc426306fc0ee40a8f724634bda078340a9b9",
            "31c738a2e704938adc16d65ad1b840bbdc5f6213",
            "fab7a614e607b2e6d57b5c0ea8c650faf6730d44",
        ):
            with self.subTest(snapshot=snapshot):
                result = self.run_check("v0.4.26", "v0.4.25", snapshot)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("required release candidate ancestor", result.stderr)

    def test_rejects_head_missing_a_v0426_candidate_ancestor(self) -> None:
        for commit in REQUIRED_CANDIDATE_ANCESTORS:
            parent = self.source_git("rev-parse", f"{commit}^")
            result = self.run_check("v0.4.26", "v0.4.25", parent)
            self.assertNotEqual(result.returncode, 0, commit)

    def test_missing_required_commits_uses_git_reachability_and_preserves_order(self) -> None:
        self.assertEqual(
            VERIFY_RELEASE_TARGET.missing_required_commits("HEAD"), []
        )
        latest = REQUIRED_CANDIDATE_ANCESTORS[-1]
        parent = self.source_git("rev-parse", f"{latest}^")
        self.assertEqual(
            VERIFY_RELEASE_TARGET.missing_required_commits(parent), [latest]
        )
        first = REQUIRED_CANDIDATE_ANCESTORS[0]
        oldest_parent = self.source_git("rev-parse", f"{first}^")
        self.assertEqual(
            VERIFY_RELEASE_TARGET.missing_required_commits(oldest_parent, (latest, first)),
            [latest, first],
        )

    def test_missing_required_commits_fails_closed_for_invalid_refs(self) -> None:
        required = (REQUIRED_CANDIDATE_ANCESTORS[0],)
        self.assertEqual(
            VERIFY_RELEASE_TARGET.missing_required_commits("does-not-exist", required),
            list(required),
        )
        self.assertEqual(
            VERIFY_RELEASE_TARGET.missing_required_commits("--not", required),
            list(required),
        )
        self.assertEqual(
            VERIFY_RELEASE_TARGET.missing_required_commits("HEAD", ("0" * 40,)),
            ["0" * 40],
        )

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
                f"{VERIFY_RELEASE_TARGET.RELEASE_VALIDATION_SNAPSHOT}:refs/heads/release",
            )
            release_head = git("rev-parse", "refs/heads/release")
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

            result = self.run_check("v0.4.26", "v0.4.25", "manifest-mismatch", repository)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("required release content manifest", result.stderr)

    def test_printed_manifest_matches_the_checked_in_release_head(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--target-version",
                "v0.4.26",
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
                "v0.4.26",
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
        result = self.run_check("v0.4.26", "v0.4.25", parent)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(REQUIRED_CANDIDATE_ANCESTORS[0], result.stderr)

    def test_rejects_head_missing_current_release_candidate_ancestor(self) -> None:
        required_commit = REQUIRED_RELEASE_COMMITS[0]
        parent = self.source_git("rev-parse", f"{required_commit}^")
        result = self.run_check("v0.4.26", "v0.4.25", parent)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(required_commit, result.stderr)

    def test_rejects_equivalent_squash_candidate_missing_required_release_commits(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            repository = temporary_root / "candidate"
            fresh_origin = temporary_root / "fresh-origin.git"
            fresh_repository = temporary_root / "fresh-candidate"
            isolation_parent = temporary_root / "pre-push-parent.git"
            inherited_work_tree = temporary_root / "inherited-work-tree"

            repository.mkdir()
            subprocess.run(
                ["git", "init", "--bare", "-q", str(isolation_parent)],
                check=True,
                capture_output=True,
                text=True,
                env=isolated_git_environment(),
            )
            source_repository = Path(self.source_git("rev-parse", "--show-toplevel"))
            source_config_before = self.source_git("config", "--local", "--null", "--list")
            source_head_before = self.source_git("rev-parse", "HEAD")
            source_refs_before = self.source_git(
                "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"
            )
            parent_config_before = (isolation_parent / "config").read_bytes()
            parent_refs_before = subprocess.run(
                [
                    "git",
                    f"--git-dir={isolation_parent}",
                    "for-each-ref",
                    "--format=%(refname) %(objectname)",
                    "refs/heads",
                ],
                check=True,
                capture_output=True,
                text=True,
                env=isolated_git_environment(),
            ).stdout

            def git(*args: str) -> str:
                return subprocess.run(
                    ["git", *args],
                    cwd=repository,
                    check=True,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                ).stdout.strip()

            with patch.dict(
                os.environ,
                {
                    "GIT_DIR": str(isolation_parent),
                    "GIT_WORK_TREE": str(inherited_work_tree),
                    "GIT_COMMON_DIR": str(isolation_parent),
                    "GIT_INDEX_FILE": str(isolation_parent / "index"),
                    "GIT_OBJECT_DIRECTORY": str(isolation_parent / "objects"),
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(isolation_parent / "objects"),
                    "GIT_CONFIG_GLOBAL": str(isolation_parent / "config"),
                },
            ):
                git("init", "-q")
                git("config", "user.email", "release-test@example.invalid")
                git("config", "user.name", "Release Target Test")
                git(
                    "fetch",
                    "-q",
                    str(source_repository),
                    f"{source_head_before}:refs/heads/release",
                )
                squash = git(
                    "commit-tree",
                    # Model GitHub's squash merge: the candidate retains the
                    # reviewed default base but not the PR source commit.
                    "release^{tree}",
                    "-p",
                    REQUIRED_CANDIDATE_ANCESTORS[0],
                    "-m", "actual release tree as a squash",
                )
                git("branch", "-f", "candidate", squash)
                source_head = self.source_git("rev-parse", "HEAD")
                subprocess.run(
                    ["git", "init", "--bare", "-q", str(fresh_origin)],
                    check=True,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                )
                git("push", "-q", str(fresh_origin), "candidate:refs/heads/candidate")
                clone = subprocess.run(
                    [
                        "git",
                        "clone",
                        "-q",
                        "--no-local",
                        "--branch",
                        "candidate",
                        str(fresh_origin),
                        str(fresh_repository),
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                )
                self.assertEqual(clone.returncode, 0, clone.stderr)

                def fresh_git(*args: str) -> subprocess.CompletedProcess[str]:
                    return subprocess.run(
                        ["git", *args],
                        cwd=fresh_repository,
                        check=False,
                        capture_output=True,
                        text=True,
                        env=isolated_git_environment(),
                    )

                self.assertNotEqual(
                    fresh_git("cat-file", "-e", f"{source_head}^{{commit}}").returncode,
                    0,
                )
                self.assertNotEqual(
                    fresh_git(
                        "cat-file", "-e", f"{REQUIRED_RELEASE_COMMITS[0]}^{{commit}}"
                    ).returncode,
                    0,
                )

                rejected_squash = self.run_check(
                    "v0.4.26", "v0.4.25", "HEAD", fresh_repository
                )
                self.assertNotEqual(rejected_squash.returncode, 0)
                self.assertIn(REQUIRED_RELEASE_COMMITS[0], rejected_squash.stderr)

                invalid_squash = git(
                    "commit-tree",
                    "release^{tree}",
                    "-p",
                    f"{VERIFY_RELEASE_TARGET.REQUIRED_RELEASE_BASE}^",
                    "-m",
                    "release tree without the reviewed default base",
                )
                git("branch", "-f", "invalid", invalid_squash)
                rejected = self.run_check("v0.4.26", "v0.4.25", "invalid", repository)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertIn(REQUIRED_CANDIDATE_ANCESTORS[0], rejected.stderr)

                arbitrary_tree_with_required_base = git(
                    "commit-tree",
                    f"{VERIFY_RELEASE_TARGET.REQUIRED_RELEASE_BASE}^{{tree}}",
                    "-p",
                    "release",
                    "-m",
                    "arbitrary release tree with all required commits",
                )
                git("branch", "-f", "arbitrary-tree", arbitrary_tree_with_required_base)
                for required_commit in REQUIRED_CANDIDATE_ANCESTORS:
                    self.assertEqual(
                        subprocess.run(
                            [
                                "git",
                                "merge-base",
                                "--is-ancestor",
                                required_commit,
                                "arbitrary-tree",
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
                rejected_manifest = self.run_check(
                    "v0.4.26", "v0.4.25", "arbitrary-tree", repository
                )
                self.assertNotEqual(rejected_manifest.returncode, 0)
                self.assertIn("required release content manifest", rejected_manifest.stderr)

            self.assertEqual(
                self.source_git("config", "--local", "--null", "--list"),
                source_config_before,
            )
            self.assertEqual(self.source_git("rev-parse", "HEAD"), source_head_before)
            self.assertEqual(
                self.source_git(
                    "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"
                ),
                source_refs_before,
            )
            self.assertEqual((isolation_parent / "config").read_bytes(), parent_config_before)
            self.assertEqual(
                subprocess.run(
                    [
                        "git",
                        f"--git-dir={isolation_parent}",
                        "for-each-ref",
                        "--format=%(refname) %(objectname)",
                        "refs/heads",
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                ).stdout,
                parent_refs_before,
            )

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


if __name__ == "__main__":
    unittest.main()
