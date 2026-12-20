from __future__ import annotations

import copy
import json
import os
import tempfile
import unittest
import local_review
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from local_review_contract import receipt_payload
from local_review_state import ReviewError, command
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review


class RetainedFailureTest(unittest.TestCase):
    def test_stale_retained_review_is_not_reused_for_new_review(self) -> None:
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {}, clear=True):
            root = Path(temporary).resolve()
            requirement = root / "requirements.md"
            requirement.write_text("required native semantics\n")
            receipt = root / "tmp" / "receipt.json"
            receipt.parent.mkdir(parents=True)
            args = Namespace(issue=[89], base="origin/master", requirements=None,
                                   receipt="tmp/receipt.json", print_input=False, check_receipt=False)
            with patch.object(local_review, "repository_root", return_value=root), \
                    patch.object(local_review, "source_snapshot", return_value=inputs()["source"]), \
                    patch.object(local_review, "issue_context", return_value=inputs()["issues"]), \
                    patch.object(local_review, "gate_configuration", return_value={}):
                current = local_review.build_inputs(root, args, [89])
                stale = copy.deepcopy(current)
                stale["source"] = {**local_review.json_object(stale["source"], "fixture source"), "files": {"old.py": {"sha256": "e" * 64}}}
                (receipt.parent / "last-input.json").write_text(json.dumps(stale))
                (receipt.parent / "last-review.json").write_text(json.dumps(review(current)))
                self.assertIsNone(local_review.retained_inputs(receipt, [89]))
                fresh = review(current)
                with patch.object(local_review, "command", return_value=TEST_REVIEWED_HEAD_SHA + "\n"), \
                        patch.object(local_review, "invoke_review", return_value=fresh) as invoke:
                    self.assertEqual(local_review.run(args), 0)
                invoke.assert_called_once()
                self.assertEqual(json.loads(receipt.read_text())["review"], fresh)

    def test_malformed_or_nonobject_retained_review_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipt = root / "receipt.json"
            (root / "last-input.json").write_text(json.dumps(inputs()))
            for raw in ("{bad", "[]"):
                with self.subTest(raw=raw):
                    (root / "last-review.json").write_text(raw)
                    with self.assertRaisesRegex(ReviewError, "invalid review JSON|structured object|does not match"):
                        local_review.retained_inputs(receipt)

    def test_failed_findings_survive_temporary_review_directory(self) -> None:
        value = inputs()
        result = review(value)
        result["verdict"] = "FAIL"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            child = root / "codex-test"
            child.mkdir()

            def returned(arguments: list[str], *_options: object) -> int:
                Path(arguments[arguments.index("--output-last-message") + 1]).write_text(json.dumps(result))
                return 0

            with patch.object(local_review, "command", return_value=TEST_REVIEWED_HEAD_SHA + "\n"), \
                    patch.object(local_review, "compact_input", return_value={}), \
                    patch.object(local_review, "run_review_process", side_effect=returned):
                with self.assertRaisesRegex(ReviewError, "findings retained"):
                    local_review.invoke_review(root, child, value)
            self.assertEqual(json.loads((root / "last-review.json").read_text()), result)
            self.assertEqual(json.loads((root / "last-input.json").read_text()), value)

    def test_cli_error_does_not_create_a_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            child = root / "codex-test"
            child.mkdir()
            with patch.object(local_review, "command", return_value=TEST_REVIEWED_HEAD_SHA + "\n"), \
                    patch.object(local_review, "compact_input", return_value={}), \
                    patch.object(local_review, "run_review_process", return_value=2):
                with self.assertRaisesRegex(ReviewError, "exit 2"):
                    local_review.invoke_review(root, child, inputs())
            self.assertFalse((root / "receipt.json").exists())

    def test_original_structured_result_tamper_is_rejected(self) -> None:
        value = inputs()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "receipt.json"
            root = Path(__file__).resolve().parents[2]
            reviewed_head_sha = command(
                ["git", "rev-parse", "--verify", "HEAD^{commit}"], root
            ).strip()
            path.write_text(json.dumps(receipt_payload(value, review(value), reviewed_head_sha)))
            original = review(value)
            original["summary"] = "modified original"
            path.with_suffix(".review.json").write_text(json.dumps(original))
            with self.assertRaisesRegex(ReviewError, "original structured"):
                local_review.read_receipt(path, value, root)
