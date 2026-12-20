from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch
import html_performance_remote_evidence as remote_evidence
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate


class PerformanceEvidenceTestReuseKeepsOriginalHeadCases(PerformanceEvidenceTestFixture):
    def test_reuse_keeps_original_head_and_rejects_unaccepted_bundle(self) -> None:
        history = self.root / "docs/performance/html-performance-history.json"
        history.write_text("updated fixture\n")
        subprocess.run(["git", "-C", str(self.root), "add", str(history)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Unit", "-c",
                        "user.email=unit@example.invalid", "commit", "-qm", "history"], check=True)
        eligible = gate.git(self.root, "rev-parse", "HEAD").strip()
        context = gate._verified_reuse_context(self.root, self.head, git_query=None)
        from html_performance_source_reuse import SourceReuseContext
        self.assertIsInstance(context, SourceReuseContext)
        if not isinstance(context, SourceReuseContext):
            raise AssertionError("invalid reuse context")
        self.assertEqual((context.measured_head, context.eligible_head), (self.head, eligible))
        before = gate.read_json(self.bundle / "0/before.json")
        self.assertEqual(gate._source_for_validation(self.root, before, git_query=None,
                                                     reuse_context=context),
                         gate.committed_records(self.root, self.head))
        with self.assertRaisesRegex(ValueError, "bundle is not current HEAD"):
            gate.verify(self.bundle, self.root)
        manifest_sha = gate.sha256(self.bundle / "bundle.json")
        with self.assertRaisesRegex(ValueError, "all 84 catalog conditions"):
            gate.verify_source_reuse(self.bundle, self.root, manifest_sha, self.bundle,
                                     manifest_sha, "common/candidate-build.json", "0" * 64)

    def test_reuse_rejects_tampered_original_bundle_file(self) -> None:
        manifest_sha = gate.sha256(self.bundle / "bundle.json")
        (self.bundle / "common/dom.json").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "transport file hash mismatch"):
            gate.verify_source_reuse(self.bundle, self.root, manifest_sha, self.bundle,
                                     manifest_sha, "common/candidate-build.json", "0" * 64)

    def test_reuse_checks_current_build_bundle_and_proof(self) -> None:
        current_bundle = Path(self.temp.name) / "current-build"
        shutil.copytree(self.bundle, current_bundle)
        measured_sha = gate.sha256(self.bundle / "bundle.json")
        current_sha = gate.sha256(current_bundle / "bundle.json")
        artifact = current_bundle / "common/candidate-build.json"
        artifact_sha = gate.sha256(artifact)
        original = artifact.read_bytes()
        with (patch_evidence(gate, "_verify", return_value={}),
              patch_evidence(gate, "_require_formal_release_result"),
              patch_evidence(gate, "validate_expected_builds", return_value={"candidate": {}})):
            artifact.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "transport file hash mismatch"):
                gate.verify_source_reuse(self.bundle, self.root, measured_sha, current_bundle,
                                         current_sha, "common/candidate-build.json", artifact_sha)
            artifact.write_bytes(original)
            with self.assertRaisesRegex(ValueError, "unsupported build artifact schema"):
                gate.verify_source_reuse(self.bundle, self.root, measured_sha, current_bundle,
                                         current_sha, "common/candidate-build.json", artifact_sha)

    def test_reuse_rechecks_real_replace_refs_after_inner_verification(self) -> None:
        from html_performance_source_reuse import SourceReuseContext

        source = self.root / "source.rs"
        source.write_text("fn main() { println!(\"changed\"); }\n")
        subprocess.run(["git", "-C", str(self.root), "add", str(source)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Unit", "-c",
                        "user.email=unit@example.invalid", "commit", "-qm", "current"], check=True)
        current_head = gate.git(self.root, "rev-parse", "HEAD").strip()
        current_bundle = Path(self.temp.name) / "current-build"
        shutil.copytree(self.bundle, current_bundle)
        current_manifest = current_bundle / "bundle.json"
        manifest = gate.read_json(current_manifest)
        manifest["head"] = current_head
        current_manifest.write_text(json.dumps(manifest, sort_keys=True))
        measured_sha = gate.sha256(self.bundle / "bundle.json")
        current_sha = gate.sha256(current_manifest)
        artifact = current_bundle / "common/candidate-build.json"
        artifact_sha = gate.sha256(artifact)
        context = SourceReuseContext(self.head, current_head, {}, (), False)
        build: JsonObject = {"head": current_head, "binarySha256": "a" * 64, "lockSha256": "b" * 64,
                             "cargoExecutableSha256": "c" * 64, "rustcExecutableSha256": "d" * 64}

        def add_replace(_result: object) -> None:
            subprocess.run(["git", "-C", str(self.root), "replace", self.head, current_head], check=True)

        with (patch_evidence(gate, "_verified_reuse_context", return_value=context) as source_context,
              patch_evidence(gate, "_verify", return_value={}) as inner_verify,
              patch_evidence(gate, "_require_formal_release_result", side_effect=add_replace),
              patch_evidence(gate, "validate_expected_builds", return_value={"candidate": build}),
              patch_evidence(gate, "_validate_build_proof", return_value=build) as build_verify):
            with self.assertRaisesRegex(ValueError, "Git replacement refs"):
                gate.verify_source_reuse(self.bundle, self.root, measured_sha, current_bundle,
                                         current_sha, "common/candidate-build.json", artifact_sha)
            inner_verify.assert_called_once()
            build_verify.assert_called_once()
            self.assertEqual(source_context.call_count, 2)

    def test_v3_formal_requires_current_proof_and_shared_fixed_inputs(self) -> None:
        from html_performance_source_reuse import SourceReuseContext

        context = SourceReuseContext(self.head, self.head, {}, (), True)
        pair: JsonObject = {"schema": "krr-html-performance-source-epoch-v3",
                            "epochSourcePair": {"before": "fixed"}}
        first: JsonObject = {"catalogCondition": {"condition_id": "case"},
                             "sourcePair": pair, "arms": {"candidate": "fixed"}}
        rows = [dict(first) for _ in range(84)]
        attempts: list[JsonObject] = [{"expected": index} for index in range(84)]
        bundle = Mock(spec=gate.Bundle)
        bundle.manifest = {"head": self.head, "attempts": attempts}
        bundle.json.side_effect = lambda index: rows[index]
        with (patch_evidence(gate, "Bundle", return_value=bundle),
              patch_evidence(gate, "_verified_reuse_context", return_value=context),
              patch_evidence(gate, "_verified_v3_reuse_context", return_value=context),
              patch_evidence(gate, "_require_catalog_attempt_set")):
            with self.assertRaisesRegex(ValueError, "current build equivalence"):
                gate._verify(self.bundle, self.root, require_catalog=True)
            for key, changed in (
                ("arms", {"candidate": "other"}),
                ("sourcePair", {**pair, "epochSourcePair": {"before": "other"}}),
            ):
                with self.subTest(key=key):
                    rows[-1] = {**first, key: changed}
                    with self.assertRaisesRegex(ValueError, "do not share the fixed build and source"):
                        gate._verify(self.bundle, self.root, require_catalog=True, reuse_context=context)
                    rows[-1] = dict(first)

    def test_v3_origin_rejects_changed_transported_proof_bytes(self) -> None:
        manifest = self.add_file("/fixed/bundle.json", "v3/origin-manifest.json", {"files": []})
        artifact = self.add_file("/fixed/artifact", "v3/origin-artifact.json", {"arm": "candidate"})
        self.save_transport()
        bundle = gate.Bundle(self.bundle)
        origin: JsonObject = {"bundleManifest": manifest, "artifact": artifact, "head": self.head}
        context: JsonObject = {"schema": "krr-html-performance-context-epoch-v3",
                               "epochOrigin": origin}
        (self.bundle / "v3/origin-artifact.json").write_bytes(b"tampered")
        with patch.object(remote_evidence, "validate_fixed_epoch_candidate_origin_reader") as validate:
            with self.assertRaisesRegex(ValueError, "original pin mismatch"):
                gate._v3_origin_and_endpoints(bundle, self.root, {}, {}, context, context, git_query=None)
            validate.assert_not_called()
