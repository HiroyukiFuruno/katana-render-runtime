from __future__ import annotations

from completed_release_cases_base import (
    BASE, HEAD, PR_HEAD, REPO, JsonObject,
    CompletedReleaseContextBase, array_at, gate, increment_integer, object_at, json_object,
)

class CompletedReleaseContextMutationTest(CompletedReleaseContextBase):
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
