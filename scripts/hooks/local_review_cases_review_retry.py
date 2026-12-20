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
from local_review_lock import review_lock
from local_review_state import ReviewError
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review


class ReviewRetryTest(unittest.TestCase):
    def test_failed_initial_review_preserves_requirements_and_issue_without_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {}, clear=True):
            root = Path(temporary).resolve()
            requirement = root / "requirements.md"
            requirement.write_text("required native semantics\n")
            value = inputs()
            value["requirements"] = local_review_state.requirements_context(root, "requirements.md")
            result = review(value)
            result["verdict"] = "FAIL"
            child = root / "codex-test"
            child.mkdir()
            def returned(arguments: list[str], *_options: object) -> int:
                Path(arguments[arguments.index("--output-last-message") + 1]).write_text(json.dumps(result))
                return 0
            with patch.object(local_review, "branch_identity", return_value="release/retry"), \
                    patch.object(local_review, "command", return_value=TEST_REVIEWED_HEAD_SHA + "\n"), \
                    patch.object(local_review, "compact_input", return_value={}), \
                    patch.object(local_review, "run_review_process", side_effect=returned):
                with self.assertRaisesRegex(ReviewError, "findings retained"):
                    local_review.invoke_review(root, child, value)
            receipt = root / "receipt.json"
            self.assertFalse(receipt.exists())
            args = Namespace(issue=[], base="origin/master", requirements=None)
            def base_does_not_contain_reviewed_head(arguments: list[str], *_: object) -> str:
                if arguments[:2] == ["git", "merge-base"] and "--is-ancestor" not in arguments:
                    return "1" * 40
                return ""
            for invalid_merge_sha in ("", "not-a-sha", "a" * 39, "G" * 40):
                with self.subTest(invalid_merge_sha=invalid_merge_sha):
                    def invalid_base_merge(
                        arguments: list[str], *_: object, sha: str = invalid_merge_sha
                    ) -> str:
                        if arguments[:2] == ["git", "merge-base"] and "--is-ancestor" not in arguments:
                            return sha
                        return ""
                    with patch.object(local_review, "branch_identity", return_value="release/retry"), \
                            patch.object(local_review, "command", side_effect=invalid_base_merge):
                        self.assertIsNone(local_review.retained_inputs(receipt, root=root, base="origin/master"))
            with patch.object(local_review, "branch_identity", return_value="release/retry"), \
                    patch.object(local_review, "command", side_effect=base_does_not_contain_reviewed_head):
                self.assertEqual(local_review.requirements_path(root, args, receipt, [89]), "requirements.md")
            with patch.object(local_review, "branch_identity", return_value="release/retry"), \
                    patch.object(local_review, "command", side_effect=base_does_not_contain_reviewed_head):
                self.assertEqual(local_review.issue_numbers(root, args, receipt), [89])
            with patch.object(local_review, "command", return_value="Refs #120"):
                self.assertEqual(local_review.issue_numbers(root, args, receipt), [120])
            self.assertIsNone(local_review.requirements_path(root, args, receipt, [120]))
            requirement.unlink()
            with patch.object(local_review, "branch_identity", return_value="release/retry"), \
                    patch.object(local_review, "command", side_effect=base_does_not_contain_reviewed_head):
                with self.assertRaisesRegex(ReviewError, "requirements"):
                    local_review.requirements_path(root, args, receipt, [89])
            value["requirements"]["path"] = "different.md"
            (root / "last-input.json").write_text(json.dumps(value))
            self.assertIsNone(local_review.requirements_path(root, args, receipt, [89]))
            self.assertIsNone(local_review.requirements_path(root, args, receipt, [120]))

    def test_first_cli_failure_allows_ordinary_retry_with_explicit_context(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {}, clear=True):
            root = Path(temporary).resolve()
            requirement = root / "requirements.md"
            requirement.write_text("required native semantics\n")
            receipt = root / "tmp" / "receipt.json"
            args = Namespace(issue=[89], base="origin/master", requirements=None,
                                   receipt="tmp/receipt.json", print_input=False, check_receipt=False)
            with patch.object(local_review, "repository_root", return_value=root), \
                    patch.object(local_review, "source_snapshot", return_value=inputs()["source"]), \
                    patch.object(local_review, "issue_context", return_value=inputs()["issues"]), \
                    patch.object(local_review, "gate_configuration", return_value={}):
                value = local_review.build_inputs(root, args, [89])
                child = root / "codex-test"
                child.mkdir(parents=True)
                with patch.object(local_review, "command", return_value=TEST_REVIEWED_HEAD_SHA + "\n"), \
                        patch.object(local_review, "compact_input", return_value={}), \
                        patch.object(local_review, "run_review_process", return_value=2):
                    with self.assertRaisesRegex(ReviewError, "exit 2"):
                        local_review.obtain_receipt(root, args, receipt, value, [89])
                self.assertTrue((receipt.parent / "last-input.json").is_file())
                self.assertFalse((receipt.parent / "last-review.json").exists())
                self.assertIsNone(local_review.retained_inputs(receipt))
                self.assertTrue((receipt.parent / "review.lock").is_file())
                with review_lock(receipt.parent / "review.lock"):
                    pass

                result = review(value)
                def successful_review(arguments: list[str], *_options: object) -> int:
                    result_path = Path(arguments[arguments.index("--output-last-message") + 1])
                    result_path.write_text(json.dumps(result))
                    return 0

                with patch.object(local_review, "command", return_value=TEST_REVIEWED_HEAD_SHA + "\n"), \
                        patch.object(local_review, "compact_input", return_value={}), \
                        patch.object(local_review, "run_review_process", side_effect=successful_review):
                    self.assertEqual(local_review.run(args), 0)
                self.assertTrue(receipt.is_file())
                self.assertEqual(json.loads(receipt.read_text())["review"], result)
