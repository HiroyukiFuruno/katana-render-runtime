from __future__ import annotations

import json
import os
import tempfile
import unittest
import local_review
import local_review_state
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from local_review_contract import receipt_payload
from local_review_state import ReviewError
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review, retained_context


class RequirementsTest(unittest.TestCase):
    def test_requirements_are_retained_for_same_task_and_rehashed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {}, clear=True):
            root = Path(temporary).resolve()
            requirement = root / "requirements.md"
            requirement.write_text("native behavior\n")
            value = inputs()
            value["requirements"] = local_review_state.requirements_context(root, "requirements.md")
            receipt = root / "receipt.json"
            result = review(value)
            receipt.write_text(json.dumps(receipt_payload(value, result, TEST_REVIEWED_HEAD_SHA)))
            receipt.with_suffix(".review.json").write_text(json.dumps(result))
            context_path = receipt.parent / "last-input-context.json"
            context_path.write_text(json.dumps({
                **retained_context(value, TEST_REVIEWED_HEAD_SHA, "release/retry")
            }))
            args = Namespace(requirements=None)
            with patch.object(local_review, "command", return_value=""), \
                    patch.object(local_review, "branch_identity", return_value="release/retry"):
                selected = local_review.requirements_path(root, args, receipt, [89])
            self.assertEqual(selected, "requirements.md")
            self.assertEqual(value["requirements"], local_review_state.requirements_context(root, selected))
            requirement.write_text("changed native requirement\n")
            self.assertNotEqual(value["requirements"], local_review_state.requirements_context(root, selected))
            with patch.object(local_review, "command", return_value=""):
                self.assertIsNone(local_review.requirements_path(root, args, receipt, [120]))
            with patch.dict(os.environ, {"REVIEW_REQUIREMENTS": "environment.md"}):
                self.assertEqual(local_review.requirements_path(root, args, receipt, [89]), "environment.md")
                args.requirements = "explicit.md"
                self.assertEqual(local_review.requirements_path(root, args, receipt, [89]), "explicit.md")
            args.requirements = None
            requirement.unlink()
            with patch.object(local_review, "command", return_value=""), \
                    patch.object(local_review, "branch_identity", return_value="release/retry"):
                with self.assertRaisesRegex(ReviewError, "requirements"):
                    local_review.requirements_path(root, args, receipt, [89])
            value["requirements"] = {"content": "lost path", "sha256": "a" * 64}
            result = review(value)
            receipt.write_text(json.dumps(receipt_payload(value, result, TEST_REVIEWED_HEAD_SHA)))
            receipt.with_suffix(".review.json").write_text(json.dumps(result))
            context_path.write_text(json.dumps({
                **retained_context(value, TEST_REVIEWED_HEAD_SHA, "release/retry")
            }))
            with patch.object(local_review, "command", return_value=""), \
                    patch.object(local_review, "branch_identity", return_value="release/retry"):
                with self.assertRaisesRegex(ReviewError, "requirements"):
                    local_review.requirements_path(root, args, receipt, [89])

    def test_standard_check_reuses_required_input_and_rejects_changed_requirement(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {}, clear=True):
            root = Path(temporary).resolve()
            requirement = root / "requirements.md"
            requirement.write_text("native requirement\n")
            path = root / "tmp" / "receipt.json"
            path.parent.mkdir()
            args = Namespace(issue=[89], base="origin/master", requirements="requirements.md",
                                   receipt="tmp/receipt.json", print_input=False, check_receipt=True)
            def command_with_unmerged_reviewed_head(arguments: list[str], _root: Path) -> str:
                if arguments[:2] == ["git", "merge-base"] and "--is-ancestor" not in arguments:
                    return "1" * 40
                return ""
            with patch.object(local_review, "repository_root", return_value=root), patch.object(local_review, "source_snapshot", return_value=inputs()["source"]), patch.object(local_review, "issue_context", return_value=inputs()["issues"]), patch.object(local_review, "gate_configuration", return_value={"TEST_THREADS": "1"}), patch.object(local_review, "invoke_review") as invoke:
                value = local_review.build_inputs(root, args, [89])
                result = review(value)
                path.write_text(json.dumps(receipt_payload(value, result, TEST_REVIEWED_HEAD_SHA)))
                path.with_suffix(".review.json").write_text(json.dumps(result))
                (path.parent / "last-input-context.json").write_text(json.dumps({
                    **retained_context(value, TEST_REVIEWED_HEAD_SHA, "release/check")
                }))
                args.requirements = None
                with patch.object(local_review, "command", side_effect=command_with_unmerged_reviewed_head), \
                        patch.object(local_review, "branch_identity", return_value="release/check"):
                    self.assertEqual(local_review.run(args), 0)
                self.assertEqual(args.requirements, "requirements.md")
                invoke.assert_not_called()
                requirement.write_text("different requirement\n")
                args.requirements = None
                with patch.object(local_review, "command", side_effect=command_with_unmerged_reviewed_head), \
                        patch.object(local_review, "branch_identity", return_value="release/check"):
                    with self.assertRaisesRegex(ReviewError, "receipt rejected"):
                        local_review.run(args)
                invoke.assert_not_called()

    def test_new_branch_issue_precedes_old_receipt_and_ambiguous_refs_reject(self) -> None:
        args = Namespace(issue=[], base="origin/master")
        with tempfile.TemporaryDirectory() as temporary:
            receipt = Path(temporary) / "receipt.json"
            receipt.write_text(json.dumps(receipt_payload(inputs(), review(inputs()), TEST_REVIEWED_HEAD_SHA)))
            with patch.dict(os.environ, {}, clear=True), patch.object(local_review, "command", return_value="fix\nRefs #120"):
                self.assertEqual(local_review.issue_numbers(Path.cwd(), args, receipt), [120])
            with patch.dict(os.environ, {}, clear=True), patch.object(local_review, "command", return_value="Refs #120\nRefs #121"):
                with self.assertRaisesRegex(ReviewError, "multiple"):
                    local_review.issue_numbers(Path.cwd(), args, receipt)

    def test_explicit_issue_and_environment_precede_inference(self) -> None:
        args = Namespace(issue=[123], base="origin/master")
        with patch.dict(os.environ, {"REVIEW_ISSUE": "124"}, clear=True):
            self.assertEqual(local_review.issue_numbers(Path.cwd(), args, Path("absent")), [123])
            args.issue = []
            self.assertEqual(local_review.issue_numbers(Path.cwd(), args, Path("absent")), [124])
