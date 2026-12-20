from __future__ import annotations

import copy
import json
import os
import subprocess
import local_review
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from local_review_contract import receipt_payload, validate_receipt
from local_review_state import ReviewError, command
from local_review_cases_support import inputs, review
from local_review_cases_repository import RepositoryFixture


class IssueReceiptTest(RepositoryFixture):
    def test_matching_multi_issue_receipt_is_reused_for_run_and_check(self) -> None:
        (self.root / "example.py").write_text("first\n")
        self.commit("first change Refs #89")
        (self.root / "example.py").write_text("second\n")
        self.commit("second change Refs #95")
        value = inputs()
        value["issues"].append({"number": 95, "body_sha256": "e" * 64})
        result = review(value)
        result["issues"].append({"number": 95, "body_sha256": "e" * 64, "result": "verified",
                                 "evidence": copy.deepcopy(result["issues"][0]["evidence"])})
        reviewed_head_sha = command(["git", "rev-parse", "HEAD"], self.root).strip()
        payload = receipt_payload(value, result, reviewed_head_sha)
        validate_receipt(payload, value)
        receipt = self.root / "tmp" / "receipt.json"
        receipt.parent.mkdir()
        receipt.write_text(json.dumps(payload))
        receipt.with_suffix(".review.json").write_text(json.dumps(result))
        args = Namespace(issue=[], base=self.base, requirements=None, receipt="tmp/receipt.json",
                               check_receipt=False, print_input=False)

        def git_command(arguments: list[str], root: Path) -> str:
            try:
                return subprocess.run(arguments, cwd=root, check=True, capture_output=True, text=True).stdout
            except subprocess.CalledProcessError as error:
                raise ReviewError(error.stderr) from error

        for check_receipt in (False, True):
            with self.subTest(check_receipt=check_receipt), \
                    patch.dict(os.environ, {}, clear=True), \
                    patch.object(local_review, "command", side_effect=git_command), \
                    patch.object(local_review, "repository_root", return_value=self.root), \
                    patch.object(local_review, "cache_path", return_value=receipt), \
                    patch.object(local_review, "build_inputs", return_value=value), \
                    patch.object(local_review, "invoke_review") as invoke:
                args.check_receipt = check_receipt
                self.assertEqual(local_review.run(args), 0)
                invoke.assert_not_called()

    def test_multi_issue_receipt_mismatch_or_invalid_receipt_requires_explicit_issue(self) -> None:
        (self.root / "example.py").write_text("first\n")
        self.commit("first change Refs #89")
        (self.root / "example.py").write_text("second\n")
        self.commit("second change Refs #95")
        args = Namespace(issue=[], base=self.base)

        def git_command(arguments: list[str], root: Path) -> str:
            try:
                return subprocess.run(arguments, cwd=root, check=True, capture_output=True, text=True).stdout
            except subprocess.CalledProcessError as error:
                raise ReviewError(error.stderr) from error

        receipt = self.root / "tmp" / "receipt.json"
        value = inputs()
        value["issues"].append({"number": 95, "body_sha256": "e" * 64})
        result = review(value)
        result["issues"].append({"number": 95, "body_sha256": "e" * 64, "result": "verified",
                                 "evidence": copy.deepcopy(result["issues"][0]["evidence"])})
        reviewed_head_sha = command(["git", "rev-parse", "HEAD"], self.root).strip()
        valid_payload = receipt_payload(value, result, reviewed_head_sha)
        receipt.parent.mkdir(exist_ok=True)
        receipt.write_text(json.dumps(valid_payload))
        sidecar = receipt.with_suffix(".review.json")
        for label, original in (("missing sidecar", None), ("corrupt sidecar", "{"),
                                ("mismatched sidecar", json.dumps({**result, "summary": "changed"}))):
            with self.subTest(sidecar=label), \
                    patch.dict(os.environ, {}, clear=True), \
                    patch.object(local_review, "command", side_effect=git_command), \
                    patch.object(local_review, "repository_root", return_value=self.root), \
                    patch.object(local_review, "cache_path", return_value=receipt), \
                    patch.object(local_review, "invoke_review") as invoke:
                if original is None:
                    sidecar.unlink(missing_ok=True)
                else:
                    sidecar.write_text(original)
                with self.assertRaisesRegex(ReviewError, "multiple branch Issues"):
                    local_review.issue_numbers(self.root, args, receipt)
                run_args = Namespace(issue=[], base=self.base, requirements=None, receipt="tmp/receipt.json",
                                           check_receipt=False, print_input=False)
                with self.assertRaisesRegex(ReviewError, "multiple branch Issues"):
                    local_review.run(run_args)
                invoke.assert_not_called()

        empty_payload = receipt_payload(inputs(), review(inputs()), reviewed_head_sha)
        receipt.write_text(json.dumps(empty_payload))
        sidecar.write_text(json.dumps(review(inputs())))
        for contents in (json.dumps(empty_payload), "{", "{}"):
            with self.subTest(receipt=contents), \
                    patch.dict(os.environ, {}, clear=True), \
                    patch.object(local_review, "command", side_effect=git_command):
                receipt.write_text(contents)
                with self.assertRaisesRegex(ReviewError, "multiple branch Issues"):
                    local_review.issue_numbers(self.root, args, receipt)
        receipt.unlink()
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(local_review, "command", side_effect=git_command):
            with self.assertRaisesRegex(ReviewError, "multiple branch Issues"):
                local_review.issue_numbers(self.root, args, receipt)

    def test_compact_case_insensitive_refs_require_complete_receipt(self) -> None:
        (self.root / "example.py").write_text("refs fixture\n")
        self.commit("rEfS: #89 #95\nrefs #89 #95 https://github.com/other/repo/issues/120")
        args = Namespace(issue=[], base=self.base)
        receipt = self.root / "tmp" / "receipt.json"
        receipt.parent.mkdir(exist_ok=True)

        def git_command(arguments: list[str], root: Path) -> str:
            try:
                return subprocess.run(arguments, cwd=root, check=True, capture_output=True, text=True).stdout
            except subprocess.CalledProcessError as error:
                raise ReviewError(error.stderr) from error

        partial = inputs()
        reviewed_head_sha = command(["git", "rev-parse", "HEAD"], self.root).strip()
        partial_payload = receipt_payload(partial, review(partial), reviewed_head_sha)
        receipt.write_text(json.dumps(partial_payload))
        receipt.with_suffix(".review.json").write_text(json.dumps(partial_payload["review"]))

        with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True), \
                patch.object(local_review, "command", side_effect=git_command):
            with self.assertRaisesRegex(ReviewError, "multiple branch Issues"):
                local_review.issue_numbers(self.root, args, receipt)
            run_args = Namespace(issue=[], base=self.base, requirements=None, receipt="tmp/receipt.json",
                                       print_input=False, check_receipt=False)
            with patch.object(local_review, "repository_root", return_value=self.root), \
                    patch.object(local_review, "cache_path", return_value=receipt), \
                    patch.object(local_review, "invoke_review") as invoke:
                with self.assertRaisesRegex(ReviewError, "multiple branch Issues"):
                    local_review.run(run_args)
                invoke.assert_not_called()

            complete = inputs()
            complete["issues"].append({"number": 95, "body_sha256": "e" * 64})
            complete_review = review(complete)
            complete_review["issues"].append({
                "number": 95, "body_sha256": "e" * 64, "result": "verified",
                "evidence": copy.deepcopy(complete_review["issues"][0]["evidence"]),
            })
            complete_payload = receipt_payload(complete, complete_review, reviewed_head_sha)
            receipt.write_text(json.dumps(complete_payload))
            receipt.with_suffix(".review.json").write_text(json.dumps(complete_review))
            self.assertEqual(local_review.issue_numbers(self.root, args, receipt), [89, 95])
