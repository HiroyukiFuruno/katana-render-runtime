from __future__ import annotations

import base64
import hashlib
import subprocess
from unittest.mock import Mock
from unittest.mock import patch
import html_performance_host_load_validation as host_load_validation
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_object


class PerformanceEvidenceTestV3ProgramSourceIsCases(PerformanceEvidenceTestFixture):
    def test_v3_program_source_is_independent_of_sdk_head(self) -> None:
        script = self.root / "scripts/release/worker.py"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("worker from program commit\n")
        subprocess.run(["git", "-C", str(self.root), "add", str(script)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Unit", "-c",
                        "user.email=unit@example.invalid", "commit", "-qm", "program"], check=True)
        program_head = gate.git(self.root, "rev-parse", "HEAD").strip()
        self.assertNotEqual(program_head, self.head)
        records = gate.committed_records(self.root, program_head)
        rows = [{"path": str(self.root / name), "sha256": checksum, "size": size}
                for name, (checksum, size) in sorted(records.items())]
        material = "".join(f"{row['path']}\0{row['sha256']}\0{row['size']}\n" for row in rows)
        checkout: JsonObject = {"schema": "krr-html-performance-live-source-observation-v1",
            "root": str(self.root), "head": program_head, "indexSha256": "a" * 64, "statusBase64": "",
            "manifest": {"schema": "krr-native-build-source-manifest-v1", "files": rows,
                         "digest": hashlib.sha256(material.encode()).hexdigest()}}
        fixed: JsonObject = {"programSource": checkout}
        endpoint: JsonObject = {"liveCheckout": checkout}
        programs = gate._v3_program_source(self.root, fixed, [endpoint, endpoint], git_query=None)
        self.assertEqual(programs["scripts/release/worker.py"], records["scripts/release/worker.py"])
        bundle = Mock(spec=gate.Bundle)
        values: dict[str, JsonObject] = {"source": {"head": self.head, "root": str(self.root)},
                                         "epoch": fixed, "before": endpoint, "end": endpoint}
        bundle.json.side_effect = lambda key: values[key]
        expected: JsonObject = {"sourcePair": {"schema": "krr-html-performance-source-epoch-v3",
            "epochSourcePair": {"before": "source"}, "epochContextRef": "epoch",
            "beforeContextRef": "before", "endContextRef": "end"}}
        context = gate._verified_v3_reuse_context(bundle, self.root, self.head, expected, git_query=None)
        from html_performance_source_reuse import SourceReuseContext
        self.assertIsInstance(context, SourceReuseContext)
        if not isinstance(context, SourceReuseContext):
            raise AssertionError("v3 source reuse context differs")
        self.assertEqual((context.measured_head, context.eligible_head), (self.head, program_head))
        self.assertIn("scripts/release/worker.py", context.changed_paths)
        with self.assertRaisesRegex(ValueError, "source membership or mode differs"):
            gate._verified_reuse_context(self.root, self.head, git_query=None, allow_test_changes=True)
        script.write_text("changed after measurement\n")
        subprocess.run(["git", "-C", str(self.root), "add", str(script)], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Unit", "-c",
                        "user.email=unit@example.invalid", "commit", "-qm", "changed program"], check=True)
        with self.assertRaisesRegex(ValueError, "live measurement program differs from fixed epoch"):
            gate._verified_v3_reuse_context(bundle, self.root, self.head, expected, git_query=None)
        rust = self.root / "source.rs"
        docs = self.root / "docs/performance/html-performance-history.json"
        rust.write_text("fn main() { println!(\"changed\"); }\n")
        docs.write_text("changed documentation\n")
        non_program = {str(path): path for path in (rust, docs)}
        dirty_rows = [{**row, "sha256": gate.sha256(non_program[str(row["path"])]),
                       "size": non_program[str(row["path"])].stat().st_size}
                      if str(row["path"]) in non_program else row for row in rows]
        dirty_material = "".join(f"{row['path']}\0{row['sha256']}\0{row['size']}\n" for row in dirty_rows)
        dirty_rust = base64.b64encode(
            b" M source.rs\0 M docs/performance/html-performance-history.json\0").decode()
        gate._v3_program_source(self.root, fixed, [{"liveCheckout": {
            **checkout, "statusBase64": dirty_rust, "manifest": {
                **json_object(checkout["manifest"]), "files": dirty_rows,
                "digest": hashlib.sha256(dirty_material.encode()).hexdigest()}}}], git_query=None)
        dirty_program = base64.b64encode(b" M scripts/release/worker.py\0").decode()
        with self.assertRaisesRegex(ValueError, "uncommitted changes"):
            gate._v3_program_source(self.root, fixed, [{"liveCheckout": {
                **checkout, "statusBase64": dirty_program}}], git_query=None)
        with self.assertRaisesRegex(ValueError, "uncommitted changes"):
            gate._v3_program_source(self.root, {"programSource": {
                **checkout, "statusBase64": dirty_program}}, [endpoint], git_query=None)
        altered = [{**row, "sha256": "0" * 64} if row["path"] == str(script) else row for row in rows]
        changed_material = "".join(f"{row['path']}\0{row['sha256']}\0{row['size']}\n" for row in altered)
        changed = {**checkout, "manifest": {**json_object(checkout["manifest"]), "files": altered,
                   "digest": hashlib.sha256(changed_material.encode()).hexdigest()}}
        with self.assertRaisesRegex(ValueError, "live program source differs from Git"):
            gate._v3_program_source(self.root, fixed, [{"liveCheckout": changed}], git_query=None)
        with self.assertRaises(ValueError):
            gate._v3_program_source(self.root, {}, [endpoint], git_query=None)

    def test_v3_host_load_uses_authenticated_program_instead_of_legacy_sdk(self) -> None:
        legacy = {host_load_validation.PRODUCER: (next(iter(host_load_validation.LEGACY_PRODUCER_SHA256)), 1)}
        cpu = {host_load_validation.PRODUCER: (host_load_validation.CPU_PRODUCER_SHA256, 1),
               host_load_validation.ADAPTER: (host_load_validation.CPU_ADAPTER_SHA256, 1),
               host_load_validation.FREEZE_HELPER: (host_load_validation.FREEZE_HELPER_SHA256, 1)}
        self.assertEqual(host_load_validation._method(legacy), "legacy-load-average")
        self.assertEqual(host_load_validation._method(cpu), "cpu-busy")
        fixed: JsonObject = {"programSource": {"head": "b" * 40}}
        before: JsonObject = {"liveCheckout": {"head": "b" * 40}}
        end: JsonObject = {"liveCheckout": {"head": "b" * 40}}
        order: JsonObject = {"workerAttempts": [{"sample": i, "attempt": 1, "hostLoad": {}}
                                               for i in range(5)],
                             "workerLoads": [{"before": 0.1, "after": 0.1} for _ in range(5)]}
        bundle = Mock(spec=gate.Bundle)
        docs: dict[str, JsonObject] = {"fixed": fixed, "before": before, "end": end,
                                       "manifest": {"order": [order]}, "report": {}}
        bundle.json.side_effect = lambda key: docs[key if isinstance(key, str) else key["path"]]
        expected: JsonObject = {"sourcePair": {"schema": "krr-html-performance-source-epoch-v3",
            "epochContextRef": "fixed", "beforeContextRef": "before", "endContextRef": "end"},
            "reportPins": [{"path": "report", "sha256": "a" * 64}]}
        docs["expected"] = expected
        attempt: JsonObject = {"expected": "expected", "pairManifest": "manifest"}
        with self.assertRaisesRegex(ValueError, "mixed host-load methods"):
            host_load_validation.verify_catalog_host_load(bundle, [attempt], legacy)
        with patch_evidence(gate, "_v3_program_source", return_value=cpu) as authenticate:
            selected = gate._host_load_source_records(bundle, self.root, expected, self.head, git_query=None)
            self.assertEqual(host_load_validation._method(selected), "cpu-busy")
            with patch.object(host_load_validation, "_cpu_attempt",
                              side_effect=lambda _bundle, worker, *_: (worker["sample"], True, 0.1, 0.1)):
                host_load_validation.verify_catalog_host_load(bundle, [attempt], selected)
            authenticate.assert_called_once_with(self.root, fixed, [before, end], git_query=None,
                                                 memory_policy_version=None)
            authenticate.side_effect = ValueError("program differs")
            with self.assertRaisesRegex(ValueError, "program differs"):
                gate._host_load_source_records(bundle, self.root, expected, self.head, git_query=None)
        with patch_evidence(gate, "committed_records", return_value=legacy) as records:
            selected = gate._host_load_source_records(bundle, self.root,
                                                      {"sourcePair": {}}, self.head, git_query=None)
            self.assertEqual(host_load_validation._method(selected), "legacy-load-average")
            records.assert_called_once_with(self.root, self.head, git_query=None)
