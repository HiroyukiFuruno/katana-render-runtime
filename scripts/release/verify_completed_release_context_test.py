"""公開context境界を実APIのJSON構造に合わせて検証する単体テスト。"""

import copy
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import tomllib
from typing import cast
import unittest

JsonObject = dict[str, object]


def json_object(value: object) -> JsonObject:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise TypeError("fixture value is not a JSON object")
    return value


def object_at(parent: JsonObject, key: str) -> JsonObject:
    return json_object(parent[key])


def array_at(parent: JsonObject, key: str) -> list[object]:
    value = parent[key]
    if not isinstance(value, list):
        raise TypeError("fixture value is not a JSON array")
    return value


def increment_integer(parent: JsonObject, key: str, amount: int = 1) -> None:
    value = parent[key]
    if type(value) is not int:
        raise TypeError("fixture value is not an integer")
    parent[key] = value + amount


spec = importlib.util.spec_from_file_location(
    "release_context", Path(__file__).with_name("verify_completed_release_context.py")
)
if spec is None or spec.loader is None:
    raise ImportError("release-context module spec is unavailable")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
REPO = "Owner/repository"
HEAD = "a" * 40
PR_HEAD = "b" * 40
TREE = "c" * 40
BASE_SHA = "e" * 40
PR_HEAD_TREE = TREE
BASE = "repos/" + REPO


class CompletedReleaseContextTest(unittest.TestCase):
    merge_run: JsonObject
    pull: JsonObject
    preflight: JsonObject
    jobs: list[JsonObject]
    responses: dict[str, object]

    def setUp(self) -> None:
        repo = {"full_name": REPO}
        self.merge_run = {
            "run_started_at": "2026-10-10T01:00:00Z",
            "id": 20,
            "run_attempt": 1,
            "workflow_id": 2,
            "path": gate.CI_PATH,
            "head_sha": HEAD,
            "head_branch": "master",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
            "repository": repo,
            "head_repository": repo,
        }
        self.pull = {
            "number": 7,
            "state": "closed",
            "merged": True,
            "merged_at": "2026-10-10T01:00:00Z",
            "draft": False,
            "merge_commit_sha": HEAD,
            "head": {"ref": "release/v0.4.24", "sha": PR_HEAD, "repo": repo},
            "base": {"ref": "master", "sha": BASE_SHA, "repo": repo},
        }
        self.preflight = {
            "workflow_id": 2,
            "head_sha": "d" * 40,
            "head_branch": "release/v0.4.24",
            "event": "pull_request",
            "id": 19,
            "run_attempt": 1,
            "run_started_at": "2026-10-10T00:00:00Z",
            "path": gate.CI_PATH,
            "repository": repo,
            "head_repository": repo,
            "status": "completed",
            "conclusion": "success",
            "pull_requests": [{"number": 7, "head": {"sha": PR_HEAD}}],
        }
        self.jobs = [
            {
                "name": name,
                "run_id": 20,
                "head_sha": HEAD,
                "status": "completed",
                "conclusion": "success",
            }
            for name in (*gate.NATIVE_JOBS, gate.PAIRED_JOB)
        ]
        self.responses = {
            f"{BASE}/actions/workflows/test-and-build.yml": {
                "id": 2,
                "path": gate.CI_PATH,
                "state": "active",
            },
            f"{BASE}/actions/workflows/test-and-build.yml/runs?head_sha={HEAD}&per_page=100&page=1": {
                "total_count": 1,
                "workflow_runs": [self.merge_run],
            },
            f"{BASE}/commits/{HEAD}/pulls?per_page=100&page=1": [self.pull],
            f"{BASE}/pulls/7": self.pull,
            f"{BASE}/actions/runs/20/attempts/1/jobs?per_page=100&page=1": {
                "total_count": 4,
                "jobs": self.jobs,
            },
            f"{BASE}/actions/workflows/test-and-build.yml/runs?event=pull_request&branch=release/v0.4.24&per_page=100&page=1": {
                "total_count": 1,
                "workflow_runs": [self.preflight],
            },
            f"{BASE}/actions/runs/19/attempts/1/jobs?per_page=100&page=1": {
                "total_count": 1,
                "jobs": [
                    {
                        "name": "preflight",
                        "run_id": 19,
                        "head_sha": "d" * 40,
                        "status": "completed",
                        "conclusion": "success",
                    }
                ],
            },
            f"{BASE}/git/commits/{HEAD}": {
                "sha": HEAD,
                "tree": {"sha": TREE},
                "parents": [{"sha": BASE_SHA}, {"sha": PR_HEAD}],
            },
            f"{BASE}/git/commits/{PR_HEAD}": {"sha": PR_HEAD, "tree": {"sha": PR_HEAD_TREE}},
            f"{BASE}/actions/runs/20": self.merge_run,
            f"{BASE}/actions/runs/19": self.preflight,
        }

    def fetch(self, path: str) -> object:
        return copy.deepcopy(self.responses[path])

    def response_object(self, path: str) -> JsonObject:
        return json_object(self.responses[path])

    def response_array(self, path: str, key: str) -> list[object]:
        return array_at(self.response_object(path), key)

    def response_items(self, path: str) -> list[object]:
        value = self.responses[path]
        if not isinstance(value, list):
            raise TypeError("fixture value is not a JSON array")
        return value

    def reject_mutations(
        self, payload: JsonObject, variants: tuple[tuple[str, object], ...]
    ) -> None:
        for key, value in variants:
            with self.subTest(key=key):
                original = payload[key]
                payload[key] = value
                with self.assertRaises(ValueError):
                    self.verify()
                payload[key] = original

    def verify(
        self,
        run_id: int | None = None,
        run_attempt: int | None = None,
        automatic: bool = False,
    ) -> dict[str, object]:
        return json_object(
            gate.verify(self.fetch, REPO, HEAD, run_id, run_attempt, automatic)
        )

    def binding(self) -> tuple[int, str, str]:
        return cast(tuple[int, str, str], gate.verified_merged_pr_binding(self.fetch, REPO, HEAD))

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

    def test_preflight_must_be_latest_exact_pr_head_success(self) -> None:
        self.reject_mutations(
            self.preflight,
            (
                ("status", "queued"),
                ("conclusion", "failure"),
                ("head_repository", {"full_name": "fork/repository"}),
            ),
        )
        pull_request = json_object(array_at(self.preflight, "pull_requests")[0])
        object_at(pull_request, "head")["sha"] = HEAD
        with self.assertRaisesRegex(ValueError, "exact-PR preflight"):
            self.verify()

    def test_skipped_required_preflight_job_rejected(self) -> None:
        job_payload = self.response_object(
            f"{BASE}/actions/runs/19/attempts/1/jobs?per_page=100&page=1"
        )
        json_object(array_at(job_payload, "jobs")[0])["conclusion"] = "skipped"
        with self.assertRaisesRegex(ValueError, "preflight is not completed"):
            self.verify()

    def test_mutating_ci_or_preflight_generation_and_pr_rejected(self) -> None:
        for path in (
            f"{BASE}/actions/runs/20",
            f"{BASE}/actions/runs/19",
            f"{BASE}/pulls/7",
        ):
            with self.subTest(path=path):
                count = 0

                def changed_fetch(requested: str, request_path: str = path) -> object:
                    nonlocal count
                    value = self.fetch(requested)
                    if requested == request_path:
                        count += 1
                        if "/pulls/" not in request_path or count > 1:
                            json_object(value)["changed"] = True
                    return value

                with self.assertRaisesRegex(ValueError, "changed"):
                    gate.verify(changed_fetch, REPO, HEAD)

    def test_same_second_preflight_pending_rerun_is_ambiguous(self) -> None:
        path = f"{BASE}/actions/workflows/test-and-build.yml/runs?event=pull_request&branch=release/v0.4.24&per_page=100&page=1"
        payload = self.response_object(path)
        self.response_array(path, "workflow_runs").append(
            {
                **self.preflight,
                "id": 18,
                "run_attempt": 2,
                "status": "in_progress",
                "conclusion": None,
            }
        )
        payload["total_count"] = 2
        with self.assertRaisesRegex(ValueError, "ambiguous latest exact-PR preflight"):
            self.verify()

    def test_same_second_merge_pending_rerun_is_ambiguous(self) -> None:
        path = f"{BASE}/actions/workflows/test-and-build.yml/runs?head_sha={HEAD}&per_page=100&page=1"
        payload = self.response_object(path)
        self.response_array(path, "workflow_runs").append(
            {
                **self.merge_run,
                "id": 18,
                "run_attempt": 2,
                "status": "in_progress",
                "conclusion": None,
            }
        )
        payload["total_count"] = 2
        with self.assertRaisesRegex(ValueError, "ambiguous latest exact-source CI"):
            self.verify()

    def test_missing_malformed_calendar_timestamp_rejected_for_both_lanes(self) -> None:
        for row in (self.merge_run, self.preflight):
            for timestamp in (None, "invalid", "2026-99-10T00:00:00Z"):
                with self.subTest(lane=row["id"], timestamp=timestamp):
                    previous = row["run_started_at"]
                    row["run_started_at"] = timestamp
                    with self.assertRaisesRegex(ValueError, "generation start time"):
                        self.verify()
                    row["run_started_at"] = previous

    def test_fresh_lists_reject_new_ci_or_preflight_generations_during_verification(
        self,
    ) -> None:
        merge_path = f"{BASE}/actions/workflows/test-and-build.yml/runs?head_sha={HEAD}&per_page=100&page=1"
        preflight_path = f"{BASE}/actions/workflows/test-and-build.yml/runs?event=pull_request&branch=release/v0.4.24&per_page=100&page=1"
        for path, original in (
            (merge_path, self.merge_run),
            (preflight_path, self.preflight),
        ):
            for mode in ("new_pending", "new_success", "same_id_new_attempt"):
                with self.subTest(lane=original["id"], mode=mode):
                    tree_read = False
                    list_reads = 0

                    def racing_fetch(
                        requested: str,
                        request_path: str = path,
                        original_row: JsonObject = original,
                        selected_mode: str = mode,
                    ) -> object:
                        nonlocal tree_read, list_reads
                        value = self.fetch(requested)
                        if requested == f"{BASE}/git/commits/{HEAD}":
                            tree_read = True
                        if requested == request_path:
                            list_reads += 1
                            if tree_read:
                                new = {
                                    **original_row,
                                    "run_started_at": "2026-10-10T02:00:00Z",
                                }
                                if selected_mode == "same_id_new_attempt":
                                    increment_integer(new, "run_attempt")
                                    json_object(value)["workflow_runs"] = [new]
                                else:
                                    increment_integer(new, "id", 2)
                                    if selected_mode == "new_pending":
                                        new.update(
                                            status="in_progress", conclusion=None
                                        )
                                    response_payload = json_object(value)
                                    array_at(response_payload, "workflow_runs").append(
                                        new
                                    )
                                    increment_integer(response_payload, "total_count")
                        return value

                    with self.assertRaises(ValueError):
                        gate.verify(racing_fetch, REPO, HEAD)
                    self.assertTrue(tree_read)
                    self.assertEqual(list_reads, 2)

    def test_malformed_committed_tree_rejected(self) -> None:
        commit = self.response_object(f"{BASE}/git/commits/{HEAD}")
        object_at(commit, "tree")["sha"] = "invalid"
        with self.assertRaisesRegex(ValueError, "commit/tree"):
            self.verify()

    def test_publication_receipt_binds_exact_acquired_generation(self) -> None:
        context = self.verify()
        receipt = {"repository": REPO, "head": HEAD, "runId": 20, "runAttempt": 1}
        gate.bind_acquisition(context, receipt, REPO)
        for key, value in (
            ("repository", "fork/repository"),
            ("head", PR_HEAD),
            ("runId", 21),
            ("runAttempt", 2),
        ):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, "acquired evidence generation"):
                    gate.bind_acquisition(context, {**receipt, key: value}, REPO)
        with self.assertRaisesRegex(ValueError, "nonrelease"):
            gate.bind_acquisition({"eligible": "false"}, receipt, REPO)

    def test_local_committed_tree_and_version_are_bound(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = (Path(__file__).parents[2] / "Cargo.toml").read_bytes()
            version = tomllib.loads(manifest.decode())["workspace"]["package"]["version"]
            self.assertIsInstance(version, str)
            release = "v" + version
            different_release = "v" + version + "0"
            (root / "Cargo.toml").write_bytes(manifest)

            def git(*args: str) -> str:
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q", "-b", "master")
            git("add", ".")
            git(
                "-c",
                "user.name=Unit",
                "-c",
                "user.email=unit@example.invalid",
                "commit",
                "-qm",
                "fixture",
            )
            git("update-ref", "refs/remotes/origin/master", "HEAD")
            context = {
                "eligible": "true",
                "sha": git("rev-parse", "HEAD"),
                "tree": git("rev-parse", "HEAD^{tree}"),
                "version": release,
            }
            gate.bind_tree(root, context, version)
            gate.bind_tree(root, context, release)
            with self.assertRaisesRegex(ValueError, "requested"):
                gate.bind_tree(root, context, different_release)
            with self.assertRaisesRegex(ValueError, "local tree"):
                gate.bind_tree(root, {**context, "tree": TREE})
            with self.assertRaisesRegex(ValueError, "Cargo version"):
                gate.bind_tree(root, {**context, "version": different_release})


class ReleaseCompletionRoutingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).parents[2]
        self.ci = (self.root / ".github/workflows/test-and-build.yml").read_text()
        self.release = (self.root / ".github/workflows/release.yml").read_text()
        self.preflight = (
            self.root / ".github/workflows/release-preflight.yml"
        ).read_text()
        self.retry = (
            self.root / ".github/workflows/release-publish-retry.yml"
        ).read_text()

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
        self.assertIn("--acquire-current-producer", self.ci)
        self.assertIn("Release preflight checks", self.ci)
        self.assertNotIn("  pull_request:", self.preflight)
        self.assertNotIn("for attempt", self.preflight)
        self.assertIn(
            'run: just VERSION="${{ steps.version.outputs.version }}" release-check',
            self.preflight,
        )

    def test_public_manual_and_retry_never_accept_running_workflow(self) -> None:
        justfile = (self.root / "Justfile").read_text()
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
        justfile = (self.root / "Justfile").read_text()
        for recipe in ("release-verify", "release-quality"):
            with self.subTest(recipe=recipe):
                self.assertRegex(
                    justfile,
                    rf"(?m)^{recipe}:[^\n]*[ \t]html-performance-publication-check(?:[ \t]|$)",
                )
        recipe_body = justfile.split("\nhtml-performance-publication-check:\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("bash scripts/release/html-performance-publication-mode.sh", recipe_body)
        self.assertIn('if [[ "$mode" == deferred-to-issue-106 ]]', recipe_body)
        self.assertIn("else just html-performance-nonregression-check; fi", recipe_body)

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


if __name__ == "__main__":
    unittest.main()
