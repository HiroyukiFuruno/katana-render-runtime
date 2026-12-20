from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from typing import cast
from unittest.mock import patch
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate


class MemoryPolicyCliTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.arguments = ["verify_html_performance_evidence.py", "--repo", str(self.root),
                          "--evidence-dir", str(self.root)]

    def verify_cli(self, result: JsonObject, *extra: str) -> int:
        with patch.object(gate.sys, "argv", [*self.arguments, *extra]), \
             patch_evidence(gate, "verify", return_value=result), \
             patch.object(gate.sys, "stdout", new_callable=io.StringIO), \
             patch.object(gate.sys, "stderr", new_callable=io.StringIO):
            return cast(int, gate.main())

    def test_v2_requirement_preserves_unflagged_v1_and_rejects_invalid_summaries(self) -> None:
        valid: JsonObject = {"memoryPolicyVersion": "html-memory-v2", "retainedMemoryConditions": 84}
        self.assertEqual(self.verify_cli({}), 0)
        self.assertEqual(self.verify_cli(valid, "--require-memory-policy-v2"), 0)
        for result in ({}, {**valid, "retainedMemoryConditions": 83},
                       {**valid, "retainedMemoryConditions": True},
                       {**valid, "memoryPolicyVersion": "unknown"}):
            with self.subTest(result=result):
                self.assertEqual(self.verify_cli(result, "--require-memory-policy-v2"), 1)

    def test_v3_requirement_needs_all_assessments(self) -> None:
        valid: JsonObject = {"memoryPolicyVersion": "html-memory-v3",
                             "retainedMemoryConditions": 84,
                             "memoryPolicyAssessments": [{} for _ in range(84)]}
        self.assertEqual(self.verify_cli(valid, "--require-memory-policy-v3"), 0)
        for result in ({}, {**valid, "retainedMemoryConditions": 83},
                       {**valid, "memoryPolicyAssessments": [{} for _ in range(83)]},
                       {**valid, "memoryPolicyVersion": "html-memory-v2"}):
            with self.subTest(result=result):
                self.assertEqual(self.verify_cli(result, "--require-memory-policy-v3"), 1)
        self.assertEqual(self.verify_cli(valid, "--require-memory-policy-v2",
                                         "--require-memory-policy-v3"), 1)

    def test_v4_and_v5_require_all_assessments(self) -> None:
        for version in (4, 5):
            flag = f"--require-memory-policy-v{version}"
            valid: JsonObject = {"memoryPolicyVersion": f"html-memory-v{version}",
                                 "retainedMemoryConditions": 84,
                                 "memoryPolicyAssessments": [{} for _ in range(84)]}
            self.assertEqual(self.verify_cli(valid, flag), 0)
            for result in ({}, {**valid, "retainedMemoryConditions": 83},
                           {**valid, "memoryPolicyVersion": f"html-memory-v{version - 1}"}):
                with self.subTest(version=version, result=result):
                    self.assertEqual(self.verify_cli(result, flag), 1)
            self.assertEqual(self.verify_cli(valid, "--require-memory-policy-v3", flag), 1)

    def test_v2_rejects_diagnostic_build_and_acquisition_modes(self) -> None:
        for arguments in (("--diagnostic-only",), ("--acquire",),
                          ("--acquire-current-producer",),
                          ("--candidate-build-proof", "proof"),
                          ("--build-artifact-sha256", "a" * 64),
                          ("--bundle-manifest-sha256", "b" * 64)):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.verify_cli({}, "--require-memory-policy-v2", *arguments), 1)
        (self.root / "acquisition.json").write_text("{}")
        self.assertEqual(self.verify_cli({}, "--require-memory-policy-v2"), 1)

    def test_v2_requires_authenticated_measured_result_for_reuse(self) -> None:
        valid: JsonObject = {"memoryPolicyVersion": "html-memory-v2", "retainedMemoryConditions": 84}
        rows = [({"reuseEligibility": True, "measuredResult": valid}, 0),
                ({"reuseEligibility": True, "measuredResult": {}}, 1),
                ({"reuseEligibility": False, "measuredResult": valid}, 1),
                ({"reuseEligibility": True, **valid}, 1)]
        for payload, expected in rows:
            with self.subTest(payload=payload), \
                 patch.object(gate.sys, "argv", [*self.arguments, "--require-memory-policy-v2",
                                                  "--reuse-request", str(self.root / "request")]), \
                 patch("html_performance_source_reuse_cli.verify_reuse_request", return_value=payload), \
                 patch.object(gate.sys, "stdout", new_callable=io.StringIO), \
                 patch.object(gate.sys, "stderr", new_callable=io.StringIO):
                self.assertEqual(gate.main(), expected)
        (self.root / "reuse-request.json").write_text("{}")
        for measured, expected in ((valid, 0), ({}, 1)):
            payload = {"reuseEligibility": True, "measuredResult": measured}
            with self.subTest(automatic_reuse=measured), \
                 patch.object(gate.sys, "argv", [*self.arguments, "--require-memory-policy-v2"]), \
                 patch("html_performance_source_reuse_cli.verify_reuse_request", return_value=payload), \
                 patch.object(gate.sys, "stdout", new_callable=io.StringIO), \
                 patch.object(gate.sys, "stderr", new_callable=io.StringIO):
                self.assertEqual(gate.main(), expected)
