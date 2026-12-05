from __future__ import annotations

import json
import hashlib
import os
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import full_check_admission as admission
from local_review_state import ReviewError


HEAD = "a" * 40
DIGEST = "b" * 64


def accepted_receipt_flags(*, requires_clean: bool = True) -> dict[str, object]:
    return {
        "receipt_present": True,
        "receipt_valid": True,
        "worktree_clean": requires_clean,
        "input_digest_matches": True,
        "pipeline_passed": True,
        "receipt_head_matches_checkout": True,
        "worktree_state_matches": True,
        "requires_clean": requires_clean,
        "clean_requirement_satisfied": True,
    }


class FullCheckAdmissionTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.receipt = self.root / "tmp" / "full-check-admission" / "receipt.json"

    def record(self, returncode: int = 0) -> None:
        with (
            mock.patch.object(admission, "receipt_path", return_value=self.receipt),
            mock.patch.object(
                admission,
                "preflight_snapshot",
                return_value={"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True},
            ),
        ):
            admission.record_preflight(
                self.root,
                before={"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True},
                after={"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True},
                stdout="static contract",
                returncode=returncode,
                requires_clean=True,
            )

    def verify(self, digest: str = DIGEST) -> dict[str, object]:
        with (
            mock.patch.object(admission, "receipt_path", return_value=self.receipt),
            mock.patch.object(admission, "input_digest", return_value=digest),
            mock.patch.object(admission, "git_head", return_value=HEAD),
            mock.patch.object(admission, "worktree_clean", return_value=True),
        ):
            return dict(admission.verify_receipt(self.root))

    def test_receipt_binds_existing_harness_result_to_current_source(self) -> None:
        self.record()
        flags = self.verify()
        self.assertTrue(admission.receipt_accepted(flags))
        payload = json.loads(self.receipt.read_text(encoding="utf-8"))
        self.assertEqual(payload["pipeline"]["command"], list(admission.PREFLIGHT_COMMAND))
        self.assertEqual(payload["actual_head_sha"], HEAD)

    def test_changed_input_or_failed_harness_cannot_admit_full_check(self) -> None:
        self.record()
        self.assertFalse(admission.receipt_accepted(self.verify("c" * 64)))
        self.record(returncode=7)
        self.assertFalse(admission.receipt_accepted(self.verify()))

    def test_missing_invalid_or_old_head_receipt_cannot_admit_full_check(self) -> None:
        self.assertFalse(admission.receipt_accepted(self.verify()))
        self.receipt.parent.mkdir(parents=True)
        self.receipt.write_text("not-json", encoding="utf-8")
        self.assertFalse(admission.receipt_accepted(self.verify()))
        self.record()
        payload = json.loads(self.receipt.read_text(encoding="utf-8"))
        payload["actual_head_sha"] = "c" * 40
        self.receipt.write_text(json.dumps(payload), encoding="utf-8")
        self.assertFalse(admission.receipt_accepted(self.verify()))

    def test_changed_process_snapshot_or_dirty_worktree_cannot_admit_full_check(self) -> None:
        with mock.patch.object(
            admission,
            "preflight_snapshot",
            return_value={"actual_head_sha": HEAD, "input_digest": "c" * 64, "worktree_clean": True},
        ):
            with self.assertRaisesRegex(ReviewError, "実行中に変化"):
                admission.record_preflight(
                    self.root,
                    before={"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True},
                    after={"actual_head_sha": HEAD, "input_digest": "c" * 64, "worktree_clean": True},
                    stdout="static contract",
                    returncode=0,
                    requires_clean=True,
                )
        self.record()
        with (
            mock.patch.object(admission, "receipt_path", return_value=self.receipt),
            mock.patch.object(admission, "input_digest", return_value=DIGEST),
            mock.patch.object(admission, "git_head", return_value=HEAD),
            mock.patch.object(admission, "worktree_clean", return_value=False),
        ):
            self.assertFalse(admission.receipt_accepted(admission.verify_receipt(self.root)))

    def test_dirty_local_receipt_is_bound_without_becoming_ci_admission(self) -> None:
        dirty = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": False}
        with (
            mock.patch.object(admission, "receipt_path", return_value=self.receipt),
            mock.patch.object(admission, "preflight_snapshot", return_value=dirty),
        ):
            admission.record_preflight(
                self.root,
                before=dirty,
                after=dirty,
                stdout="static contract",
                returncode=0,
                requires_clean=False,
            )
            flags = admission.verify_receipt(self.root, dirty)
        self.assertTrue(admission.receipt_accepted(flags))
        self.assertFalse(admission.ci_receipt_accepted(flags))

    def test_failed_preflight_preserves_its_exit_code(self) -> None:
        before = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True}
        result = subprocess.CompletedProcess(admission.PREFLIGHT_COMMAND, 37, stdout="", stderr="")
        with (
            mock.patch.object(admission, "preflight_snapshot", return_value=before),
            mock.patch.object(subprocess, "run", return_value=result),
            mock.patch.object(admission, "record_preflight") as record,
            mock.patch.object(admission, "verify_receipt") as verify,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(admission.run_preflight(self.root, requires_clean=True).returncode, 37)
        record.assert_called_once_with(
            self.root,
            before=before,
            after=before,
            stdout="",
            returncode=37,
            requires_clean=True,
        )
        verify.assert_not_called()

    def test_failed_preflight_preserves_its_exit_code_when_source_changed(self) -> None:
        before = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True}
        after = {"actual_head_sha": HEAD, "input_digest": "c" * 64, "worktree_clean": True}
        result = subprocess.CompletedProcess(admission.PREFLIGHT_COMMAND, 37, stdout="", stderr="")
        stderr = io.StringIO()
        with (
            mock.patch.object(admission, "preflight_snapshot", side_effect=[before, after]),
            mock.patch.object(subprocess, "run", return_value=result),
            mock.patch.object(admission, "receipt_path", return_value=self.receipt),
            redirect_stdout(io.StringIO()),
            redirect_stderr(stderr),
        ):
            self.assertEqual(admission.run_preflight(self.root, requires_clean=True).returncode, 37)
        self.assertIn("証跡を拒否", stderr.getvalue())
        self.assertIn("exit=37", stderr.getvalue())
        self.assertFalse(self.receipt.exists())

    def test_ci_preflight_runs_one_harness_and_records_before_after_snapshot(self) -> None:
        before = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True}
        accepted = accepted_receipt_flags()
        result = subprocess.CompletedProcess(admission.PREFLIGHT_COMMAND, 0, stdout="contract", stderr="")
        with (
            mock.patch.object(admission, "preflight_snapshot", return_value=before),
            mock.patch.object(subprocess, "run", return_value=result) as run,
            mock.patch.object(admission, "record_preflight") as record,
            mock.patch.object(admission, "verify_receipt", return_value=accepted),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(admission.run_preflight(self.root, requires_clean=True).returncode, 0)
        run.assert_called_once_with(
            admission.PREFLIGHT_COMMAND,
            check=False,
            shell=False,
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        record.assert_called_once_with(
            self.root,
            before=before,
            after=before,
            stdout="contract",
            returncode=0,
            requires_clean=True,
        )

    def test_ci_preflight_rejects_missing_receipt_flag_before_reuse(self) -> None:
        before = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True}
        result = subprocess.CompletedProcess(admission.PREFLIGHT_COMMAND, 0, stdout="", stderr="")
        with (
            mock.patch.object(admission, "preflight_snapshot", return_value=before),
            mock.patch.object(subprocess, "run", return_value=result),
            mock.patch.object(admission, "record_preflight") as record,
            mock.patch.object(admission, "verify_receipt", return_value={"receipt_present": False}),
            redirect_stdout(io.StringIO()),
        ):
            with self.assertRaisesRegex(ReviewError, "証跡"):
                admission.run_preflight(self.root, requires_clean=True)
        record.assert_called_once_with(
            self.root,
            before=before,
            after=before,
            stdout="",
            returncode=0,
            requires_clean=True,
        )

    def test_ci_cli_runs_preflight_before_source_static_and_requires_both_for_admission(self) -> None:
        current = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True}
        preflight = subprocess.CompletedProcess(admission.PREFLIGHT_COMMAND, 0, stdout="ok", stderr="")
        static: subprocess.CompletedProcess[bytes] = subprocess.CompletedProcess(
            admission.SOURCE_STATIC_COMMAND, 0,
        )
        with (
            mock.patch.object(Path, "cwd", return_value=self.root),
            mock.patch.object(admission, "receipt_path", return_value=self.receipt),
            mock.patch.object(admission, "preflight_snapshot", return_value=current),
            mock.patch.object(subprocess, "run", side_effect=[preflight, static]) as run,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(admission.main(["--run-preflight"]), 0)
            self.assertEqual(admission.main(["--verify-ci-admission"]), 1)
            self.assertEqual(admission.main(["--run-source-static"]), 0)
            self.assertEqual(admission.main(["--verify-ci-admission"]), 0)
        self.assertEqual([call.args[0] for call in run.call_args_list], [
            admission.PREFLIGHT_COMMAND, admission.SOURCE_STATIC_COMMAND,
        ])

    def test_ci_source_static_runs_once_and_records_same_source_result(self) -> None:
        before = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True}
        result: subprocess.CompletedProcess[bytes] = subprocess.CompletedProcess(
            admission.SOURCE_STATIC_COMMAND, 0
        )
        with (
            mock.patch.object(admission, "preflight_snapshot", return_value=before),
            mock.patch.object(subprocess, "run", return_value=result) as run,
            mock.patch.object(admission, "record_source_static") as record,
            mock.patch.object(admission, "verify_receipt", return_value=accepted_receipt_flags()),
            mock.patch.object(admission, "verify_ci_receipt", return_value={
                **accepted_receipt_flags(), "source_static_present": True,
                "source_static_passed": True, "source_static_source_matches": True,
            }),
        ):
            self.assertEqual(admission.run_source_static(self.root).returncode, 0)
        run.assert_called_once_with(admission.SOURCE_STATIC_COMMAND, check=False, shell=False, cwd=self.root)
        record.assert_called_once_with(self.root, before=before, after=before, returncode=0)

    def test_failed_source_static_preserves_its_exit_code_when_source_changed(self) -> None:
        before = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True}
        after = {"actual_head_sha": HEAD, "input_digest": "c" * 64, "worktree_clean": True}
        result: subprocess.CompletedProcess[bytes] = subprocess.CompletedProcess(
            admission.SOURCE_STATIC_COMMAND, 43
        )
        stderr = io.StringIO()
        with (
            mock.patch.object(admission, "preflight_snapshot", side_effect=[before, after]),
            mock.patch.object(admission, "verify_receipt", return_value=accepted_receipt_flags()),
            mock.patch.object(subprocess, "run", return_value=result),
            mock.patch.object(admission, "receipt_path", return_value=self.receipt),
            redirect_stderr(stderr),
        ):
            self.assertEqual(admission.run_source_static(self.root).returncode, 43)
        self.assertIn("証跡を拒否", stderr.getvalue())
        self.assertIn("exit=43", stderr.getvalue())
        self.assertFalse(self.receipt.exists())

    def test_ci_source_static_requires_current_harness_receipt_before_running(self) -> None:
        with (
            mock.patch.object(admission, "preflight_snapshot", return_value={
                "actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True,
            }),
            mock.patch.object(admission, "verify_receipt", return_value={"receipt_present": False}),
            mock.patch.object(subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(ReviewError, "harness証跡"):
                admission.run_source_static(self.root)
        run.assert_not_called()

    def test_ci_source_static_rejects_a_local_only_preflight_receipt(self) -> None:
        current = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True}
        self.record()
        payload = json.loads(self.receipt.read_text(encoding="utf-8"))
        payload["requires_clean"] = False
        self.receipt.write_text(json.dumps(payload), encoding="utf-8")
        with (
            mock.patch.object(admission, "receipt_path", return_value=self.receipt),
            mock.patch.object(admission, "preflight_snapshot", return_value=current),
            mock.patch.object(subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(ReviewError, "harness証跡"):
                admission.run_source_static(self.root)
        run.assert_not_called()

    def test_ci_receipt_rejects_missing_source_static_step(self) -> None:
        current = {"actual_head_sha": HEAD, "input_digest": DIGEST, "worktree_clean": True}
        with mock.patch.object(admission, "verify_receipt", return_value=accepted_receipt_flags()):
            flags = admission.verify_ci_receipt(self.root, current)
        self.assertFalse(admission.ci_receipt_accepted(flags))

    def test_review_marker_requires_current_head_and_completed_status(self) -> None:
        body = '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"' + HEAD + '","has_unresolved_findings":false,"status":"completed"}} -->'
        self.assertTrue(admission.review_receipt_matches(body, HEAD))
        self.assertFalse(admission.review_receipt_matches(body, "c" * 40))
        self.assertFalse(admission.review_receipt_matches(body.replace("false", "true"), HEAD))

    def test_ready_pr_review_reports_unresolved_threads(self) -> None:
        event = self.root / "event.json"
        event.write_text(json.dumps({"number": 23, "pull_request": {"draft": False, "head": {"sha": HEAD}}}), encoding="utf-8")
        comments = [{"user": {"login": admission.TRUSTED_BOT, "type": "Bot"}, "body": '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"' + HEAD + '","has_unresolved_findings":false,"status":"completed"}} -->'}]
        threads = {"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": [{"isResolved": False}], "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}}
        with (
            mock.patch.object(admission, "git_head", return_value=HEAD),
            mock.patch.object(admission, "_gh_json", side_effect=[comments, [], [threads]]),
        ):
            flags = admission.verify_ready_pr_review(self.root, event, "owner/repository")
        self.assertTrue(flags["review_complete"])
        self.assertEqual(flags["unresolved_threads"], 1)

    def test_newer_review_for_same_head_replaces_an_older_completion(self) -> None:
        event = self.root / "event.json"
        event.write_text(json.dumps({"number": 23, "pull_request": {"draft": False, "head": {"sha": HEAD}}}), encoding="utf-8")
        old = '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"' + HEAD + '","has_unresolved_findings":false,"status":"completed"}} -->'
        newer = '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"' + HEAD + '","status":"failed"}} -->'
        comments = [
            {"id": 1, "updated_at": "2026-01-01T00:00:00Z", "user": {"login": admission.TRUSTED_BOT, "type": "Bot"}, "body": old},
            {"id": 2, "updated_at": "2026-01-02T00:00:00Z", "user": {"login": admission.TRUSTED_BOT, "type": "Bot"}, "body": newer},
        ]
        threads: dict[str, object] = {
            "data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}
        }
        with (
            mock.patch.object(admission, "git_head", return_value=HEAD),
            mock.patch.object(admission, "_gh_json", side_effect=[comments, [], [threads]]),
        ):
            flags = admission.verify_ready_pr_review(self.root, event, "owner/repository")
        self.assertFalse(flags["review_complete"])

    def test_stale_findings_require_current_formal_review_and_complete_resolved_graph(self) -> None:
        event = self.root / "event.json"
        pull = {"draft": False, "head": {"sha": HEAD}, "body": "body", "user": {"login": "owner"}}
        event.write_text(json.dumps({"number": 23, "pull_request": pull}), encoding="utf-8")
        body = '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"' + HEAD + '","has_unresolved_findings":true,"status":"completed"}} -->'
        marker = f'<!-- krr-review phase=final head={HEAD} body-sha256={hashlib.sha256(b"body").hexdigest()} -->'
        comments = [
            {"user": {"login": admission.TRUSTED_BOT, "type": "Bot"}, "body": body},
            {"user": {"login": "owner", "type": "User"}, "body": marker, "created_at": "2026-01-01T00:00:00Z"},
        ]
        formal = {"commit_id": HEAD, "state": "COMMENTED", "user": {
            "login": admission.TRUSTED_BOT, "type": "Bot",
            "id": admission.TRUSTED_BOT_ID, "node_id": admission.TRUSTED_BOT_NODE_ID,
        },
                  "body": f"<!-- codex-review-receipt:v1 -->\n**Reviewed commit:** `{HEAD[:10]}`", "submitted_at": "2026-01-01T00:01:00Z"}
        def graph(resolved: bool, next_page: bool = False) -> dict[str, object]:
            return {"data": {"repository": {"pullRequest": {"reviewThreads": {
                "nodes": [{"isResolved": resolved}],
                "pageInfo": {"hasNextPage": next_page, "endCursor": "cursor"},
            }}}}}
        cases = [
            ([formal], [graph(True)], True),
            ([formal], [graph(False)], False),
            ([], [graph(True)], False),
            ([{**formal, "commit_id": "c" * 40}], [graph(True)], False),
            ([{**formal, "body": "unrelated"}], [graph(True)], False),
            ([{**formal, "submitted_at": "2025-01-01T00:00:00Z"}], [graph(True)], False),
            ([{**formal, "user": {"login": "other", "type": "Bot"}}], [graph(True)], False),
        ]
        for reviews, threads, expected in cases:
            with self.subTest(reviews=reviews, threads=threads), mock.patch.object(
                admission, "_gh_json", side_effect=[comments, reviews, threads]
            ):
                flags = admission.verify_ready_pr_review(self.root, event, "owner/repository")
                self.assertEqual(flags["review_complete"], expected)
        with mock.patch.object(admission, "_gh_json", side_effect=[comments, [formal], [graph(True, True)]]):
            with self.assertRaisesRegex(ReviewError, "pagination"):
                admission.verify_ready_pr_review(self.root, event, "owner/repository")
        comments[0]["body"] = body.replace('"status":"completed"', '"status":"running"')
        with mock.patch.object(admission, "_gh_json", side_effect=[comments, [formal], [graph(True)]]):
            self.assertTrue(admission.verify_ready_pr_review(self.root, event, "owner/repository")["review_complete"])

    def test_trusted_issue_receipt_requires_current_head_marker_and_clear_no_issue_body(self) -> None:
        event = self.root / "event.json"
        pull = {"draft": False, "head": {"sha": HEAD}, "body": "body", "user": {"login": "owner", "type": "User"}}
        event.write_text(json.dumps({"number": 23, "pull_request": pull}), encoding="utf-8")
        digest = hashlib.sha256(b"body").hexdigest()
        marker = f"<!-- krr-review phase=final head={HEAD} body-sha256={digest} -->"
        receipt = f"<!-- codex-review-receipt:v1 -->\n\nCodex Review: Didn't find any major issues. Delightful!\n\n**Reviewed commit:** `{HEAD[:10]}`"
        marker_comment = {"user": {"login": "owner", "type": "User"}, "body": marker, "created_at": "2026-01-01T00:00:00Z"}
        bot_user: dict[str, object] = {"login": admission.TRUSTED_BOT, "type": "Bot", "id": admission.TRUSTED_BOT_ID, "node_id": admission.TRUSTED_BOT_NODE_ID}
        trusted: dict[str, object] = {"user": bot_user, "body": receipt, "created_at": "2026-01-01T00:01:00Z", "updated_at": "2026-01-01T00:01:00Z"}
        threads = {"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}}
        cases = [
            (trusted, True),
            ({**trusted, "body": receipt.replace("Delightful!", "Already looking forward to the next diff.")}, True),
            ({**trusted, "body": receipt.replace("Delightful!", "What shall we delve into next?")}, True),
            ({**trusted, "body": receipt.replace("Delightful!", "Breezy!")}, True),
            ({**trusted, "body": "Quoted receipt:\n" + receipt}, False),
            ({**trusted, "body": receipt.replace(" Delightful!", "\n\nDelightful!")}, False),
            ({**trusted, "created_at": "2025-12-31T23:59:00Z"}, False),
            ({**trusted, "user": {**bot_user, "login": "other[bot]"}}, False),
            ({**trusted, "user": {**bot_user, "id": 1}}, False),
            ({**trusted, "user": {**bot_user, "node_id": "other"}}, False),
            ({**trusted, "body": receipt.replace(HEAD[:10], "c" * 10)}, False),
            ({**trusted, "updated_at": "2025-12-31T23:59:00Z"}, False),
            ({**trusted, "body": receipt.replace("Didn't find any major issues.", "Issues found.")}, False),
            ({**trusted, "body": receipt.replace("**Reviewed commit:**", "**Reviewed commit:**\n**Reviewed commit:**")}, False),
        ]
        for item, expected in cases:
            with self.subTest(item=item), mock.patch.object(
                admission, "_gh_json", side_effect=[[marker_comment, item], [], [threads]]
            ):
                flags = admission.verify_ready_pr_review(self.root, event, "owner/repository")
                self.assertEqual(flags["review_complete"], expected)
        with mock.patch.object(admission, "_gh_json", side_effect=[[marker_comment, trusted, trusted], [], [threads]]):
            self.assertTrue(admission.verify_ready_pr_review(self.root, event, "owner/repository")["review_complete"])
        stale_marker = {
            "user": {"login": "owner", "type": "User"},
            "body": "<!-- krr-review phase=final head=" + "c" * 40 + " body-sha256=" + digest + " -->",
            "created_at": "2026-01-01T00:02:00Z",
        }
        with mock.patch.object(
            admission, "_gh_json", side_effect=[[marker_comment, stale_marker, trusted], [], [threads]]
        ):
            flags = admission.verify_ready_pr_review(self.root, event, "owner/repository")
            self.assertFalse(flags["review_complete"])
        unresolved = {"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": [{"isResolved": False}], "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}}
        request = {"id": 1, "state": "CHANGES_REQUESTED", "submitted_at": "2026-01-01T00:01:01Z", "user": {"login": "reviewer"}}
        for reviews, graph in (([], unresolved), ([request], threads)):
            with mock.patch.object(admission, "_gh_json", side_effect=[[marker_comment, trusted], reviews, [graph]]):
                self.assertFalse(admission.verify_ready_pr_review(self.root, event, "owner/repository")["review_complete"])

    def test_formal_changes_requested_uses_latest_decision_across_pr_history(self) -> None:
        reviews = [
            {"id": 1, "submitted_at": "2026-01-01T00:00:00Z", "commit_id": HEAD, "state": "CHANGES_REQUESTED", "user": {"login": "reviewer"}},
            {"id": 2, "submitted_at": "2026-01-02T00:00:00Z", "commit_id": HEAD, "state": "APPROVED", "user": {"login": "reviewer"}},
            {"id": 3, "submitted_at": "2026-01-03T00:00:00Z", "commit_id": HEAD, "state": "CHANGES_REQUESTED", "user": {"login": "other"}},
            {"id": 4, "submitted_at": "2026-01-04T00:00:00Z", "commit_id": "c" * 40, "state": "CHANGES_REQUESTED", "user": {"login": "old-head"}},
            {"id": 5, "submitted_at": "2026-01-05T00:00:00Z", "commit_id": HEAD, "state": "COMMENTED", "user": {"login": "old-head"}},
            {"id": 6, "submitted_at": "2026-01-06T00:00:00Z", "commit_id": "d" * 40, "state": "CHANGES_REQUESTED", "user": {"login": "dismissed"}},
            {"id": 7, "submitted_at": "2026-01-07T00:00:00Z", "commit_id": HEAD, "state": "DISMISSED", "user": {"login": "dismissed"}},
        ]
        self.assertEqual(admission.formal_changes_requested(reviews), 2)

    def test_undismissed_changes_requested_on_old_commit_blocks_ready_pr(self) -> None:
        reviews = [
            {"id": 1, "submitted_at": "2026-01-01T00:00:00Z", "commit_id": "c" * 40, "state": "CHANGES_REQUESTED", "user": {"login": "reviewer"}},
        ]
        self.assertEqual(admission.formal_changes_requested(reviews), 1)

    def test_ready_pr_review_collects_formal_changes_requested(self) -> None:
        event = self.root / "event.json"
        event.write_text(json.dumps({"number": 23, "pull_request": {"draft": False, "head": {"sha": HEAD}}}), encoding="utf-8")
        completed = '<!-- codex-review-state:v1 {"code_review":{"commit_sha":"' + HEAD + '","has_unresolved_findings":false,"status":"completed"}} -->'
        comments = [{"user": {"login": admission.TRUSTED_BOT, "type": "Bot"}, "body": completed}]
        reviews = [{"id": 1, "submitted_at": "2026-01-01T00:00:00Z", "commit_id": HEAD, "state": "CHANGES_REQUESTED", "user": {"login": "reviewer"}}]
        threads: dict[str, object] = {
            "data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}
        }
        with (
            mock.patch.object(admission, "git_head", return_value=HEAD),
            mock.patch.object(admission, "_gh_json", side_effect=[comments, reviews, [threads]]),
        ):
            flags = admission.verify_ready_pr_review(self.root, event, "owner/repository")
        self.assertEqual(flags["formal_changes_requested"], 1)

    def test_ready_pr_cli_rejects_formal_changes_requested(self) -> None:
        flags = {"review_complete": True, "unresolved_threads": 0, "formal_changes_requested": 1}
        with (
            mock.patch.dict(os.environ, {"GITHUB_EVENT_NAME": "pull_request", "GITHUB_EVENT_PATH": "event.json", "GITHUB_REPOSITORY": "owner/repository"}, clear=True),
            mock.patch.object(admission, "verify_ready_pr_review", return_value=flags),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(admission.main(["--verify-ready-pr-review"]), 1)

    def test_local_receipt_cli_never_queries_pr_review_state(self) -> None:
        accepted = accepted_receipt_flags()
        with (
            mock.patch.object(admission, "verify_receipt", return_value=accepted),
            mock.patch.object(admission, "_gh_json") as gh,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(admission.main([]), 0)
        gh.assert_not_called()

    def test_malformed_ready_pr_event_fails_closed(self) -> None:
        event = self.root / "event.json"
        event.write_text("{}", encoding="utf-8")
        with self.assertRaises(ReviewError):
            admission.verify_ready_pr_review(self.root, event, "owner/repository")


if __name__ == "__main__":
    unittest.main()
