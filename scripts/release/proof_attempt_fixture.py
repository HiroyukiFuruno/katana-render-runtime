from __future__ import annotations

import hashlib
import json
from pathlib import Path
from performance_gate_fixture import JsonObject
from performance_sample_fixture import attempt_samples
from performance_gate_fixture import gate
from performance_json_fixture import json_array_at
from performance_json_fixture import json_object_at
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from proof_performance_evidence_transport import TransportFixture


def make_attempt(self: TransportFixture, index: int, width: int, height: int) -> None:
    origin = "/captured/repo"
    attempt = f"/captured/attempt-{index}"
    files = [
        {"path": origin + "/" + p, "sha256": checksum, "size": size}
        for p, (checksum, size) in gate.committed_records(self.root).items()
    ]
    source: JsonObject = {
        "schema": "krr-native-build-source-inventory-v1",
        "sourceManifestSchema": "krr-native-build-source-manifest-v1",
        "root": origin,
        "head": self.head,
        "index": {"sha256": "a" * 64},
        "files": files,
        "trackedPaths": [p["path"] for p in files],
        "untrackedPaths": [],
        "missingTrackedPaths": [],
        "inventoryDigest": "b" * 64,
        "stableEndpoints": True,
    }
    before = self.add_file(attempt + "/before.json", f"{index}/before.json", source)
    end = self.add_file(attempt + "/end.json", f"{index}/end.json", source)
    approved = self.add_file(attempt + "/approved.json", f"{index}/approved.json", source)
    rows = [{**row, "path": row["path"].removeprefix(origin + "/")} for row in files]
    snapshot = {
        "records": rows,
        "digest": hashlib.sha256(
            json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }
    snapshot_pin = self.snapshot_pin
    if snapshot_pin is None:
        snapshot_pin = self.add_file("/captured/snapshot.json", "common/snapshot.json", snapshot)
        self.snapshot_pin = snapshot_pin
    binary_refs = self.binary_refs
    context_pins = self.context_pins
    if context_pins is None:
        fixture_ref: JsonObject = {"path": str(self.root / "tests/fixtures/html/interaction-fidelity.html"),
                                   "sha256": self.fixture_sha}
        lock_ref: JsonObject = {"path": str(self.root / gate.HARNESS_ROOT / "Cargo.lock"),
                                "sha256": gate.LOCK_SHA}
        context_refs: list[JsonObject] = [self.plan_pin, self.dom_pin, snapshot_pin,
                                          *binary_refs.values(), *self.artifact_refs.values(),
                                          fixture_ref, lock_ref]
        inputs = [{"path": ref["path"], "exists": True, "sha256": ref["sha256"]}
                  for ref in context_refs]
        context = {"source": source, "inputs": inputs, "registry": {}, "cache": {}, "cacheUnion": {"registry": {}, "target": {}}, "scope": {}, "config": [], "preference": {}, "toolContext": {"rustc": "rustc 1.97\nrelease", "cargo": "cargo 1.97\nrelease"}}
        context_pins = {
            name: self.add_file(
                f"/captured/context-{name}.json", f"common/context-{name}.json", context
            )
            for name in ("before", "end")
        }
        self.context_pins = context_pins
    expected: JsonObject = {
        "fixture_sha256": self.fixture_sha,
        "operation_plan_sha256": self.plan_pin["sha256"],
        "operation": "toggle",
        "expected_dom_state_sha256": self.dom_pin["sha256"],
        "viewport": {"width": width, "height": height, "scale": 1},
        "provenance": {
            "rustc": "rustc 1.97\nrelease",
            "cargo": "cargo 1.97\nrelease",
            "environment_sha256": context_pins["before"]["sha256"],
        },
        "sourcePair": {
            "before": before,
            "end": end,
            "approvedSourceRef": approved,
            "inputPins": [approved],
            "approvedInventoryDigest": source["inventoryDigest"],
            "snapshot": snapshot_pin,
        },
        "arms": {},
        "reportPins": [],
        "operationPlanRef": self.plan_pin,
        "domStateRef": self.dom_pin,
        "endpointRefs": context_pins,
    }
    for arm, ref in binary_refs.items():
        raw_arm = "baseline-0.4.23" if arm == "baseline" else arm
        json_object_at(expected, "arms")[raw_arm] = {
            "binary_sha256": ref["sha256"],
            "source_snapshot_sha256": snapshot_pin["sha256"],
            "lock_sha256": gate.LOCK_SHA,
            "build_artifact_ref": self.artifact_refs[arm],
        }
    manifest: JsonObject = {
        "measurement_executed": True,
        "input_sha256": expected["fixture_sha256"],
        "environment_sha256": json_object_at(expected, "provenance")["environment_sha256"],
        "order": [],
    }
    reports: list[Path] = []
    for pair in range(5):
        for arm in (("baseline", "candidate") if pair % 2 == 0 else ("candidate", "baseline")):
            raw_arm = "baseline-0.4.23" if arm == "baseline" else arm
            provenance = {
                **json_object_at(expected, "provenance"),
                "binary_sha256": binary_refs[arm]["sha256"],
                "source_snapshot_sha256": snapshot_pin["sha256"],
                "deps_lock_sha256": gate.LOCK_SHA,
            }
            samples = attempt_samples(expected, width, height)
            report: JsonObject = {
                "arm": raw_arm,
                "measurement_executed": True,
                "pair_index": pair,
                "source_sha256": expected["fixture_sha256"],
                "viewport": expected["viewport"],
                "operation_plan_sha256": expected["operation_plan_sha256"],
                "operation": expected["operation"],
                "expected_dom_state_sha256": expected["expected_dom_state_sha256"],
                "provenance": provenance,
                "sample_count": 5,
                "samples": samples,
            }
            pin = self.add_file(attempt + f"/reports/{arm}-{pair}.json", f"{index}/reports/{arm}-{pair}.json", report)
            json_array_at(expected, "reportPins").append(pin)
            json_array_at(manifest, "order").append(
                {
                    "arm": arm,
                    "pair_index": pair,
                    "executable": binary_refs[arm]["path"],
                    "executable_sha256": binary_refs[arm]["sha256"],
                    "output": pin["path"],
                    "load_ratio_before": 0.2,
                    "load_ratio_after": 0.2,
                    "workerLoads": [{"before": 0.2, "after": 0.2} for _ in range(5)],
                }
            )
            reports.append(self.bundle / f"{index}/reports/{arm}-{pair}.json")
    policy = gate.evaluate_measurement_policy(reports, expected)
    result = {"measurementExecuted": True, "performanceAccepted": False,
              "formalAccepted": False, **{k: True for k in gate.ENDPOINT_FLAGS},
              "comparisonStatus": "paired", "policy": policy}
    expected_pin = self.add_file(attempt + "/expected-enriched.json", f"{index}/expected-enriched.json", expected)
    result_pin = self.add_file(attempt + "/result.json", f"{index}/result.json", result)
    manifest_pin = self.add_file(attempt + "/pair-manifest.json", f"{index}/pair-manifest.json", manifest)
    json_array_at(self.transport, "attempts").append(
        {"expected": expected_pin, "result": result_pin, "pairManifest": manifest_pin}
    )
    self.report_paths.append(reports)
    self.expected_paths.append(self.bundle / f"{index}/expected-enriched.json")
    self.result_paths.append(self.bundle / f"{index}/result.json")
    self.manifest_paths.append(self.bundle / f"{index}/pair-manifest.json")
