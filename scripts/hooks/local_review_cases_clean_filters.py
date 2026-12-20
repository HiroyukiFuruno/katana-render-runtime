from __future__ import annotations

import shlex
import sys
import tempfile
from pathlib import Path
from local_review_contract import receipt_payload, validate_receipt
from local_review_state import ReviewError, command, source_snapshot
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review
from local_review_cases_repository import RepositoryFixture


class CleanFiltersTest(RepositoryFixture):
    def test_real_git_clean_filters_preserve_same_working_bytes_across_commit(self) -> None:
        for filter_kind in ("autocrlf", "custom"):
            with self.subTest(filter=filter_kind), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                command(["git", "init", "--quiet"], root)
                if filter_kind == "autocrlf":
                    command(["git", "config", "core.autocrlf", "true"], root)
                    (root / ".gitattributes").write_text("*.txt text eol=lf\n")
                else:
                    (root / ".gitattributes").write_text("*.txt filter=uppercase\n")
                    clean = (f"{shlex.quote(sys.executable)} -c "
                             '"import sys; sys.stdout.write(sys.stdin.read().upper())"')
                    command(["git", "config", "filter.uppercase.clean", clean], root)
                source = root / "example.txt"
                source.write_text("initial tracked content\n")
                command(["git", "add", ".gitattributes", "example.txt"], root)
                command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "filter setup"], root)
                base = command(["git", "rev-parse", "HEAD"], root).strip()
                source.write_bytes(b"same working bytes\r\n" if filter_kind == "autocrlf" else b"same working bytes\n")
                before = source_snapshot(root, base)
                command(["git", "add", "example.txt"], root)
                staged = source_snapshot(root, base)
                command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "filtered source"], root)
                committed = source_snapshot(root, base)
                self.assertEqual(before, staged)
                self.assertEqual(staged, committed)
                source.write_bytes(b"different working bytes\r\n" if filter_kind == "autocrlf"
                                   else b"SAME WORKING BYTES\n")
                if filter_kind == "custom":
                    head_blob = command(["git", "rev-parse", "HEAD:example.txt"], root).strip()
                    filtered_blob = command(["git", "hash-object", "--path=example.txt", "--", "example.txt"],
                                            root).strip()
                    self.assertEqual(head_blob, filtered_blob)
                self.assertNotEqual(committed, source_snapshot(root, base))

    def test_worktree_clean_filter_blob_change_invalidates_receipt_but_same_filter_reuses(self) -> None:
        for change_clean_filter in (False, True):
            label = "changed-clean-filter" if change_clean_filter else "unchanged-clean-filter"
            with self.subTest(filter=label), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                command(["git", "init", "--quiet"], root)
                command(["git", "config", "filter.review.clean", "cat"], root)
                command(["git", "config", "filter.review.smudge", "cat"], root)
                command(["git", "config", "filter.review.required", "true"], root)
                (root / ".gitattributes").write_text("*.txt filter=review\n")
                source = root / "example.txt"
                source.write_text("baseline\n")
                command(["git", "add", ".gitattributes", "example.txt"], root)
                command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "filter baseline"], root)
                base = command(["git", "rev-parse", "HEAD"], root).strip()

                source.write_text("reviewed\n")
                reviewed_bytes = source.read_bytes()
                before = source_snapshot(root, base)
                self.assertEqual(before["index_overrides"], [])
                self.assertEqual(before["head_overrides"], [])
                value = {**inputs(), "source": before, "requirements": None,
                         "gate_configuration": {}}
                receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)

                if change_clean_filter:
                    command(["git", "config", "filter.review.clean", "sed 's/reviewed/pushed/g'"], root)
                command(["git", "add", "example.txt"], root)
                clean_blob = command(["git", "cat-file", "blob", ":example.txt"], root)
                expected_blob = "pushed\n" if change_clean_filter else "reviewed\n"
                self.assertEqual(clean_blob, expected_blob)
                command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                         "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", label], root)

                self.assertEqual(source.read_bytes(), reviewed_bytes)
                after = source_snapshot(root, base)
                if change_clean_filter:
                    self.assertNotEqual(before, after)
                    with self.assertRaisesRegex(ReviewError, "another input|stale"):
                        validate_receipt(receipt, {**value, "source": after})
                else:
                    self.assertEqual(before, after)
                    self.assertEqual(validate_receipt(receipt, {**value, "source": after})["verdict"], "PASS")
