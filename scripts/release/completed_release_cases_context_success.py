from __future__ import annotations

import copy
from completed_release_cases_base import (
    BASE, BASE_SHA, HEAD, PR_HEAD, REPO, TREE,
    CompletedReleaseContextBase, gate, object_at,
)

class CompletedReleaseContextEvidenceTest(CompletedReleaseContextBase):
    def test_success_emits_exact_merge_tree_branch_and_generation(self) -> None:
        self.assertEqual(
            self.verify(run_id=20, run_attempt=1, automatic=True),
            {
                "eligible": "true",
                "sha": HEAD,
                "tree": TREE,
                "version": "v0.4.24",
                "release_branch": "release/v0.4.24",
                "pull_request": "7",
                "run_id": "20",
                "run_attempt": "1",
            },
        )

    def test_publication_target_binds_exact_merged_version_without_actions_api(self) -> None:
        requested: list[str] = []

        def fetch(path: str) -> object:
            requested.append(path)
            return self.fetch(path)

        self.assertEqual(
            gate.verify_publication_target(fetch, REPO, HEAD, expected_pr=7),
            {
                "eligible": "true",
                "sha": HEAD,
                "tree": TREE,
                "version": "v0.4.24",
                "release_branch": "release/v0.4.24",
            },
        )
        self.assertTrue(requested)
        self.assertTrue(all("/actions/" not in path for path in requested))

    def test_publication_target_rejects_wrong_repository_pr_and_commit(self) -> None:
        object_at(self.pull, "head")["repo"] = {"full_name": "fork/repository"}
        with self.assertRaisesRegex(ValueError, "repository/base"):
            gate.verify_publication_target(self.fetch, REPO, HEAD)
        object_at(self.pull, "head")["repo"] = {"full_name": REPO}
        with self.assertRaisesRegex(ValueError, "release PR differs"):
            gate.verify_publication_target(self.fetch, REPO, HEAD, expected_pr=8)

        commit = self.response_object(f"{BASE}/git/commits/{HEAD}")
        commit["sha"] = PR_HEAD
        with self.assertRaisesRegex(ValueError, "merge commit/tree"):
            gate.verify_publication_target(self.fetch, REPO, HEAD)
        commit["sha"] = HEAD

    def test_verified_merged_pr_binding_returns_parent_identity_after_preflight(self) -> None:
        self.assertEqual(self.binding(), (7, BASE_SHA, PR_HEAD))

    def test_verified_merged_pr_binding_rejects_parent_tree_and_preflight_mismatches(self) -> None:
        commit = self.response_object(f"{BASE}/git/commits/{HEAD}")
        variants = (
            ("parent_count", "parents", [{"sha": BASE_SHA}]),
            ("parent_ref", "parents", [{"sha": "f" * 40}, {"sha": PR_HEAD}]),
            ("tree", "tree", {"sha": "f" * 40}),
        )
        for case, key, value in variants:
            with self.subTest(case=case):
                original = commit[key]
                commit[key] = value
                with self.assertRaises(ValueError):
                    self.binding()
                commit[key] = original
        preflight = self.preflight
        original = preflight["conclusion"]
        preflight["conclusion"] = "failure"
        with self.assertRaises(ValueError):
            self.binding()
        preflight["conclusion"] = original

    def test_nonrelease_master_is_skipped_only_automatically(self) -> None:
        self.responses[f"{BASE}/commits/{HEAD}/pulls?per_page=100&page=1"] = []
        self.assertEqual(self.verify(automatic=True), {"eligible": "false"})
        with self.assertRaisesRegex(ValueError, "one merged release"):
            self.verify()

    def test_unmerged_draft_and_foreign_release_pr_rejected(self) -> None:
        self.reject_mutations(
            self.pull,
            (
                ("state", "open"),
                ("merged", False),
                ("draft", True),
                ("merge_commit_sha", PR_HEAD),
            ),
        )
        object_at(self.pull, "head")["repo"] = {"full_name": "fork/repository"}
        with self.assertRaisesRegex(ValueError, "repository/base"):
            self.verify()

    def test_wrong_base_rejected(self) -> None:
        object_at(self.pull, "base")["ref"] = "develop"
        with self.assertRaisesRegex(ValueError, "repository/base"):
            self.verify()

    def test_duplicate_release_pr_rejected(self) -> None:
        self.response_items(f"{BASE}/commits/{HEAD}/pulls?per_page=100&page=1").append(
            copy.deepcopy(self.pull)
        )
        with self.assertRaisesRegex(ValueError, "one merged release"):
            self.verify()

    def test_pending_failed_foreign_wrong_workflow_or_nonmaster_ci_rejected(
        self,
    ) -> None:
        self.reject_mutations(
            self.merge_run,
            (
                ("status", "in_progress"),
                ("conclusion", "failure"),
                ("workflow_id", 99),
                ("path", ".github/workflows/other.yml"),
                ("event", "pull_request"),
                ("head_branch", "release/v0.4.24"),
                ("head_repository", {"full_name": "fork/repository"}),
            ),
        )

    def test_older_run_rerun_started_later_cannot_reuse_newer_run_success(self) -> None:
        newer_attempt = {
            **self.merge_run,
            "id": 18,
            "run_attempt": 2,
            "run_started_at": "2026-10-10T02:00:00Z",
            "status": "in_progress",
        }
        path = f"{BASE}/actions/workflows/test-and-build.yml/runs?head_sha={HEAD}&per_page=100&page=1"
        payload = self.response_object(path)
        self.response_array(path, "workflow_runs").append(newer_attempt)
        payload["total_count"] = 2
        with self.assertRaisesRegex(ValueError, "not completed"):
            self.verify()

    def test_stale_workflow_run_event_rejected(self) -> None:
        for run_id, attempt in ((19, 1), (20, 2)):
            with self.assertRaisesRegex(ValueError, "event is stale"):
                self.verify(run_id=run_id, run_attempt=attempt)

    def test_every_native_and_paired_job_must_succeed(self) -> None:
        for job in self.jobs:
            with self.subTest(job=job["name"]):
                job["conclusion"] = "skipped"
                with self.assertRaisesRegex(ValueError, "not completed successfully"):
                    self.verify()
                job["conclusion"] = "success"
                job["head_sha"] = PR_HEAD
                with self.assertRaisesRegex(ValueError, "foreign/duplicate"):
                    self.verify()
                job["head_sha"] = HEAD

    def test_missing_duplicate_and_incomplete_jobs_rejected(self) -> None:
        self.jobs.pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.verify()
        self.response_object(
            f"{BASE}/actions/runs/20/attempts/1/jobs?per_page=100&page=1"
        )["total_count"] = 3
        with self.assertRaisesRegex(ValueError, "required CI job"):
            self.verify()
