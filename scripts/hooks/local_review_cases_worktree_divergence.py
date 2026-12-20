from __future__ import annotations

import tempfile
from pathlib import Path
from local_review_contract import receipt_payload, validate_receipt
from local_review_state import ReviewError, command, source_snapshot
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review
from local_review_cases_repository import RepositoryFixture


class WorktreeDivergenceTest(RepositoryFixture):
    def test_exact_head_worktree_bytes_still_bind_after_index_restore_for_all_entry_kinds(self) -> None:
        for kind in ("content", "mode", "deletion", "newfile"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                command(["git", "init", "--quiet"], root)
                (root / "example.py").write_text("original\n")
                command(["git", "add", "-A"], root)
                command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "initial"], root)
                base = command(["git", "rev-parse", "HEAD"], root).strip()
                if kind == "content":
                    (root / "example.py").write_text("changed C\n")
                    path = "example.py"
                elif kind == "mode":
                    (root / "example.py").chmod(0o755)
                    path = "example.py"
                elif kind == "deletion":
                    command(["git", "rm", "example.py"], root)
                    path = "example.py"
                else:
                    (root / "new.py").write_text("new C\n")
                    path = "new.py"
                command(["git", "add", "-A"], root)
                command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", f"HEAD {kind}"], root)
                before = source_snapshot(root, base)
                command(["git", "restore", "--source", base, "--staged", "--", path], root)
                after = source_snapshot(root, base)
                self.assertEqual(before["files"], after["files"])
                self.assertEqual(before["head_overrides"], after["head_overrides"])
                self.assertFalse(before["index_overrides"])
                self.assertTrue(after["index_overrides"])
                value = {**inputs(), "source": before, "requirements": None, "gate_configuration": {}}
                with self.assertRaisesRegex(ReviewError, "another input|stale"):
                    validate_receipt(receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA), {**value, "source": after})

    def test_committed_index_content_remains_bound_with_different_working_bytes(self) -> None:
        path = self.root / "example.py"
        path.write_text("working B\n")
        before = source_snapshot(self.root, self.base)
        value = inputs()
        value["source"] = before
        receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)
        path.write_text("commit C\n")
        command(["git", "add", "example.py"], self.root)
        path.write_text("working B\n")
        staged = source_snapshot(self.root, self.base)
        self.commit_index("different index bytes")
        after = source_snapshot(self.root, self.base)
        self.assertEqual(before["files"], after["files"])
        self.assertEqual(staged["index_overrides"], after["index_overrides"])
        self.assertTrue(after["head_overrides"])
        self.assertNotEqual(before, after)
        with self.assertRaisesRegex(ReviewError, "another input|stale"):
            validate_receipt(receipt, {**value, "source": after})

    def test_committed_index_mode_remains_bound_with_same_working_mode(self) -> None:
        command(["git", "update-index", "--chmod=+x", "example.py"], self.root)
        before = source_snapshot(self.root, self.base)
        self.commit_index("index executable bit")
        after = source_snapshot(self.root, self.base)
        self.assertEqual(before["index_overrides"], after["index_overrides"])
        self.assertTrue(after["head_overrides"])
        self.assertTrue(before["index_overrides"])

    def test_committed_deletion_with_restored_file_keeps_index_tombstone(self) -> None:
        command(["git", "rm", "example.py"], self.root)
        (self.root / "example.py").write_text("restored\n")
        before = source_snapshot(self.root, self.base)
        self.commit_index("delete indexed file")
        after = source_snapshot(self.root, self.base)
        self.assertEqual(before["index_overrides"], after["index_overrides"])
        self.assertIn("deleted\texample.py", after["head_overrides"])
        self.assertIn("deleted\texample.py", before["index_overrides"])

    def test_new_index_file_keeps_distinct_working_content_after_commit(self) -> None:
        path = self.root / "new.py"
        path.write_text("index C\n")
        command(["git", "add", "new.py"], self.root)
        path.write_text("working B\n")
        before = source_snapshot(self.root, self.base)
        self.commit_index("new index file")
        after = source_snapshot(self.root, self.base)
        self.assertEqual(before["index_overrides"], after["index_overrides"])
        self.assertTrue(any(entry.endswith("\tnew.py") for entry in after["head_overrides"]))
        self.assertTrue(any(entry.endswith("\tnew.py") for entry in before["index_overrides"]))

    def test_untracked_deleted_mode_and_hidden_staged_changes_are_bound(self) -> None:
        initial = source_snapshot(self.root, self.base)
        path = self.root / "example.py"
        path.chmod(0o755)
        self.assertNotEqual(initial, source_snapshot(self.root, self.base))
        path.write_text("staged\n")
        command(["git", "add", "example.py"], self.root)
        path.write_text("unstaged\n")
        before = source_snapshot(self.root, self.base)
        self.assertTrue(before["index_overrides"])
        path.write_text("different staged\n")
        command(["git", "add", "example.py"], self.root)
        path.write_text("unstaged\n")
        self.assertNotEqual(before, source_snapshot(self.root, self.base))
        path.unlink()
        self.assertEqual(source_snapshot(self.root, self.base)["files"]["example.py"], {"kind": "deleted"})

    def test_committed_deletion_retains_baseline_tombstone(self) -> None:
        (self.root / "example.py").unlink()
        before = source_snapshot(self.root, self.base)
        self.commit("delete")
        self.assertEqual(before, source_snapshot(self.root, self.base))

    def test_staged_deletion_with_restored_untracked_file_is_not_lost(self) -> None:
        command(["git", "rm", "example.py"], self.root)
        (self.root / "example.py").write_text("restored\n")
        state = source_snapshot(self.root, self.base)
        self.assertIn("deleted\texample.py", state["index_overrides"])
