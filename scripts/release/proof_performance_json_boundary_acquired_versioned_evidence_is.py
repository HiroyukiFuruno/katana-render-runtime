from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate


class PerformanceJsonBoundaryTestAcquiredVersionedEvidenceIsCases(unittest.TestCase):
    def test_acquired_versioned_evidence_is_revalidated_at_release_gate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "acquisition.json").write_text("{}")
            for flag, version, preceding in (
                ("--require-memory-policy-v5", "html-memory-v5", "html-memory-v4"),
                ("--require-current-memory-policy", "html-memory-v7", "html-memory-v6"),
            ):
                argv = ["verify_html_performance_evidence.py", "--repo", str(root),
                        "--evidence-dir", str(root), flag]
                attestation: JsonObject = {"kind": "owner-local-html-performance", "conditions": 84,
                                           "memoryPolicyVersion": version}
                for result, status in ((attestation, 0), ({**attestation, "conditions": 83}, 1),
                                       ({**attestation, "memoryPolicyVersion": preceding}, 1)):
                    with (self.subTest(result=result, flag=flag), patch.object(gate.sys, "argv", argv),
                          patch.object(gate.sys, "stdout", io.StringIO()),
                          patch.object(gate.sys, "stderr", io.StringIO()),
                          patch_evidence(gate, "acquire", return_value=result) as acquire):
                        self.assertEqual(gate.main(), status)
                        self.assertNotEqual(acquire.call_args.args[0], root)

    def test_cached_acquisition_is_reauthenticated_before_formal_gate_reuse(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            existing = root / "evidence"
            existing.mkdir()
            (existing / "acquisition.json").write_text("{}")
            result: JsonObject = {"head": "a" * 40}
            argv = ["verify_html_performance_evidence.py", "--repo", str(root),
                    "--evidence-dir", str(existing), "--repository", "owner/repo"]
            with patch.object(gate.sys, "argv", argv), \
                 patch.object(gate.sys, "stdout", io.StringIO()) as stdout, \
                 patch_evidence(gate, "acquire", return_value=result) as acquire, \
                 patch_evidence(gate, "verify") as local_verify:
                self.assertEqual(gate.main(), 0)
            self.assertEqual(json.loads(stdout.getvalue()), result)
            self.assertNotEqual(acquire.call_args.args[0], existing)
            self.assertEqual(acquire.call_args.args[1:3], (root, "owner/repo"))
            local_verify.assert_not_called()

    def test_local_acquisition_marker_is_reauthenticated_in_preflight(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            existing = root / "evidence"
            existing.mkdir()
            (existing / "acquisition.json").write_text('{"kind":"owner-local-html-performance"}')
            argv = ["verify_html_performance_evidence.py", "--repo", str(root),
                    "--evidence-dir", str(existing), "--repository", "owner/repo"]
            environment = {"GITHUB_JOB": "preflight", "GITHUB_EVENT_NAME": "pull_request"}
            with patch.object(gate.sys, "argv", argv), patch.dict(os.environ, environment), \
                 patch.object(gate.sys, "stdout", io.StringIO()), \
                 patch_evidence(gate, "acquire", return_value={"kind": "owner-local-html-performance"}) as acquire:
                self.assertEqual(gate.main(), 0)
            self.assertTrue(acquire.call_args.args[3])
            with patch.object(gate.sys, "argv", argv), patch.dict(os.environ, environment), \
                 patch.object(gate.sys, "stderr", io.StringIO()), \
                 patch_evidence(gate, "acquire", side_effect=ValueError("expired")):
                self.assertEqual(gate.main(), 1)

    def test_candidate_build_cli_emits_only_build_identity_pins(self) -> None:
        expected: JsonObject = {
            "binarySha256": "a" * 64,
            "sourceHead": "head",
            "sourceSnapshotSha256": "b" * 64,
            "lockSha256": "c" * 64,
            "buildArtifactSha256": "d" * 64,
            "cargoExecutableSha256": "e" * 64,
        }
        with patch.object(gate.sys, "argv", ["verify_html_performance_evidence.py", "--repo", ".",
                    "--evidence-dir", "bundle", "--candidate-build-proof", "build/candidate.json",
                    "--build-artifact-sha256", "f" * 64, "--bundle-manifest-sha256", "0" * 64]), \
             patch.object(gate.sys, "stdout", io.StringIO()) as stdout, \
             patch_evidence(gate, "validate_candidate_build_proof", return_value=expected) as verify:
            self.assertEqual(gate.main(), 0)
        verify.assert_called_once_with(Path("bundle"), Path(".").resolve(), "0" * 64,
                                       "build/candidate.json", "f" * 64)
        self.assertEqual(json.loads(stdout.getvalue()), expected)
        self.assertFalse({"accepted", "performancePassed", "htmlAccepted"} & set(json.loads(stdout.getvalue())))

    def test_public_verifier_rejects_diagnostic_html84_result(self) -> None:
        result: JsonObject = {
            "htmlStage90": {"acceptance": False, "fontIdentityEquivalence": "not-established"},
            "performanceNonregression": True,
        }
        with patch_evidence(gate, "_verify", return_value=result):
            with self.assertRaisesRegex(ValueError, "HTML84 visual acceptance is not established"):
                gate.verify(Path("bundle"), Path("repo"))

    def test_private_catalog_diagnostic_retains_false_acceptance(self) -> None:
        result: JsonObject = {
            "htmlStage90": {"acceptance": False, "fontIdentityEquivalence": "not-established"},
            "performanceNonregression": True,
        }
        with patch_evidence(gate, "_verify", return_value=result) as verify:
            self.assertIs(gate._verify_catalog_diagnostic(Path("bundle"), Path("repo")), result)
        verify.assert_called_once_with(
            Path("bundle"), Path("repo"), git_query=None,
            require_catalog=True, diagnostic_catalog=True,
        )

    def test_diagnostic_cli_reaches_catalog_diagnostic_verifier(self) -> None:
        result: JsonObject = {
            "htmlStage90": {"acceptance": False, "fontIdentityEquivalence": "not-established"},
            "performanceNonregression": True,
        }
        with patch.object(gate.sys, "argv", [
            "verify_html_performance_evidence.py", "--repo", "repo",
            "--evidence-dir", "bundle", "--diagnostic-only",
        ]), patch.object(gate.sys, "stdout", io.StringIO()) as stdout, \
             patch_evidence(gate, "_verify_catalog_diagnostic", return_value=result) as verify:
            self.assertEqual(gate.main(), 0)
        verify.assert_called_once_with(Path("bundle"), Path("repo"))
        self.assertEqual(json.loads(stdout.getvalue()), result)

    def test_formal_release_result_requires_visual_font_and_performance_acceptance(self) -> None:
        accepted: JsonObject = {
            "htmlStage90": {"acceptance": True, "fontIdentityEquivalence": "established"},
            "performanceNonregression": True,
        }
        gate._require_formal_release_result(accepted)
        rejected: tuple[tuple[str, object, str], ...] = (
            ("htmlStage90", {"acceptance": False, "fontIdentityEquivalence": "established"},
             "HTML84 visual acceptance"),
            ("htmlStage90", {"acceptance": True, "fontIdentityEquivalence": "not-established"},
             "same-font equivalence"),
            ("performanceNonregression", False, "performance non-regression"),
        )
        for key, value, message in rejected:
            with self.subTest(key=key, value=value):
                candidate = dict(accepted)
                candidate[key] = value
                with self.assertRaisesRegex(ValueError, message):
                    gate._require_formal_release_result(candidate)
