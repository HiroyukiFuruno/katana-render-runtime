from __future__ import annotations

import io
import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch
import html_performance_host_load_validation as host_load_validation
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_object_at


class PerformanceEvidenceTestCatalogSummaryRejectsMutatedCases(PerformanceEvidenceTestFixture):
    def test_catalog_summary_rejects_mutated_72_12_sample_and_phase_totals(self) -> None:
        mutations = (
            ("candidateSamples", 2_099),
            ("sampleRecords", 3_899),
            ("phaseRecords", 23_399),
        )
        for field, value in mutations:
            with self.subTest(field=field):
                bundle, summaries = self._summary_validation_fixture(field=field, value=value)
                with (patch_evidence(gate, "validate_attempt", side_effect=summaries),
                      patch("html_performance_host_load_validation.verify_catalog_host_load")):
                    with self.assertRaisesRegex(
                        ValueError, "catalog candidate/sample/phase totals differ",
                    ):
                        gate._verify(
                            self.bundle, self.root, require_catalog=False,
                            diagnostic_catalog=True,
                        )

    def test_current_harness_lock_matches_explicit_pin(self) -> None:
        fixture_lock = Path(__file__).resolve().parents[1] / "html/performance-harness/Cargo.lock"
        self.assertEqual(gate.sha256(fixture_lock), gate.LOCK_SHA)
        host_load_validation.require_current_cpu_observer_sources(Path(__file__).resolve().parents[2])

    def test_formal_verification_rejects_real_git_replace_refs(self) -> None:
        gate._verify_legacy_diagnostic(self.bundle, self.root)
        original = gate.git(self.root, "rev-parse", "HEAD").strip()
        source = self.root / "source.rs"
        source.write_text("fn main() { println!(\"replacement\"); }\n")
        subprocess.run(["git", "-C", str(self.root), "add", str(source)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Unit", "-c",
                        "user.email=unit@example.invalid", "commit", "-qm", "replacement"], check=True)
        replacement = gate.git(self.root, "rev-parse", "HEAD").strip()
        subprocess.run(["git", "-C", str(self.root), "replace", original, replacement], check=True)
        with self.assertRaisesRegex(ValueError, "Git replacement refs"):
            gate._verify_legacy_diagnostic(self.bundle, self.root)

    def test_tampered_harness_lock_is_rejected(self) -> None:
        lock_path = self.root / gate.HARNESS_ROOT / "Cargo.lock"
        with patch_evidence(gate, "LOCK_SHA", "0" * 64):
            with self.assertRaisesRegex(ValueError, "harness lock differs"):
                gate._verify_legacy_diagnostic(self.bundle, self.root)

        lock_path.write_bytes(lock_path.read_bytes() + b"\n# tampered\n")
        with self.assertRaisesRegex(
            ValueError, "release source is dirty or untracked"
        ):
            gate._verify_legacy_diagnostic(self.bundle, self.root)

    def test_equal_all_three_viewports_pass_with_diagnostic_acceptance_false(self) -> None:
        self.assertEqual(gate._verify_legacy_diagnostic(self.bundle, self.root)["checks"], 60)

    def test_formal_verifier_rejects_legacy_three_viewport_bundle(self) -> None:
        with patch.object(gate.sys, "argv", [
            "verify_html_performance_evidence.py",
            "--repo", str(self.root),
            "--evidence-dir", str(self.bundle),
        ]), patch.object(gate.sys, "stderr", io.StringIO()) as stderr:
            self.assertEqual(gate.main(), 1)
        self.assertIn("formal HTML performance requires all 84 catalog conditions",
                      stderr.getvalue())

    def test_partial_epoch_source_requires_matching_independent_build_proofs(self) -> None:
        from html_performance_source_reuse import SourceReuseContext

        old_expected = gate.read_json(self.expected_paths[0])
        bundle = gate.Bundle(self.bundle)
        history = self.root / "docs/performance/html-performance-history.json"
        history.write_text("changed documentation\n")
        subprocess.run(["git", "-C", str(self.root), "add", str(history)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Unit", "-c",
                        "user.email=unit@example.invalid", "commit", "-qm", "docs"], check=True)
        current_head = gate.git(self.root, "rev-parse", "HEAD").strip()
        current_bundle = Path(self.temp.name) / "v3-current-build"
        shutil.copytree(self.bundle, current_bundle)
        manifest_path = current_bundle / "bundle.json"
        manifest = gate.read_json(manifest_path)
        manifest["head"] = current_head
        manifest_path.write_text(json.dumps(manifest, sort_keys=True))
        proof = gate.PartialEpochCurrentBuild(
            current_bundle, gate.sha256(manifest_path), "common/candidate-build.json",
            gate.sha256(current_bundle / "common/candidate-build.json"),
        )
        old_arm = json_object_at(old_expected, "arms", "candidate")
        common: JsonObject = {key: "fixture" for key in (
            "cargoExecutableSha256", "rustcExecutableSha256", "buildEnvironmentSha256",
            "toolVersions", "cargoConfigPins", "cargoLauncher", "rustcLauncher", "guardPython")}
        common["toolVersions"] = {"rustc": "rustc 1.97\nrelease", "cargo": "cargo 1.97\nrelease"}
        old_proof: JsonObject = {**common, "head": self.head,
            "binarySha256": old_arm["binary_sha256"], "lockSha256": old_arm["lock_sha256"],
            "sourceSnapshotSha256": old_arm["source_snapshot_sha256"]}
        current_proof: JsonObject = {**common, "head": current_head,
            "binarySha256": old_arm["binary_sha256"], "lockSha256": old_arm["lock_sha256"]}
        with patch_evidence(gate, "_validate_build_proof", side_effect=[current_proof, old_proof]) as checked:
            context = gate._verified_partial_epoch_source(bundle, self.root, old_expected, proof)
        self.assertIsInstance(context, SourceReuseContext)
        if not isinstance(context, SourceReuseContext):
            raise AssertionError("partial epoch context differs")
        self.assertEqual(checked.call_count, 2)
        self.assertEqual(context.measured_head, self.head)
        with patch_evidence(gate, "_validate_build_proof", side_effect=[{**current_proof, "binarySha256": "0" * 64}, old_proof]):
            with self.assertRaisesRegex(ValueError, "build differs: binarySha256"):
                gate._verified_partial_epoch_source(bundle, self.root, old_expected, proof)
        with self.assertRaisesRegex(ValueError, "current build bundle differs"):
            gate._verified_partial_epoch_source(
                bundle, self.root, old_expected, proof._replace(manifest_sha256="0" * 64),
            )
        program = self.root / "scripts/release/new-worker.py"
        program.parent.mkdir(parents=True)
        program.write_text("changed program")
        subprocess.run(["git", "-C", str(self.root), "add", str(program)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Unit", "-c",
                        "user.email=unit@example.invalid", "commit", "-qm", "program"], check=True)
        manifest["head"] = gate.git(self.root, "rev-parse", "HEAD").strip()
        manifest_path.write_text(json.dumps(manifest, sort_keys=True))
        with self.assertRaisesRegex(ValueError, "measurement program source differs"):
            gate._verified_partial_epoch_source(
                bundle, self.root, old_expected, proof._replace(manifest_sha256=gate.sha256(manifest_path)),
            )
