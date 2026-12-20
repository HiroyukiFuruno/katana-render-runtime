from __future__ import annotations

import copy
import io
import os
import unittest
import local_review
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from local_review_contract import CHECKS, receipt_payload, validate_receipt
from local_review_state import ReviewError, digest, strict_json
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review


class ReceiptContractTest(unittest.TestCase):
    def test_v2_provenance_is_integrity_bound_and_rejects_legacy_or_invalid_sha(self) -> None:
        value = inputs()
        result = review(value)
        receipt = receipt_payload(value, result, TEST_REVIEWED_HEAD_SHA)
        self.assertEqual(receipt["schema"], 2)
        self.assertEqual(local_review.json_object(receipt["provenance"], "fixture receipt provenance")["reviewed_head_sha"], TEST_REVIEWED_HEAD_SHA)
        validate_receipt(receipt, value)

        changed = copy.deepcopy(receipt)
        local_review.json_object(changed["provenance"], "fixture receipt provenance")["reviewed_head_sha"] = "e" * 40
        with self.assertRaisesRegex(ReviewError, "integrity"):
            validate_receipt(changed, value)

        legacy_payload = {"schema": 1, "inputs": value, "review": result}
        legacy = {**legacy_payload, "sha256": digest(legacy_payload)}
        with self.assertRaisesRegex(ReviewError, "fields|schema"):
            validate_receipt(legacy, value)

        for invalid_sha in ("a" * 39, "a" * 41, "g" * 40, "A" * 40, "a" * 63):
            with self.subTest(invalid_sha=invalid_sha), self.assertRaisesRegex(ReviewError, "reviewed HEAD SHA"):
                receipt_payload(value, result, invalid_sha)
        sha256_receipt = receipt_payload(value, result, "a" * 64)
        self.assertEqual(validate_receipt(sha256_receipt, value)["verdict"], "PASS")

    def test_changed_source_invalidates_old_receipt(self) -> None:
        before = inputs()
        receipt = receipt_payload(before, review(before), TEST_REVIEWED_HEAD_SHA)
        after = copy.deepcopy(before)
        after["source"]["files"]["example.py"]["sha256"] = "e" * 64
        with self.assertRaisesRegex(ReviewError, "another input|stale"):
            validate_receipt(receipt, after)

    def test_receipt_integrity_rejects_modified_verdict(self) -> None:
        value = inputs()
        receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)
        local_review.json_object(receipt["review"], "fixture receipt review")["summary"] = "changed after review"
        with self.assertRaisesRegex(ReviewError, "integrity"):
            validate_receipt(receipt, value)

    def test_changed_base_issue_model_schema_or_requirements_invalidates_receipt(self) -> None:
        value = inputs()
        receipt = receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA)
        for key, replacement in [("model", "other"), ("reasoning", "low"),
                                 ("schema_sha256", "f" * 64), ("requirements", "changed")]:
            with self.subTest(key=key):
                changed = {**value, key: replacement}
                with self.assertRaisesRegex(ReviewError, "another input"):
                    validate_receipt(receipt, changed)
        for key in ("source", "issues"):
            changed = copy.deepcopy(value)
            if key == "source":
                changed[key]["base_sha"] = "f" * 40
            else:
                changed[key][0]["body_sha256"] = "f" * 64
            with self.assertRaisesRegex(ReviewError, "another input"):
                validate_receipt(receipt, changed)

    def test_unverified_or_missing_assertion_oracle_rejects_pass(self) -> None:
        value = inputs()
        for missing in (True, False):
            result = review(value)
            if missing:
                del result["checks"]["specification_and_assertion_oracle"]
            else:
                result["checks"]["specification_and_assertion_oracle"]["result"] = "blocked"
            with self.assertRaises(ReviewError):
                validate_receipt(receipt_payload(value, result, TEST_REVIEWED_HEAD_SHA), value)

    def test_priority_triage_blocks_relevant_findings_and_requires_acceptance(self) -> None:
        value = inputs()
        for priority in ("P0", "P1", "P2", "P3"):
            result = review(value)
            result["findings"] = [{"priority": priority, "blocking": True, "status": "open",
                                  "title": "wrong assertion", "reason": "violates requirement",
                                  "evidence": result["checks"][CHECKS[0]]["evidence"]}]
            with self.subTest(priority=priority), self.assertRaisesRegex(ReviewError, "blocking"):
                validate_receipt(receipt_payload(value, result, TEST_REVIEWED_HEAD_SHA), value)
        result["findings"][0].update(priority="P2", blocking=False, status="accepted",
                                       reason="unrelated to the requirement and compatibility")
        validate_receipt(receipt_payload(value, result, TEST_REVIEWED_HEAD_SHA), value)
        result["findings"][0]["reason"] = ""
        with self.assertRaises(ReviewError):
            validate_receipt(receipt_payload(value, result, TEST_REVIEWED_HEAD_SHA), value)

    def test_pending_later_gates_are_allowed_but_not_a_fake_quality_pass(self) -> None:
        value = inputs()
        validate_receipt(receipt_payload(value, review(value), TEST_REVIEWED_HEAD_SHA), value)
        result = review(value)
        result["full_quality_gate"] = "passed"
        with self.assertRaises(ReviewError):
            validate_receipt(receipt_payload(value, result, TEST_REVIEWED_HEAD_SHA), value)

    def test_json_duplicate_fields_are_rejected(self) -> None:
        with self.assertRaisesRegex(ReviewError, "duplicate"):
            strict_json('{"verdict":"FAIL","verdict":"PASS"}')

    def test_print_input_escapes_surrogate_git_paths(self) -> None:
        value = {"source": {"files": {"bad\udcff": {"kind": "deleted"}}}}
        args = Namespace(issue=[89], base="HEAD", requirements=None,
                               receipt="tmp/receipt.json", print_input=True, check_receipt=False)
        output = io.StringIO()
        root = Path.cwd()
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(output), \
                patch.object(local_review, "repository_root", return_value=root), \
                patch.object(local_review, "cache_path", return_value=root / "tmp/receipt.json"), \
                patch.object(local_review, "issue_numbers", return_value=[89]), \
                patch.object(local_review, "requirements_path", return_value=None), \
                patch.object(local_review, "build_inputs", return_value=value):
            self.assertEqual(local_review.run(args), 0)
        encoded = output.getvalue().encode("ascii")
        self.assertIn(b"bad\\udcff", encoded)
