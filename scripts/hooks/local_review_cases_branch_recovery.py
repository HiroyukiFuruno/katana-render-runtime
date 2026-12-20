from __future__ import annotations

import json
import os
import subprocess
import local_review
import local_review_state
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from local_review_contract import receipt_payload
from local_review_state import ReviewError, command
from local_review_cases_support import inputs, review, retained_context
from local_review_cases_repository import RepositoryFixture


class BranchRecoveryTest(RepositoryFixture):
    def test_receipt_only_issue_and_requirements_recovery_validates_original_review(self) -> None:
        requirement = self.root / "requirements.md"
        requirement.write_text("receipt-only requirements\n")
        self.commit("add retained requirements fixture")
        root = self.root.resolve()
        value = inputs()
        value["requirements"] = local_review_state.requirements_context(root, "requirements.md")
        result = review(value)
        receipt = self.root / "tmp" / "receipt.json"
        receipt.parent.mkdir(exist_ok=True)
        reviewed_head_sha = command(["git", "rev-parse", "HEAD"], root).strip()
        receipt.write_text(json.dumps(receipt_payload(value, result, reviewed_head_sha)))
        sidecar = receipt.with_suffix(".review.json")
        sidecar.write_text(json.dumps(result))
        (receipt.parent / "last-input-context.json").write_text(json.dumps({
            **retained_context(
                value, reviewed_head_sha,
                command(["git", "symbolic-ref", "--short", "HEAD"], root).strip(),
            )
        }))
        run_args = Namespace(issue=[], base=self.base, requirements=None, receipt="tmp/receipt.json",
                                   check_receipt=False, print_input=False)
        requirements_args = Namespace(requirements=None)

        def git_command(arguments: list[str], root: Path) -> str:
            return subprocess.run(arguments, cwd=root, check=True, capture_output=True, text=True).stdout

        with patch.dict(os.environ, {}, clear=True), \
                patch.object(local_review, "command", side_effect=git_command), \
                patch.object(local_review, "repository_root", return_value=root), \
                patch.object(local_review, "cache_path", return_value=receipt), \
                patch.object(local_review, "build_inputs", return_value=value), \
                patch.object(local_review, "invoke_review") as invoke:
            self.assertEqual(local_review.issue_numbers(self.root, run_args, receipt), [89])
            self.assertEqual(local_review.requirements_path(root, requirements_args, receipt, [89]),
                             "requirements.md")
            self.assertEqual(local_review.run(run_args), 0)
            invoke.assert_not_called()

        for label, original in (("missing", None), ("corrupt", "{"),
                                ("mismatch", json.dumps({**result, "summary": "changed"}))):
            with self.subTest(original=label), \
                    patch.dict(os.environ, {}, clear=True), \
                    patch.object(local_review, "command", side_effect=git_command), \
                    patch.object(local_review, "repository_root", return_value=root), \
                    patch.object(local_review, "cache_path", return_value=receipt), \
                    patch.object(local_review, "build_inputs", return_value=value), \
                    patch.object(local_review, "invoke_review") as invoke:
                if original is None:
                    sidecar.unlink(missing_ok=True)
                else:
                    sidecar.write_text(original)
                with self.assertRaises((OSError, ReviewError)):
                    local_review.issue_numbers(self.root, run_args, receipt)
                with self.assertRaises((OSError, ReviewError)):
                    local_review.requirements_path(root, requirements_args, receipt, [89])
                with self.assertRaises((OSError, ReviewError)):
                    local_review.run(run_args)
                invoke.assert_not_called()

    def test_retained_diagnostic_issue_is_rejected_after_real_branch_switch(self) -> None:
        command(["git", "switch", "-c", "release/diagnostic-a"], self.root)
        (self.root / "example.py").write_text("failed review input\n")
        requirement = self.root / "requirements.md"
        requirement.write_text("same task requirement\n")
        self.commit("failed review without Refs")
        value = inputs()
        root = self.root.resolve()
        value["requirements"] = local_review_state.requirements_context(root, "requirements.md")
        receipt = self.root / "tmp" / "receipt.json"
        receipt.parent.mkdir(exist_ok=True)
        (receipt.parent / "last-input.json").write_text(json.dumps(value))
        (receipt.parent / "last-review.json").write_text(json.dumps(review(value)))
        (receipt.parent / "last-input-context.json").write_text(json.dumps({
            **retained_context(
                value, command(["git", "rev-parse", "HEAD"], root).strip(), "release/diagnostic-a"
            )
        }))
        args = Namespace(issue=[], base=self.base)

        def git_command(arguments: list[str], root: Path) -> str:
            try:
                return subprocess.run(arguments, cwd=root, check=True, capture_output=True, text=True).stdout
            except subprocess.CalledProcessError as error:
                raise ReviewError(f"read-only command failed: {arguments[0]}") from error

        with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True), \
                patch.object(local_review, "command", side_effect=git_command):
            self.assertEqual(local_review.issue_numbers(root, args, receipt), [89])
            self.assertEqual(local_review.requirements_path(root, Namespace(requirements=None), receipt,
                                                            [89]), "requirements.md")
        (self.root / "example.py").write_text("same branch iterative fix\n")
        self.commit("iterative fix without Refs")
        with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True), \
                patch.object(local_review, "command", side_effect=git_command):
            self.assertEqual(local_review.issue_numbers(root, args, receipt), [89])
            self.assertEqual(local_review.requirements_path(root, Namespace(requirements=None), receipt,
                                                            [89]), "requirements.md")
        context_path = receipt.parent / "last-input-context.json"
        context = json.loads(context_path.read_text())
        context_path.unlink()
        self.assertIsNone(local_review.retained_inputs(receipt, root=root))
        with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True), \
                patch.object(local_review, "command", side_effect=git_command):
            with self.assertRaisesRegex(ReviewError, "set REVIEW_ISSUE or pass --issue"):
                local_review.issue_numbers(root, args, receipt)
        context_path.write_text(json.dumps(context))
        context["input_sha256"] = "0" * 64
        context_path.write_text(json.dumps(context))
        with patch.object(local_review, "command", side_effect=git_command):
            self.assertIsNone(local_review.retained_inputs(receipt, root=root))
        context = retained_context(value, context["reviewed_head_sha"], "release/diagnostic-a")
        context_path.write_text(json.dumps(context))
        reviewed_head_sha = command(["git", "rev-parse", "HEAD"], root).strip()
        payload = receipt_payload(value, review(value), reviewed_head_sha)
        receipt.write_text(json.dumps(payload))
        receipt.with_suffix(".review.json").write_text(json.dumps(payload["review"]))
        (receipt.parent / "last-input.json").unlink()
        (receipt.parent / "last-review.json").unlink()
        with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True), \
                patch.object(local_review, "command", side_effect=git_command):
            self.assertEqual(local_review.issue_numbers(root, args, receipt), [89])
            self.assertEqual(local_review.requirements_path(root, Namespace(requirements=None), receipt,
                                                            [89]), "requirements.md")

        command(["git", "switch", "--detach", "HEAD"], self.root)
        with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True), \
                patch.object(local_review, "command", side_effect=git_command):
            with self.assertRaisesRegex(ReviewError, "set REVIEW_ISSUE or pass --issue"):
                local_review.issue_numbers(root, args, receipt)
            self.assertIsNone(local_review.requirements_path(root, Namespace(requirements=None),
                                                             receipt, [89]))

        command(["git", "switch", "release/diagnostic-a"], self.root)

        command(["git", "switch", "-c", "release/unrelated-b", self.base], self.root)
        (self.root / "example.py").write_text("unrelated branch\n")
        self.commit("ordinary check without Refs")

        with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True), \
                patch.object(local_review, "command", side_effect=git_command):
            with self.assertRaisesRegex(ReviewError, "receipt provenance rejected"):
                local_review.issue_numbers(root, args, receipt)
            with self.assertRaisesRegex(ReviewError, "receipt provenance rejected"):
                local_review.requirements_path(root, Namespace(requirements=None), receipt, [89])
            explicit = Namespace(issue=[120], base=self.base)
            self.assertEqual(local_review.issue_numbers(root, explicit, receipt), [120])
