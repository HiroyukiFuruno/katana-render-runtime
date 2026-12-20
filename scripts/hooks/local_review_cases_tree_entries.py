from __future__ import annotations

import json
import shlex
import sys
import tempfile
import local_review
from pathlib import Path
from local_review_contract import receipt_payload, validate_receipt
from local_review_state import ReviewError, command, source_snapshot
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review
from local_review_cases_repository import RepositoryFixture


class TreeEntriesTest(RepositoryFixture):
    def test_tracked_leaf_replaced_by_directory_snapshots_and_reuses_after_commit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            command(["git", "init", "--quiet"], root)
            (root / "pkg").write_text("old leaf\n")
            command(["git", "add", "pkg"], root)
            command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "tracked package leaf"], root)
            base = command(["git", "rev-parse", "HEAD"], root).strip()

            (root / "pkg").unlink()
            (root / "pkg").mkdir()
            (root / "pkg" / "mod.py").write_text("new module\n")
            worktree = source_snapshot(root, base)
            self.assertEqual(worktree["files"]["pkg"], {"kind": "deleted"})
            self.assertEqual(worktree["files"]["pkg/mod.py"]["kind"], "file")

            command(["git", "add", "-A"], root)
            staged = source_snapshot(root, base)
            self.assertEqual(staged["files"], worktree["files"])
            self.assertEqual(staged["new_tracked_paths"], ["pkg/mod.py"])
            value = {**inputs(), "source": staged, "requirements": None,
                     "gate_configuration": {}}
            receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)

            command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "commit package directory"], root)
            committed = source_snapshot(root, base)
            self.assertEqual(staged, committed)
            self.assertEqual(validate_receipt(receipt, {**value, "source": committed})["verdict"], "PASS")

    def test_tracked_directory_replaced_by_leaf_snapshots_and_reuses_after_commit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            command(["git", "init", "--quiet"], root)
            (root / "pkg").mkdir()
            (root / "pkg" / "mod.py").write_text("old module\n")
            command(["git", "add", "pkg/mod.py"], root)
            command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "tracked package module"], root)
            base = command(["git", "rev-parse", "HEAD"], root).strip()

            (root / "pkg" / "mod.py").unlink()
            (root / "pkg").rmdir()
            (root / "pkg").write_text("new package leaf\n")
            worktree = source_snapshot(root, base)
            self.assertEqual(worktree["files"]["pkg/mod.py"], {"kind": "deleted"})
            self.assertEqual(worktree["files"]["pkg"]["kind"], "file")

            command(["git", "add", "-A"], root)
            staged = source_snapshot(root, base)
            self.assertEqual(staged["files"], worktree["files"])
            self.assertEqual(staged["new_tracked_paths"], ["pkg"])
            value = {**inputs(), "source": staged, "requirements": None,
                     "gate_configuration": {}}
            receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)

            command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "commit package leaf"], root)
            committed = source_snapshot(root, base)
            self.assertEqual(staged, committed)
            self.assertEqual(validate_receipt(receipt, {**value, "source": committed})["verdict"], "PASS")

    def test_gitlink_entries_are_rejected_in_index_and_head(self) -> None:
        for committed in (False, True):
            with self.subTest(committed=committed), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                command(["git", "init", "--quiet"], root)
                (root / "tracked.py").write_text("base\n")
                command(["git", "add", "tracked.py"], root)
                command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "base"], root)
                base = command(["git", "rev-parse", "HEAD"], root).strip()
                command(["git", "update-index", "--add", "--cacheinfo", "160000",
                         "1" * 40, "vendor"], root)
                if committed:
                    command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                             "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "gitlink"], root)
                with self.assertRaisesRegex(ReviewError, "submodule entries cannot be reviewed: vendor"):
                    source_snapshot(root, base)

    def test_sha256_repository_preserves_regular_and_symlink_blob_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            command(["git", "init", "--quiet", "--object-format=sha256"], root)
            try:
                (root / ".gitattributes").write_text("*.txt filter=uppercase\n")
                clean = (f"{shlex.quote(sys.executable)} -c "
                         '"import sys; sys.stdout.write(sys.stdin.read().upper())"')
                command(["git", "config", "filter.uppercase.clean", clean], root)
                (root / "example.txt").write_text("initial content\n")
                (root / "target-a").write_text("target a\n")
                (root / "target-b").write_text("target b\n")
                (root / "link.txt").symlink_to("target-a")
            except OSError as error:
                self.skipTest(f"filesystem cannot create symbolic links: {error}")
            command(["git", "add", "-A"], root)
            command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "initial SHA-256 tree"], root)
            base = command(["git", "rev-parse", "HEAD"], root).strip()
            self.assertEqual(len(base), 64)
            baseline = source_snapshot(root, base)
            baseline_value = {**inputs(), "source": baseline}
            baseline_review = review(baseline_value)
            receipt_path = root / ".git" / "sha256-receipt.json"
            receipt_path.write_text(json.dumps(receipt_payload(baseline_value, baseline_review, base)))
            receipt_path.with_suffix(".review.json").write_text(json.dumps(baseline_review))
            self.assertEqual(local_review.read_receipt(receipt_path, baseline_value, root)["verdict"], "PASS")
            unknown_head = receipt_payload(baseline_value, baseline_review, "e" * 64)
            receipt_path.write_text(json.dumps(unknown_head))
            with self.assertRaisesRegex(ReviewError, "receipt provenance rejected"):
                local_review.read_receipt(receipt_path, baseline_value, root)

            (root / "example.txt").write_bytes(b"same working bytes\n")
            (root / "link.txt").unlink()
            (root / "link.txt").symlink_to("target-b")
            before = source_snapshot(root, base)
            command(["git", "add", "example.txt", "link.txt"], root)
            staged = source_snapshot(root, base)
            command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "SHA-256 changes"], root)
            committed = source_snapshot(root, base)
            self.assertEqual(before, staged)
            self.assertEqual(staged, committed)
            self.assertEqual(command(["git", "show", "HEAD:link.txt"], root).strip(), "target-b")

            (root / "example.txt").write_bytes(b"different working bytes\n")
            self.assertNotEqual(committed, source_snapshot(root, base))
            (root / "example.txt").write_bytes(b"same working bytes\n")
            (root / "link.txt").unlink()
            (root / "link.txt").write_text("target-b")
            changed_mode = source_snapshot(root, base)
            self.assertNotEqual(committed, changed_mode)
            self.assertEqual(changed_mode["files"]["link.txt"]["kind"], "file")
            (root / "link.txt").unlink()
            deleted = source_snapshot(root, base)
            self.assertNotEqual(changed_mode, deleted)
            self.assertEqual(deleted["files"]["link.txt"], {"kind": "deleted"})
