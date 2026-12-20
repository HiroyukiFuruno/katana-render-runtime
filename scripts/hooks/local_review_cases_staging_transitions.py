from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from local_review_contract import receipt_payload, validate_receipt
from local_review_state import ReviewError, command, source_snapshot
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review
from local_review_cases_repository import RepositoryFixture


class StagingTransitionsTest(RepositoryFixture):
    @unittest.skipUnless(os.name == "posix", "POSIX file permission bits are required")
    def test_real_git_reset_one_staged_path_then_commit_another_invalidates_receipt(self) -> None:
        for kind in ("modified", "deleted", "executable"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                command(["git", "init", "--quiet"], root)
                command(["git", "config", "core.filemode", "true"], root)
                first = root / "first.py"
                second = root / "second.py"
                first.write_text("first baseline\n")
                second.write_text("second baseline\n")
                command(["git", "add", "-A"], root)
                command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "baseline"], root)
                base = command(["git", "rev-parse", "HEAD"], root).strip()

                if kind == "modified":
                    first.write_text("first working change\n")
                elif kind == "deleted":
                    first.unlink()
                else:
                    first.chmod(0o755)
                second.write_text("second working change\n")
                command(["git", "add", "-A"], root)
                before = source_snapshot(root, base)
                value = {**inputs(), "source": before}
                receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)

                command(["git", "reset", "--quiet", "--", "first.py"], root)
                command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "commit second", "--",
                         "second.py"], root)
                after = source_snapshot(root, base)

                self.assertEqual(before["files"], after["files"])
                self.assertEqual(before["working_blobs"], after["working_blobs"])
                self.assertNotEqual(before, after)
                self.assertEqual(after["omitted_working_paths"], ["first.py"])
                with self.assertRaisesRegex(ReviewError, "another input|stale"):
                    validate_receipt(receipt, {**value, "source": after})

    def test_real_git_stage_and_commit_all_tracked_changes_reuses_receipt(self) -> None:
        first = self.root / "first.py"
        second = self.root / "second.py"
        first.write_text("first working change\n")
        second.write_text("second working change\n")
        command(["git", "add", "-A"], self.root)
        staged = source_snapshot(self.root, self.base)
        value = {**inputs(), "source": staged}
        receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)

        self.commit("commit all tracked changes")
        committed = source_snapshot(self.root, self.base)

        self.assertEqual(staged, committed)
        self.assertEqual(validate_receipt(receipt, {**value, "source": committed})["verdict"], "PASS")

    def test_real_git_reset_only_staged_candidate_then_allow_empty_commit_invalidates_receipt(self) -> None:
        changed = self.root / "example.py"
        changed.write_text("staged candidate, later unstaged\n")
        command(["git", "add", "example.py"], self.root)
        before = source_snapshot(self.root, self.base)
        value = {**inputs(), "source": before}
        receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)

        command(["git", "reset", "--quiet", "HEAD", "--", "example.py"], self.root)
        command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "--quiet", "--allow-empty",
                 "-m", "empty candidate"], self.root)
        after = source_snapshot(self.root, self.base)

        self.assertEqual(after["omitted_working_paths"], ["example.py"])
        self.assertNotEqual(before, after)
        with self.assertRaisesRegex(ReviewError, "another input|stale"):
            validate_receipt(receipt, {**value, "source": after})

    def test_resetting_staged_new_file_while_committing_tracked_source_invalidates_receipt(self) -> None:
        tracked = self.root / "example.py"
        tracked.write_text("reviewed tracked change\n")
        (self.root / "new.py").write_text("reviewed new source\n")
        command(["git", "add", "-A"], self.root)
        reviewed = source_snapshot(self.root, self.base)
        value = {**inputs(), "source": reviewed}
        receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)

        command(["git", "reset", "--quiet", "HEAD", "--", "new.py"], self.root)
        self.commit_index("commit tracked source only")

        current = source_snapshot(self.root, self.base)
        self.assertEqual(reviewed["files"], current["files"])
        self.assertNotEqual(reviewed, current)
        with self.assertRaisesRegex(ReviewError, "another input|stale"):
            validate_receipt(receipt, {**value, "source": current})

    def test_intent_to_add_is_distinct_from_fully_staged_new_file(self) -> None:
        for contents in ("", "new source\n"):
            with self.subTest(contents=contents):
                with tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    command(["git", "init", "--quiet"], root)
                    (root / "example.py").write_text("original\n")
                    command(["git", "add", "example.py"], root)
                    command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                             "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "initial"], root)
                    base = command(["git", "rev-parse", "HEAD"], root).strip()
                    path = root / "candidate.py"
                    path.write_text(contents)
                    untracked = source_snapshot(root, base)
                    command(["git", "add", "-N", "candidate.py"], root)
                    intent = source_snapshot(root, base)
                    self.assertEqual(untracked["files"], intent["files"])
                    self.assertEqual(untracked, intent)

                    command(["git", "add", "candidate.py"], root)
                    staged = source_snapshot(root, base)
                    self.assertEqual(intent["files"], staged["files"])
                    self.assertNotEqual(untracked, staged)
                    command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                             "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "commit candidate"], root)
                    self.assertEqual(staged, source_snapshot(root, base))
