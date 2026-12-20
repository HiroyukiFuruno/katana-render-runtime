from __future__ import annotations

import hashlib
from pathlib import Path
from typing import cast
from unittest.mock import Mock
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate
from performance_json_fixture import json_object


class PerformanceEvidenceTestCatalogMemorySummaryRequiresCases(PerformanceEvidenceTestFixture):
    def test_catalog_memory_summary_requires_every_condition_and_preserves_v1(self) -> None:
        attempts: list[JsonObject] = [{"result": {"path": str(index)}} for index in range(84)]
        bundle = Mock(spec=gate.Bundle)
        rows: dict[str, JsonObject] = {str(index): {} for index in range(84)}
        bundle.json.side_effect = lambda ref: rows[str(json_object(ref)["path"])]
        self.assertEqual(gate._catalog_memory_summary(bundle, attempts), {})
        for row in rows.values():
            row["memoryPolicy"] = {"version": "html-memory-v2"}
        self.assertEqual(gate._catalog_memory_summary(bundle, attempts), {
            "memoryPolicyVersion": "html-memory-v2", "retainedMemoryConditions": 84,
        })
        assessments = [{"version": "html-memory-v3", "conditionId": str(index)}
                       for index in range(84)]
        rows["0"] = {"memoryPolicy": {"version": "html-memory-v3"}}
        self.assertEqual(gate._catalog_memory_summary(bundle, attempts, assessments=assessments), {
            "memoryPolicyVersion": "html-memory-v3", "retainedMemoryConditions": 84,
            "memoryPolicyAssessments": assessments,
        })
        with self.assertRaisesRegex(ValueError, "version differs"):
            gate._catalog_memory_summary(bundle, attempts)
        with self.assertRaisesRegex(ValueError, "assessment differs"):
            gate._catalog_memory_summary(bundle, attempts, assessments=assessments[:-1])
        rows["0"] = {}
        with self.assertRaisesRegex(ValueError, "all 84 conditions"):
            gate._catalog_memory_summary(bundle, attempts)
        rows["0"] = {"memoryPolicy": {"version": "wrong"}}
        with self.assertRaisesRegex(ValueError, "version differs"):
            gate._catalog_memory_summary(bundle, attempts)
        with self.assertRaisesRegex(ValueError, "all 84 conditions"):
            gate._catalog_memory_summary(bundle, attempts[:-1])

    def test_v3_source_contract_keeps_fixed_and_live_contexts_separate(self) -> None:
        import html_performance_epoch_reuse as epoch

        expected = gate.read_json(self.expected_paths[0])
        old_pair = json_object(expected["sourcePair"])
        original = gate.Bundle(self.bundle)
        fixed_source = original.json(old_pair["before"])
        origin_root = Path(gate._text(fixed_source["root"], "fixed source root"))
        tool: JsonObject = {"rustc": "rustc fixture", "cargo": "cargo fixture",
                            "platform": "fixture", "cpuCount": 4,
                            "environmentSha256": "a" * 64}
        declared: epoch.DeclaredEpochInputs = {
            "workers": self.binary_refs, "programs": {"program": self.plan_pin},
            "inputs": {"plan": self.plan_pin}, "resources": {}, "fonts": {},
            "tool_context": tool,
        }
        projection: epoch.EpochProjection = {
            "declared": declared, "operational_pins": {},
            "operational_digest": epoch._inventory_digest({}),
            "unclassified_context_digest": epoch._inventory_digest([]),
        }
        refs = [self.plan_pin, *self.binary_refs.values()]
        rows = [{**pin, "exists": True} for pin in refs]
        snapshot = original.json(old_pair["snapshot"])
        source_records = gate.records_map(snapshot["records"])
        live_rows = [{"path": str(origin_root / name), "sha256": checksum, "size": size}
                     for name, (checksum, size) in sorted(source_records.items())]
        live_material = "".join(f"{row['path']}\0{row['sha256']}\0{row['size']}\n"
                                for row in live_rows)
        live: JsonObject = {"schema": "krr-html-performance-live-source-observation-v1",
                            "root": str(origin_root), "head": self.head, "indexSha256": "a" * 64,
                            "statusBase64": "", "manifest": {
                                "schema": "krr-native-build-source-manifest-v1", "files": live_rows,
                                "digest": hashlib.sha256(live_material.encode()).hexdigest()}}
        contexts: list[JsonObject] = [
            {"source": fixed_source, "programSource": live, "inputs": rows, "toolContext": tool},
            {"schema": "krr-html-performance-context-epoch-v3", "liveCheckout": live,
             "inputs": rows, "toolContext": tool},
            {"schema": "krr-html-performance-context-epoch-v3",
             "liveCheckout": {**live, "indexSha256": "f" * 64},
             "inputs": rows, "toolContext": tool},
        ]
        pins = [self.add_file(f"/v3/context-{index}", f"v3/context-{index}", context)
                for index, context in enumerate(contexts)]
        self.save_transport()
        bundle = gate.Bundle(self.bundle)
        expected["sourcePair"] = {
            "schema": "krr-html-performance-source-epoch-v3", "epochSourcePair": old_pair,
            "epochContextRef": pins[0], "beforeContextRef": pins[1], "endContextRef": pins[2],
        }
        expected["endpointRefs"] = {"before": pins[1], "end": pins[2]}
        validation = gate.SourceEpochV3Validation(
            str(pins[0]["sha256"]), str(pins[1]["sha256"]), str(pins[2]["sha256"]),
            cast(JsonObject, projection), cast(JsonObject, projection), cast(JsonObject, projection),
        )
        program_validation = patch_evidence(gate, "_v3_program_source", return_value={})
        self.enterContext(program_validation)
        result = gate.source_contract(bundle, self.root, expected, epoch_validation=validation)
        self.assertEqual(result["head"], self.head)
        self.assertNotEqual(contexts[1]["liveCheckout"], contexts[2]["liveCheckout"])
        gate._v3_live_programs(origin_root, live)
        program_rows = [dict(row) for row in live_rows]
        program_row = next(row for row in program_rows if "/scripts/" in str(row["path"]))
        program_row["sha256"] = "0" * 64
        altered_material = "".join(f"{row['path']}\0{row['sha256']}\0{row['size']}\n"
                                   for row in program_rows)
        altered = {**live, "manifest": {"schema": "krr-native-build-source-manifest-v1",
                   "files": program_rows, "digest": hashlib.sha256(altered_material.encode()).hexdigest()}}
        self.assertNotEqual(gate._v3_live_programs(origin_root, live),
                            gate._v3_live_programs(origin_root, altered))
        with self.assertRaisesRegex(ValueError, "encoding differs"):
            gate._v3_live_programs(origin_root, {**live, "statusBase64": "!"})
        with self.assertRaisesRegex(ValueError, "digest differs"):
            gate._v3_live_programs(origin_root, {**live, "manifest": {**json_object(live["manifest"]),
                                   "digest": "0" * 64}})
        with self.assertRaisesRegex(ValueError, "authenticated epoch projection is required"):
            gate.source_contract(bundle, self.root, expected)
        wrong = validation._replace(end_projection={**projection, "declared": {
            **declared, "inputs": {"other": self.plan_pin},
        }})
        with self.assertRaisesRegex(ValueError, "epoch inputs differs"):
            gate.source_contract(bundle, self.root, expected, epoch_validation=wrong)
        missing = {"path": "/v3/missing", "sha256": "0" * 64}
        pair = json_object(expected["sourcePair"])
        pair["endContextRef"] = missing
        expected["endpointRefs"] = {"before": pins[1], "end": missing}
        with self.assertRaises((KeyError, ValueError)):
            gate.source_contract(bundle, self.root, expected,
                                 epoch_validation=validation._replace(end_context_sha256="0" * 64))
        pair["endContextRef"] = pins[2]
        expected["endpointRefs"] = {"before": pins[1], "end": pins[2]}
        original_source = bundle.file(old_pair["before"])
        original_source.write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "original pin mismatch"):
            gate.source_contract(bundle, self.root, expected, epoch_validation=validation)
