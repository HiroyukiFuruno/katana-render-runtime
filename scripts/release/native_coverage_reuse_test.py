from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import cast

from ci_contract_workflow import expanded_ci, legacy_ci
import native_coverage_reuse as coverage_reuse
from native_coverage_reuse_fixture import CoverageReuseCase


class NativeCoverageReuseTests(CoverageReuseCase):
    def test_attestation_command_binds_protected_source_and_immutable_subject(self) -> None:
        immutable = self.output / "immutable-manifest.json"
        immutable.write_bytes(self.manifest_path.read_bytes())
        immutable.chmod(0o400)
        command = coverage_reuse._attestation_command(
            immutable, "owner/repository", self.tested_sha,
            cast(str, self.context["workflowSha"]), "refs/heads/master")
        self.assertEqual(command[:4], ["gh", "attestation", "verify", str(immutable)])
        self.assertIn("owner/repository/.github/workflows/test-and-build.yml", command)
        self.assertIn(cast(str, self.context["workflowSha"]), command)
        self.assertIn(self.tested_sha, command)
        self.assertIn("refs/heads/master", command)
        self.assertIn("--deny-self-hosted-runners", command)
        self.assertEqual(immutable.stat().st_mode & 0o777, 0o400)

    def test_attestation_output_requires_documented_verification_result_shape(self) -> None:
        statement: dict[str, object] = {
            "subject": [{"name": "manifest.json", "digest": {"sha256": "a" * 64}}],
            "predicateType": "https://slsa.dev/provenance/v1",
            "predicate": {},
        }
        def row(attestation: object = {"bundle": {}}, signature: object = {"certificate": {}},
                timestamps: object = (), statement_value: object = statement) -> dict[str, object]:
            return {"attestation": attestation, "verificationResult": {
                "signature": signature, "verifiedTimestamps": timestamps, "statement": statement_value}}

        verified_row = row()
        encoded_row = json.loads(json.dumps([verified_row]))
        self.assertEqual(coverage_reuse._parse_attestation_output(json.dumps([verified_row])), encoded_row)
        malformed_rows: tuple[object, ...] = (
            {"verified": True},
            row(attestation={}),
            row(signature={}),
            row(timestamps="unverified"),
            row(timestamps=[None]),
            row(statement_value={"subject": [], "predicateType": "x", "predicate": {}}),
            row(statement_value={"subject": [None], "predicateType": "x", "predicate": {}}),
            row(statement_value={"subject": statement["subject"], "predicateType": "", "predicate": {}}),
        )
        for malformed in ("", "{}", "[]", "null", json.dumps([None]),
                          *(json.dumps([row]) for row in malformed_rows)):
            with self.subTest(malformed=malformed), self.assertRaises(
                    coverage_reuse.CoverageReuseError):
                coverage_reuse._parse_attestation_output(malformed)

    def test_cache_verification_fails_closed_on_ref_or_context_drift(self) -> None:
        rejected_ref = self._invoke_cache_verification("refs/heads/feature")
        self.assertEqual(rejected_ref.returncode, 1)
        self.context["testedSha"] = "c" * 40
        self.context_path.write_text(json.dumps(self.context), encoding="utf-8")
        rejected_context = self._invoke_cache_verification("refs/heads/master")
        self.assertEqual(rejected_context.returncode, 1)

    def test_cache_verification_uses_immutable_snapshot_and_rejects_snapshot_change(self) -> None:
        original = coverage_reuse._snapshot_manifest(self.manifest_path)
        with tempfile.TemporaryDirectory(dir=self.output) as temporary:
            copy = coverage_reuse._immutable_copy(Path(temporary), original)
            self.assertEqual(copy.read_bytes(), original)
            self.assertEqual(copy.stat().st_mode & 0o777, 0o400)
            self.manifest_path.write_bytes(b"changed")
            self.assertEqual(copy.read_bytes(), original)
            copy.chmod(0o600)
            with self.assertRaises(coverage_reuse.CoverageReuseError):
                coverage_reuse._assert_copy_unchanged(copy, original)
            copy.write_bytes(original + b" ")
            copy.chmod(0o400)
            with self.assertRaises(coverage_reuse.CoverageReuseError):
                coverage_reuse._assert_copy_unchanged(copy, original)

    def test_fresh_seed_binds_run_context_manifest_and_exact_cache_key(self) -> None:
        key_path = self._write_current_cache_key()
        status_path = self._write_seed_status(True)
        result = self._invoke_seed_verification(key_path, status_path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["eligible"])
        key_path.write_text("0" * 64, encoding="ascii")
        mismatch = self._invoke_seed_verification(key_path, status_path)
        self.assertEqual(mismatch.returncode, 1)

    def test_fresh_seed_installs_the_validated_bytes_as_a_new_read_only_cache_file(self) -> None:
        key_path = self._write_current_cache_key()
        status_path = self._write_seed_status(True)
        cache_output = Path("tmp/quality/native-coverage-cache/manifest.json")
        result = self._invoke("verify-seed", "--repo", str(self.root), "--manifest",
                              str(self.manifest_path), "--context", str(self.context_path),
                              "--cache-key", str(key_path), "--status", str(status_path),
                              "--tested-sha", self.tested_sha, "--workflow-sha",
                              cast(str, self.context["workflowSha"]), "--run-id", "123",
                              "--run-attempt", "2", "--cache-output", str(cache_output))
        self.assertEqual(result.returncode, 0, result.stderr)
        installed = self.root / cache_output
        self.assertEqual(installed.read_bytes(), self.manifest_path.read_bytes())
        self.assertEqual(installed.stat().st_mode & 0o777, 0o400)
        collision = self._invoke("verify-seed", "--repo", str(self.root), "--manifest",
                                 str(self.manifest_path), "--context", str(self.context_path),
                                 "--cache-key", str(key_path), "--status", str(status_path),
                                 "--tested-sha", self.tested_sha, "--workflow-sha",
                                 cast(str, self.context["workflowSha"]), "--run-id", "123",
                                 "--run-attempt", "2", "--cache-output", str(cache_output))
        self.assertEqual(collision.returncode, 1)

    def test_cache_hit_is_never_eligible_for_attestation_seed(self) -> None:
        key_path = self.output / "cache-key.txt"
        key_path.write_text("0" * 64, encoding="ascii")
        status_path = self._write_seed_status(False)
        result = self._invoke_seed_verification(key_path, status_path)
        self.assertEqual(result.returncode, 1)

    def test_workflow_runs_fresh_coverage_without_master_cache_signing(self) -> None:
        self.check_fresh_coverage(legacy_ci(), legacy=True)
        self.check_fresh_coverage(expanded_ci(), legacy=False)

    def check_fresh_coverage(self, workflow: str, *, legacy: bool) -> None:
        test_job_start = workflow.index("\n  test:")
        paired_start = workflow.index("\n  paired-performance:")
        test_job = workflow[test_job_start:paired_start]
        if legacy:
            self.assertIn("attestations: read", test_job)
        else:
            self.assertNotIn("attestations:", workflow)
            self.assertNotIn("id-token:", workflow)
        self.assertNotIn("attestations: write", test_job)
        self.assertNotIn("id-token: write", test_job)
        self.assertNotIn("sign-native-coverage-cache:", workflow)
        self.assertNotIn("native-coverage-cache", test_job)
        self.assertIn("github.event_name == 'workflow_dispatch' && github.ref != 'refs/heads/master'", test_job)
        self.assertIn("if: matrix.os == 'ubuntu-latest'", test_job)
        coverage_start = test_job.index("- name: Run coverage")
        coverage_end = test_job.index("- name: Diagnose coverage failure")
        coverage_step = test_job[coverage_start:coverage_end]
        if legacy:
            self.assertIn("id: coverage", coverage_step)
        else:
            self.assertIn("timeout-minutes: 45", coverage_step)
        self.assertIn("just coverage", coverage_step)
        self.assertNotIn("cache_verify.outputs.verified", coverage_step)
        self.assertNotIn("actions/cache/restore@", test_job)
        self.assertNotIn("actions/cache/save@", test_job)


if __name__ == "__main__":
    unittest.main()
