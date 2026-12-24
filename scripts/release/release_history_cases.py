from __future__ import annotations

import subprocess
import sys

from release_case import (
    CANDIDATE_VERSION,
    REPOSITORY_ROOT,
    VERIFY_RELEASE_TARGET,
    REQUIRED_CANDIDATE_ANCESTORS,
    REJECTED_STALE_V0426_VALIDATION_SNAPSHOT,
    REJECTED_V0426_VALIDATION_SNAPSHOT,
    PUBLISHED_V0427_SNAPSHOT,
    PUBLISHED_V0426_SNAPSHOT,
    PUBLISHED_V0422_SNAPSHOT,
    PUBLISHED_V0422_RELEASE_BASE,
    PUBLISHED_V0422_RELEASE_MANIFEST,
    PUBLISHED_V0422_REQUIRED_PINS,
    isolated_git_environment,
    ReleaseCase,
)


class HistoryTests(ReleaseCase):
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

    def test_accepts_v0427_after_published_v0426(self) -> None:
        result = self.run_published_v0427("v0.4.26", PUBLISHED_V0427_SNAPSHOT)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_current_release_validation_snapshot_passes_release_content_contract(self) -> None:
        result = self.run_candidate(VERIFY_RELEASE_TARGET.RELEASE_VALIDATION_SNAPSHOT)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_retry_accepts_the_same_release_candidate(self) -> None:
        result = self.run_check(
            CANDIDATE_VERSION, CANDIDATE_VERSION, VERIFY_RELEASE_TARGET.RELEASE_VALIDATION_SNAPSHOT
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_allows_idempotent_retry_after_v0427(self) -> None:
        result = self.run_published_v0427("v0.4.27", PUBLISHED_V0427_SNAPSHOT)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_post_publication_changes_as_v0427(self) -> None:
        # 公開後の変更を含む開発中のHEADでは、初回と再実行のどちらも拒否する。
        self.assertEqual(self.source_git("merge-base", PUBLISHED_V0427_SNAPSHOT, "HEAD"),
                         PUBLISHED_V0427_SNAPSHOT)
        for latest in ("v0.4.26", "v0.4.27"):
            with self.subTest(latest=latest):
                result = self.run_published_v0427(latest, "HEAD")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("required release content manifest", result.stderr)

    def test_rejects_v0427_before_v0426_is_published(self) -> None:
        result = self.run_published_v0427("v0.4.24", PUBLISHED_V0427_SNAPSHOT)
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_skipped_target(self) -> None:
        result = self.run_check(CANDIDATE_VERSION, "v0.4.26")
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_old_target(self) -> None:
        result = self.run_check("v0.4.24", "v0.4.24")
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_published_v0426_as_a_fake_v0427_candidate(self) -> None:
        result = self.run_published_v0427("v0.4.26", PUBLISHED_V0426_SNAPSHOT)
        self.assertNotEqual(result.returncode, 0)

    def test_candidate_requires_changes_after_previous_release(self) -> None:
        result = self.run_candidate(PUBLISHED_V0427_SNAPSHOT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("required release candidate ancestor", result.stderr)

    def test_rejects_the_old_v0426_release_validation_snapshot(self) -> None:
        result = self.run_candidate(REJECTED_V0426_VALIDATION_SNAPSHOT)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("required release candidate ancestor", result.stderr)

    def test_rejects_stale_v0426_validation_snapshot_missing_later_pins(self) -> None:
        for snapshot in (
            REJECTED_STALE_V0426_VALIDATION_SNAPSHOT,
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
                result = self.run_candidate(snapshot)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("required release candidate ancestor", result.stderr)

    def test_rejects_head_missing_a_candidate_ancestor(self) -> None:
        for commit in REQUIRED_CANDIDATE_ANCESTORS:
            parent = self.source_git("rev-parse", f"{commit}^")
            result = self.run_candidate(parent)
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
