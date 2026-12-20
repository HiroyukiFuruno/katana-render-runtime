from __future__ import annotations

import os
from typing import cast
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch
from collections.abc import Mapping
import produce_html_performance_evidence as typed_producer
import html_performance_epoch_reuse as epoch_reuse
import html_performance_remote_evidence as remote_evidence
import verify_html_performance_evidence as gate
from performance_test_bindings import patch_evidence
from producer_gate_fixture import producer


class EpochResumeBoundaryTestFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.script = self.root / "scripts" / "program.py"
        self.script.parent.mkdir()
        self.script.write_text("program")
        self.worker_paths = {role: self.root / role for role in ("baseline", "candidate")}
        for role, path in self.worker_paths.items():
            path.write_text(role)
        self.input = self.root / "input.html"
        self.input.write_text("fixture")
        self.program_sha = gate.sha256(self.script)
        self.records: gate.SourceRecords = {"scripts/program.py": (self.program_sha, self.script.stat().st_size)}
        self.bundle_dir = self.root / "bundle"
        self.bundle_dir.mkdir()
        self.head = "a" * 40
        self.live_head = "b" * 40
        self.source: gate.JsonObject = {"head": self.head, "root": str(self.root)}
        self.snapshot: gate.JsonObject = {"path": "/old/snapshot", "sha256": "d" * 64}
        self.source_ref: gate.JsonObject = {"path": "/old/source", "sha256": "e" * 64}
        self.manifest: gate.JsonObject = {"path": "/old/bundle.json", "sha256": "f" * 64}
        self.pins = {role: {"path": str(path), "sha256": gate.sha256(path)}
                     for role, path in self.worker_paths.items()}
        self.artifacts: dict[str, gate.JsonObject] = {role: {"path": "/old/" + role + ".json",
            "sha256": ("1" if role == "candidate" else "2") * 64} for role in self.pins}
        self.fixed = remote_evidence.FixedEpochCandidateOrigin(self.head,
            self.pins["candidate"]["sha256"], "d" * 64, "3" * 64, "1" * 64, "4" * 64, "5" * 64)
        self.proofs: dict[str, gate.JsonObject] = {
            role: {"frozenBinary": pin, "sourceBeforeRef": self.source_ref,
                   "sourceSnapshotRef": self.snapshot} for role, pin in self.pins.items()}
        self.tools: typed_producer.ToolContext = {"rustc": "r", "cargo": "c", "platform": "test",
            "cpuCount": 4, "environmentSha256": producer._environment_sha256(os.environ)}
        self.observed: dict[str, gate.JsonObject] = {role: {"worker": pin, "role": role}
                                                      for role, pin in self.pins.items()}
        self.live: gate.JsonObject = {"schema": "krr-html-performance-live-source-observation-v1",
            "root": str(self.root), "head": self.live_head, "indexSha256": "6" * 64,
            "statusBase64": "", "manifest": {"schema": "krr-native-build-source-manifest-v1",
                "digest": "7" * 64, "files": [{"path": str(self.script), "sha256": self.program_sha,
                                               "size": self.script.stat().st_size}]}}
        self.origin: gate.JsonObject = {"bundleManifest": self.manifest, "artifact": self.artifacts["candidate"],
            "head": self.head, "source": self.source_ref, "snapshot": self.snapshot,
            "binarySha256": self.fixed.binary_sha256, "lockSha256": self.fixed.lock_sha256}
        self.context: typed_producer.EpochContextSnapshot = {
            "schema": "krr-html-performance-context-epoch-v3", "epochOrigin": self.origin,
            "liveCheckout": self.live, "systemWorkers": dict[str, object](self.observed),
            "workerEnvironment": {"baseEnvironmentSha256": self.tools["environmentSha256"]},
            "inputs": [producer.file_state(self.input)], "registry": {"version": 1}, "cache": {"version": 1},
            "cacheUnion": {"registry": {"version": 1}, "target": {"version": 1}},
            "scope": {"registry": "/registry", "target": "/target"}, "config": [], "preference": {},
            "toolContext": self.tools}
        self.arms: dict[str, typed_producer.ArmPin] = {role: {
            "binary_sha256": pin["sha256"], "source_snapshot_sha256": "d" * 64,
            "lock_sha256": "3" * 64, "build_artifact_ref": cast(typed_producer.FilePin, self.artifacts[role])}
            for role, pin in self.pins.items()}
        self.arms[gate.DEFAULT_BASELINE_ARM_ID] = self.arms.pop("baseline")
        self.expected: gate.JsonObject = {"arms": self.arms}
        self.epoch_context_ref = producer.write(self.root / "epoch-context.json", {
            "schema": "krr-html-performance-fixed-epoch-context-v1",
            "source": self.source, "programSource": self.live,
            "inputs": self.context["inputs"], "toolContext": self.tools,
        })
        self.receipt: gate.JsonObject = {"head": self.head, "source": {"before": "source"},
            "contexts": {"before": "before", "end": "end"}, "buildArtifacts": self.artifacts,
            "epochContextRef": self.epoch_context_ref}
        self.bundle = Mock(spec=gate.Bundle)
        def read(reference: object) -> gate.JsonObject:
            if reference == "source" or reference == self.source_ref:
                return self.source
            if reference in ("before", "end"):
                return dict[str, object](self.context)
            if reference == "expected":
                return self.expected
            if reference == self.epoch_context_ref:
                return producer._pinned_json(Path(self.epoch_context_ref["path"]),
                                             self.epoch_context_ref["sha256"])
            for role, artifact in self.artifacts.items():
                if reference == artifact:
                    return self.proofs[role]
            raise ValueError("unknown fixture reference")
        self.bundle.json.side_effect = read
        self.bundle.file.side_effect = lambda ref: Path(cast(str, cast(dict[str, object], ref)["path"]))
        self.attempts = [{"expected": cast(typed_producer.FilePin, "expected")}]

    def verify(self, before: typed_producer.EpochContextSnapshot,
               after: typed_producer.EpochContextSnapshot, *, head: str | None = None,
               source: gate.JsonObject | None = None,
               observed_live: gate.JsonObject | None = None) -> None:
        def observe(pin: gate.JsonObject, _tool: gate.JsonObject,
                    _env: Mapping[str, str]) -> gate.JsonObject:
            path = Path(gate._text(pin.get("path"), "worker path"))
            gate.require(path.is_file() and gate.sha256(path) == pin.get("sha256"), "worker bytes differ")
            role = "candidate" if pin == self.pins["candidate"] else "baseline"
            return self.observed[role]
        with patch.object(remote_evidence, "validate_fixed_epoch_candidate_origin_reader", return_value=self.fixed), \
             patch.object(remote_evidence, "_fixed_epoch_git_records", return_value=self.records), \
             patch_evidence(gate, "committed_records", return_value=self.records), \
             patch_evidence(gate, "_v3_program_source", return_value=self.records), \
             patch.object(producer, "_live_checkout", return_value=(
                 after["liveCheckout"] if observed_live is None else observed_live)), \
             patch_evidence(gate, "_git_output", return_value=b"tree"), \
             patch("html_performance_source_reuse._modes", return_value={"scripts/program.py": "100644"}), \
             patch.object(epoch_reuse, "observe_system_only_worker", side_effect=observe):
            producer._validate_resume_batch(self.receipt, self.bundle, self.attempts,
                head=head or self.head, source=self.source if source is None else source, before_context=before,
                after_context=after, arms=self.arms, epoch_root=self.root,
                epoch_log_directory=self.root / "logs")
