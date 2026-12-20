from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from pathlib import PureWindowsPath
from typing import cast
from unittest.mock import Mock
from unittest.mock import patch
import html_performance_memory_evidence as memory_evidence
from proof_performance_evidence_baseline_fixture import BaselineFixture
from performance_gate_fixture import JsonObject
from proof_retention_reader_module import RetentionReaderModule
from performance_gate_fixture import gate
from performance_json_fixture import modify_measurement


class PerformanceEvidenceTestFixture(BaselineFixture):
    def _program_checkout(self, root: Path, commit_label: str | None = None, *,
                          mode_path: Path | None = None, executable: bool = False) -> JsonObject:
        gate._cargo_capacity_guard()
        from cargo_capacity_guard_native_cli_observation import source_digest

        if commit_label is not None:
            subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
            if mode_path is not None:
                subprocess.run(["git", "-C", str(root), "update-index",
                                "--chmod=+x" if executable else "--chmod=-x", str(mode_path)], check=True)
            subprocess.run(["git", "-C", str(root), "-c", "user.name=Unit", "-c",
                            "user.email=unit@example.invalid", "commit", "-qm", commit_label], check=True)
        head = gate.git(root, "rev-parse", "HEAD").strip()
        records = gate.committed_records(root, head)
        rows: list[JsonObject] = [{"path": str(root / path), "sha256": checksum, "size": size}
                                  for path, (checksum, size) in sorted(records.items())]
        return {"schema": "krr-html-performance-live-source-observation-v1", "root": str(root),
                "head": head, "indexSha256": "a" * 64, "statusBase64": "",
                "manifest": {"schema": "krr-native-build-source-manifest-v1", "files": rows,
                             "digest": source_digest(rows)}}

    @staticmethod
    def _historical_lock_verifier(repository: Path) -> bytes:
        return subprocess.run(
            ["git", "-C", str(repository), "show",
             "9e88ede8:scripts/release/verify_html_performance_evidence.py"],
            check=True, capture_output=True,
        ).stdout

    def _catalog_capture_proof_fixture(
        self, *, windows: bool = False,
    ) -> tuple[JsonObject, JsonObject, JsonObject, JsonObject, JsonObject, JsonObject]:
        def logical_path(suffix: str) -> str:
            if windows:
                return str(PureWindowsPath("Z:/source", *suffix.split("/")))
            return str(self.root / suffix)

        binary_path = logical_path("tmp/frozen/capture-test")
        binary_ref = self.add_file(binary_path, "catalog/capture-test", b"frozen capture binary")
        original_report = self.add_file(
            logical_path("tmp/original-cargo.jsonl"), "catalog/original-cargo.jsonl", b"original cargo report\n"
        )
        current_report = self.add_file(
            logical_path("tmp/current-cargo.jsonl"), "catalog/current-cargo.jsonl", b"current cargo report\n"
        )
        source = logical_path("target/debug/deps/capture-test-unique")
        proof_value = {
            "schema": "krr-html84-capture-binary-v1",
            "buildReport": original_report["path"],
            "buildReportSha256": original_report["sha256"],
            "source": source,
            "path": binary_path,
            "sha256": binary_ref["sha256"],
        }
        proof_ref = self.add_file(
            logical_path("tmp/capture-binary-proof.json"), "catalog/capture-binary-proof.json", proof_value
        )
        manifest = {
            "schema": "krr-html84-catalog-captures-v2",
            "catalogPath": logical_path("tests/fixtures/html/feature-catalog.json"),
            "binaryPath": binary_path,
            "binarySha256": binary_ref["sha256"],
            "binaryProof": proof_ref,
            "currentBuild": {
                "path": current_report["path"],
                "sha256": current_report["sha256"],
                "source": source,
                "binarySha256": binary_ref["sha256"],
            },
        }
        manifest_ref = self.add_file(
            logical_path("tmp/catalog-stage90-captures.json"),
            "catalog/catalog-stage90-captures.json", manifest,
        )
        self.save_transport()
        return manifest, manifest_ref, proof_ref, original_report, binary_ref, current_report

    def change_candidate_metric(self, path: Path, phase: str, metric: str, value: int) -> None:
        self.mutate_report(
            path,
            lambda report: modify_measurement(report, phase, metric, value),
        )

    def memory_policy_fixture(self, retention: list[float], *,
                              version: str = "html-memory-v3") -> tuple[JsonObject, JsonObject]:
        expected = gate.read_json(self.expected_paths[0])
        expected["memoryRetentionRef"] = {"path": "/retention", "sha256": "a" * 64}
        policy = memory_evidence.evaluate_paired(
            self.report_paths[0], expected, retention, policy_version=version)
        return expected, {"memoryPolicy": policy}

    def assert_memory_policy(self, expected: JsonObject, result: JsonObject,
                             retention: list[float]) -> bool:
        reader = RetentionReaderModule("html_performance_retention_evidence")
        reader.read_retained_rss = Mock(return_value=retention)
        with patch.dict(sys.modules, {"html_performance_retention_evidence": reader}):
            return cast(bool, gate._require_v2_memory_policy(
                gate.Bundle(self.bundle), expected, result, self.report_paths[0],
                non_comparable=False,
            ))
