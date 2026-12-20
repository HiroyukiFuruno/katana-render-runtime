from __future__ import annotations

import json

import run_parallel_checks as bridge
from local_review_state import ReviewError
from run_parallel_cases_fixture import HEAD, ROOT, MoonBridgeFixture, success_proof


class MoonReportTest(MoonBridgeFixture):
    def test_moon_nonzero_exit_is_forwarded_without_verification(self) -> None:
        result, calls, request, actual_calls = self.run_isolated(moon_return=23)
        self.assertEqual(result, 23)
        self.assertEqual(len(calls), 1)
        self.assertIsNone(request)
        self.assertEqual(actual_calls[0][0][-1], "--no-actions")

    def test_missing_report_is_rejected_after_zero_exit(self) -> None:
        result, calls, request, _ = self.run_isolated(report_text=None)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 1)
        self.assertIsNone(request)

    def test_malformed_and_duplicate_report_json_are_rejected(self) -> None:
        for report_text in ("{", '{"status":"completed","status":"interrupted"}'):
            with self.subTest(report_text=report_text):
                result, calls, request, _ = self.run_isolated(report_text=report_text)
                self.assertEqual(result, 1)
                self.assertEqual(len(calls), 1)
                self.assertIsNone(request)

    def test_unchanged_old_success_report_is_rejected(self) -> None:
        old_report = '{"status":"completed"}'
        result, calls, request, _ = self.run_isolated(
            report_text=old_report,
            prior_report=old_report,
        )
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 1)
        self.assertIsNone(request)

    def test_verifier_nonzero_and_mismatched_proof_are_not_success(self) -> None:
        failed, calls, _request, _ = self.run_isolated(verifier_return=31)
        self.assertEqual(failed, 31)
        self.assertEqual(len(calls), 2)

        wrong_proof = json.dumps(
            {
                "schema": 1,
                "status": "verified",
                "reportSha256": "0" * 64,
                "inputSha256": bridge._authority_sha256(ROOT),
                "head": HEAD,
                "startedNs": "1",
                "finishedNs": "2",
                "reportMtimeNs": "2",
            }
        )
        result, calls, _request, _ = self.run_isolated(verifier_stdout=wrong_proof)
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 2)

        input_sha256 = bridge._authority_sha256(ROOT)
        request: dict[str, object] = {
            "reportSha256": "1" * 64,
            "inputSha256Before": input_sha256,
            "headBefore": HEAD,
            "startedNs": "10",
            "finishedNs": "20",
            "reportMtimeNs": "15",
        }
        boolean_schema_proof = json.loads(success_proof(request))
        boolean_schema_proof["schema"] = True
        with self.assertRaises(ReviewError):
            bridge._validate_success_proof(
                json.dumps(boolean_schema_proof),
                str(request["reportSha256"]),
                input_sha256,
                str(request["headBefore"]),
                10,
                20,
                15,
            )

    def test_r22_interrupted_report_excerpt_requires_verifier_rejection(self) -> None:
        r22_report = json.dumps(
            {
                "status": "interrupted",
                "context": {
                    "affected": None,
                    "initialTargets": ["krr:fmt-check", "krr:source-static"],
                    "primaryTargets": ["krr:source-static", "krr:fmt-check"],
                    "passthroughArgs": [],
                    "targetStates": {"krr:duplication-check": {"state": "skipped"}},
                },
                "actions": [
                    {"node": {"action": "run-task", "params": {"target": target}}, "status": "skipped"}
                    for target in (
                        "krr:duplication-check",
                        "krr:html-harness-contract-check",
                        "krr:owned-validation-contract-check",
                        "krr:runtime-asset-check",
                        "krr:runtime-bundle-check",
                        "krr:biome",
                        "krr:python-lint",
                        "krr:python-typecheck",
                    )
                ],
            }
        )
        result, calls, request, _ = self.run_isolated(
            report_text=r22_report,
            verifier_return=1,
        )
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(request)
        assert request is not None
        self.assertIn('"status": "interrupted"', str(request["reportText"]))
