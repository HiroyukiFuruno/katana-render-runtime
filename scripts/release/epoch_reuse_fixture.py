from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import html_performance_epoch_reuse as epoch
import verify_html_performance_evidence as gate


class EpochFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name).resolve()
        self.pins: dict[str, gate.JsonObject] = {}
        files: list[gate.JsonObject] = []
        for name in ("baseline", "candidate", "program", "fixture", "resource", "font"):
            path = root / name
            path.write_bytes(name.encode())
            checksum = hashlib.sha256(name.encode()).hexdigest()
            self.pins[name] = {"path": str(path), "sha256": checksum}
            files.append({"originalPath": str(path), "relativePath": name, "sha256": checksum})
        lock = root / "lock"
        lock.write_bytes(b"lock")
        lock_sha = hashlib.sha256(b"lock").hexdigest()
        logical_lock = root / gate.HARNESS_ROOT / "Cargo.lock"
        self.pins["lock"] = {"path": str(logical_lock), "sha256": lock_sha}
        files.append({"originalPath": str(logical_lock), "relativePath": "lock", "sha256": lock_sha})
        snapshot = root / "snapshot"
        snapshot.write_text(json.dumps({"records": [{"path": "program",
            "sha256": self.pins["program"]["sha256"], "size": 7}]}))
        snapshot_sha = gate.sha256(snapshot)
        self.pins["snapshot"] = {"path": str(snapshot), "sha256": snapshot_sha}
        files.append({"originalPath": str(snapshot), "relativePath": "snapshot", "sha256": snapshot_sha})
        for name in ("binding", "state", "registry", "capacity", "baseline-proof", "candidate-proof", "source-before"):
            path = root / name
            self.pins[name] = {"path": str(path), "sha256": ""}
        def save_pin(name: str, value: object) -> None:
            path = root / name
            path.write_text(json.dumps(value, sort_keys=True))
            self.pins[name]["sha256"] = gate.sha256(path)
            files.append({"originalPath": str(path), "relativePath": name,
                          "sha256": self.pins[name]["sha256"]})
        save_pin("source-before", {"head": "a" * 40})
        save_pin("state", {"baseline": 1})
        save_pin("registry", {"refs": []})
        save_pin("binding", {"schema": "krr-html-performance-capacity-binding-v1",
                             "state": self.pins["state"], "protectedRegistry": self.pins["registry"]})
        save_pin("capacity", {"sourceBeforeRef": self.pins["source-before"],
                              "bindingRef": self.pins["binding"], "stateRef": self.pins["state"],
                              "protectedRegistryRef": self.pins["registry"]})
        save_pin("baseline-proof", {"schema": "krr-html-performance-build-artifact-v3", "arm": "baseline"})
        save_pin("candidate-proof", {"schema": "krr-html-performance-build-artifact-v3",
                                    "arm": "candidate", "capacityInputRef": self.pins["capacity"],
                                    "frozenBinary": self.pins["candidate"],
                                    "sourceSnapshotRef": self.pins["snapshot"],
                                    "sourceBeforeRef": self.pins["source-before"]})
        (root / "bundle.json").write_text(json.dumps({
            "schema": "krr-html-performance-release-bundle-v1", "files": files,
        }))
        self.bundle = gate.Bundle(root)

    def declared(self) -> epoch.DeclaredEpochInputs:
        return {
            "workers": {"baseline": self.pins["baseline"], "candidate": self.pins["candidate"]},
            "programs": {"producer": self.pins["program"]},
            "inputs": {"fixture": self.pins["fixture"]},
            "resources": {"image": self.pins["resource"]},
            "fonts": {"font": self.pins["font"]},
            "tool_context": {"environmentSha256": "a" * 64, "platform": "example", "cpuCount": 4},
        }
