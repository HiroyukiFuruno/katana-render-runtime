from __future__ import annotations

import json
import os
import local_review
import local_review_state
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from typing import Any
from local_review_state import ReviewError, command
from local_review_cases_support import local_rtk_fixture, inputs, review, retained_context
from local_review_cases_repository import RepositoryFixture


class RetryAncestryTest(RepositoryFixture):
    def failed_review_fixture(
        self, verdict: str | None = "FAIL"
    ) -> tuple[Path, dict[str, Any], Path, str]:
        command(["git", "switch", "-c", "release/retry"], self.root)
        (self.root / "requirements.md").write_text("required behavior\n")
        self.commit("failed review input without issue reference")
        root = self.root.resolve()
        value = inputs()
        value["requirements"] = local_review_state.requirements_context(root, "requirements.md")
        result = review(value)
        if verdict is not None:
            result["verdict"] = verdict
        receipt = self.root / "tmp" / "receipt.json"
        receipt.parent.mkdir()
        (receipt.parent / "last-input.json").write_text(json.dumps(value))
        (receipt.parent / "last-review.json").write_text(json.dumps(result))
        reviewed_head = command(["git", "rev-parse", "HEAD"], root).strip()
        (receipt.parent / "last-input-context.json").write_text(
            json.dumps(retained_context(value, reviewed_head, "release/retry"))
        )
        return root, value, receipt, reviewed_head

    def test_failed_review_context_reuses_issue_and_requirements_for_descendant_fix(self) -> None:
        root, value, receipt, _reviewed_head = self.failed_review_fixture()
        args = Namespace(issue=[], base=self.base, requirements=None)
        with local_rtk_fixture({"PATH": os.environ["PATH"]}):
            self.assertEqual(local_review.issue_numbers(root, args, receipt), [89])
            self.assertEqual(
                local_review.requirements_path(root, args, receipt, [89]), "requirements.md"
            )

        (self.root / "example.py").write_text("descendant fix\n")
        self.commit("fix failed review without issue reference")
        with local_rtk_fixture({"PATH": os.environ["PATH"]}):
            self.assertEqual(local_review.issue_numbers(root, args, receipt), [89])
            self.assertEqual(
                local_review.requirements_path(root, args, receipt, [89]), "requirements.md"
            )

    def test_failed_review_context_rejects_unrelated_history_with_same_branch_name(self) -> None:
        root, _value, receipt, _reviewed_head = self.failed_review_fixture()

        command(["git", "switch", "--orphan", "independent-history"], self.root)
        (self.root / "example.py").write_text("independent root\n")
        self.commit("independent root without issue reference")
        command(["git", "branch", "-D", "release/retry"], self.root)
        command(["git", "branch", "-m", "release/retry"], self.root)
        self.assertEqual(local_review.branch_identity(root), "release/retry")
        args = Namespace(issue=[], base=self.base, requirements=None)
        with local_rtk_fixture({"PATH": os.environ["PATH"]}):
            self.assertIsNone(local_review.retained_inputs(receipt, root=root))
            with self.assertRaisesRegex(ReviewError, "set REVIEW_ISSUE or pass --issue"):
                local_review.issue_numbers(root, args, receipt)
            self.assertIsNone(local_review.requirements_path(root, args, receipt, [89]))

    def test_failed_review_context_is_rejected_when_selected_base_contains_reviewed_head(self) -> None:
        root, _value, receipt, reviewed_head = self.failed_review_fixture()
        args = Namespace(issue=[], base="master", requirements=None)
        with local_rtk_fixture({"PATH": os.environ["PATH"]}):
            self.assertEqual(local_review.issue_numbers(root, args, receipt), [89])
        real_command = command
        def fail_base_observation(arguments: list[str], command_root: Path) -> str:
            if arguments == ["git", "merge-base", reviewed_head, "master"]:
                raise ReviewError("base observation failed")
            return real_command(arguments, command_root)
        with patch("local_review.command", side_effect=fail_base_observation):
            self.assertIsNone(local_review.retained_inputs(receipt, root=root, base="master"))

        command(["git", "switch", "master"], self.root)
        command(["git", "merge", "--no-edit", "release/retry"], self.root)
        command(["git", "switch", "release/retry"], self.root)
        (self.root / "unrelated.py").write_text("unrelated descendant\n")
        self.commit("unrelated descendant after base absorbed failed task")
        with local_rtk_fixture({"PATH": os.environ["PATH"]}):
            self.assertIsNone(local_review.retained_inputs(receipt, root=root, base="master"))
            with self.assertRaisesRegex(ReviewError, "set REVIEW_ISSUE or pass --issue"):
                local_review.issue_numbers(root, args, receipt)
            self.assertIsNone(local_review.requirements_path(root, args, receipt, [89]))

    def test_failed_review_context_fails_closed_for_legacy_missing_unknown_and_mutated_head(self) -> None:
        root, value, receipt, reviewed_head = self.failed_review_fixture(verdict=None)
        context_path = receipt.parent / "last-input-context.json"
        valid = retained_context(value, reviewed_head, "release/retry")
        for label, context in (
            ("legacy", {key: valid[key] for key in ("schema", "branch", "input_sha256")}),
            ("missing", None),
            ("unknown head", retained_context(value, "0" * 40, "release/retry")),
            ("mutated head", {**valid, "reviewed_head_sha": self.base}),
        ):
            with self.subTest(context=label):
                if context is None:
                    context_path.unlink(missing_ok=True)
                else:
                    context_path.write_text(json.dumps(context))
                with patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True):
                    self.assertIsNone(local_review.retained_inputs(receipt, root=root))
