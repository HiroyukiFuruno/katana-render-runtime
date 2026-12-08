from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))

import merge_os_limited_fix as subject


BASE = "a" * 40
HEAD = "b" * 40


def valid_pr() -> dict[str, object]:
    return {
        "headRefName": "release/os-fix-v0.4.26-1",
        "baseRefName": "release/v0.4.26",
        "baseRefOid": BASE,
        "headRefOid": HEAD,
        "state": "OPEN",
        "isDraft": False,
        "isCrossRepository": False,
        "reviewDecision": "APPROVED",
    }


def valid_run() -> dict[str, object]:
    return {
        "event": "workflow_dispatch",
        "headBranch": "release/verify",
        "workflowName": "OS limited fix",
        "conclusion": "success",
    }


def valid_receipt() -> dict[str, object]:
    return {
        "base": BASE,
        "head": HEAD,
        "phase": "target",
        "os": "Darwin",
        "measured_lines": 1,
        "missed_lines": 0,
        "unmapped": [],
        "diff_coverage": 100,
    }


class MergeScenario:
    def __init__(self, changed_after_first_read: bool = False) -> None:
        self.changed_after_first_read = changed_after_first_read
        self.calls: list[tuple[str, ...]] = []
        self.pr_reads = 0

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        if args[:2] == ("pr", "view"):
            self.pr_reads += 1
            pr = valid_pr()
            if self.changed_after_first_read and self.pr_reads > 1:
                pr["headRefOid"] = "c" * 40
            return json.dumps(pr)
        if args[:2] == ("run", "view"):
            return json.dumps(valid_run())
        if args[:2] == ("run", "download"):
            directory = Path(args[args.index("--dir") + 1])
            (directory / "receipt.json").write_text(
                json.dumps(valid_receipt()), encoding="utf-8"
            )
            return ""
        if args[:2] == ("pr", "merge"):
            return ""
        raise AssertionError(f"unexpected gh call: {args}")


class ValidateTest(unittest.TestCase):
    def test_accepts_exact_versioned_pr_base_head_and_target_receipt(self) -> None:
        subject.validate(valid_pr(), valid_run(), valid_receipt(), "macos")

    def test_rejects_master_or_cross_repository_pr(self) -> None:
        master = valid_pr()
        master["baseRefName"] = "master"
        cross_repository = valid_pr()
        cross_repository["isCrossRepository"] = True
        for name, pr in (("master", master), ("cross repository", cross_repository)):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    subject.validate(pr, valid_run(), valid_receipt(), "macos")

    def test_rejects_non_manual_verify_run_or_unsuccessful_target(self) -> None:
        cases = ("event", "headBranch", "workflowName", "conclusion")
        for field in cases:
            run = valid_run()
            run[field] = "wrong"
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, "target verification"):
                    subject.validate(valid_pr(), run, valid_receipt(), "macos")

    def test_rejects_receipt_sha_os_and_coverage_mismatches(self) -> None:
        cases: tuple[tuple[str, str, object], ...] = (
            ("base", "base", "c" * 40),
            ("head", "head", "c" * 40),
            ("os", "os", "Linux"),
            ("phase", "phase", "source"),
            ("measured", "measured_lines", -1),
            ("missed", "missed_lines", 1),
            ("unmapped", "unmapped", ["line 1"]),
            ("diff coverage", "diff_coverage", 99),
        )
        for name, field, value in cases:
            receipt = valid_receipt()
            receipt[field] = value
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    subject.validate(valid_pr(), valid_run(), receipt, "macos")


class MergeTest(unittest.TestCase):
    def run_merge(self, apply: bool, changed_after_first_read: bool = False) -> tuple[
        MergeScenario, str
    ]:
        scenario = MergeScenario(changed_after_first_read)
        output = io.StringIO()
        with patch.object(subject, "gh", side_effect=scenario), patch.object(subject, "verify_review"), redirect_stdout(output):
            subject.merge("123", "456", "macos", apply)
        return scenario, output.getvalue()

    def test_dry_run_verifies_without_merging(self) -> None:
        scenario, output = self.run_merge(False)
        self.assertIn("verified", output)
        self.assertFalse(any(call[:2] == ("pr", "merge") for call in scenario.calls))

    def test_apply_merges_only_after_verified_head(self) -> None:
        scenario, output = self.run_merge(True)
        self.assertIn("merged", output)
        merge_calls = [call for call in scenario.calls if call[:2] == ("pr", "merge")]
        self.assertEqual(len(merge_calls), 1)
        self.assertIn("--match-head-commit", merge_calls[0])
        self.assertIn(HEAD, merge_calls[0])

    def test_rejects_head_changed_between_verification_and_apply(self) -> None:
        scenario = MergeScenario(changed_after_first_read=True)
        with patch.object(subject, "gh", side_effect=scenario), patch.object(subject, "verify_review"):
            with self.assertRaisesRegex(ValueError, "changed while checking"):
                subject.merge("123", "456", "macos", True)
        self.assertFalse(any(call[:2] == ("pr", "merge") for call in scenario.calls))

    def test_rejects_incomplete_review_before_merge(self) -> None:
        scenario = MergeScenario()
        with patch.object(subject, "gh", side_effect=scenario), patch.object(
            subject, "verify_review", side_effect=ValueError("review incomplete")
        ):
            with self.assertRaisesRegex(ValueError, "review incomplete"):
                subject.merge("123", "456", "macos", True)
        self.assertFalse(any(call[:2] == ("pr", "merge") for call in scenario.calls))


if __name__ == "__main__":
    unittest.main()
