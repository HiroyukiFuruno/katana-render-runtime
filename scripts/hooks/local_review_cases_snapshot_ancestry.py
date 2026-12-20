from __future__ import annotations

import json
import os
import local_review
from argparse import Namespace
from unittest.mock import patch
from typing import Any
from local_review_contract import receipt_payload
from local_review_state import ReviewError, command, source_snapshot
from local_review_cases_support import inputs, review
from local_review_cases_repository import RepositoryFixture


class SnapshotAncestryTest(RepositoryFixture):
    def test_staging_and_committing_same_bytes_preserves_source_snapshot(self) -> None:
        (self.root / "example.py").write_text("changed\n")
        (self.root / "new.py").write_text("new\n")
        untracked = source_snapshot(self.root, self.base)
        command(["git", "add", "-A"], self.root)
        staged = source_snapshot(self.root, self.base)
        self.assertNotEqual(untracked, staged)
        self.commit("changes")
        self.assertEqual(staged, source_snapshot(self.root, self.base))

    def test_reviewed_base_head_remains_reusable_after_staging_and_descendant_commit(self) -> None:
        path = self.root / "example.py"
        path.write_text("reviewed working content\n")
        working = source_snapshot(self.root, self.base)
        command(["git", "add", "example.py"], self.root)
        staged = source_snapshot(self.root, self.base)
        self.assertEqual(working, staged)
        value = {**inputs(), "source": working}
        result = review(value)
        receipt_path = self.root / "tmp" / "receipt.json"
        receipt_path.parent.mkdir(exist_ok=True)
        receipt_path.write_text(json.dumps(receipt_payload(value, result, self.base)))
        receipt_path.with_suffix(".review.json").write_text(json.dumps(result))

        self.commit("commit reviewed working content")
        self.assertEqual(staged, source_snapshot(self.root, self.base))
        self.assertEqual(local_review.read_receipt(receipt_path, {**value, "source": staged}, self.root)["verdict"],
                         "PASS")

    def test_reviewed_commit_then_mixed_reset_rejects_equal_source_snapshot_and_inference(self) -> None:
        path = self.root / "example.py"
        path.write_text("reviewed content\n")
        self.commit("reviewed commit without refs")
        reviewed_head = command(["git", "rev-parse", "HEAD"], self.root).strip()
        before = source_snapshot(self.root, self.base)
        value = {**inputs(), "source": before}
        result = review(value)
        receipt_path = self.root / "tmp" / "receipt.json"
        receipt_path.parent.mkdir(exist_ok=True)
        receipt_path.write_text(json.dumps(receipt_payload(value, result, reviewed_head)))
        receipt_path.with_suffix(".review.json").write_text(json.dumps(result))

        command(["git", "reset", "--mixed", self.base], self.root)
        after = source_snapshot(self.root, self.base)
        self.assertEqual(before, after)
        self.assertNotEqual(reviewed_head, command(["git", "rev-parse", "HEAD"], self.root).strip())
        with self.assertRaisesRegex(ReviewError, "receipt provenance rejected"):
            local_review.read_receipt(receipt_path, {**value, "source": after}, self.root)

        args = Namespace(issue=[], base=self.base)
        with patch.dict(os.environ):
            os.environ.pop("REVIEW_ISSUE", None)
            os.environ.pop("REVIEW_REQUIREMENTS", None)
            with self.assertRaisesRegex(ReviewError, "receipt provenance rejected"):
                local_review.issue_numbers(self.root, args, receipt_path)
            with self.assertRaisesRegex(ReviewError, "receipt provenance rejected"):
                local_review.requirements_path(self.root, Namespace(requirements=None), receipt_path, [89])

    def test_head_change_during_review_prevents_receipt_creation(self) -> None:
        args = Namespace(base=self.base, requirements=None)
        value = {**inputs(), "source": source_snapshot(self.root, self.base)}
        path = self.root / "tmp" / "receipt.json"

        def commit_during_review(*_arguments: object) -> dict[str, Any]:
            (self.root / "example.py").write_text("changed while review runs\n")
            self.commit("concurrent source change")
            return review(value)

        with patch.object(local_review, "invoke_review", side_effect=commit_during_review):
            with self.assertRaisesRegex(ReviewError, "HEAD changed during review"):
                local_review.obtain_receipt(self.root, args, path, value, [89])
        self.assertFalse(path.exists())
        self.assertFalse(path.with_suffix(".review.json").exists())

    def test_input_change_during_review_prevents_receipt_creation(self) -> None:
        args = Namespace(base=self.base, requirements=None)
        path = self.root / "tmp" / "receipt.json"
        with patch.object(local_review, "issue_context", return_value=inputs()["issues"]), \
                patch.object(local_review, "gate_configuration", return_value={}):
            value = local_review.build_inputs(self.root, args, [89])

            def edit_source_during_review(*_arguments: object) -> dict[str, Any]:
                (self.root / "example.py").write_text("working tree changed during review\n")
                return review(value)

            with patch.object(local_review, "invoke_review", side_effect=edit_source_during_review):
                with self.assertRaisesRegex(ReviewError, "input changed during review"):
                    local_review.obtain_receipt(self.root, args, path, value, [89])
        self.assertFalse(path.exists())
        self.assertFalse(path.with_suffix(".review.json").exists())
