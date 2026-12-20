from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import TYPE_CHECKING

import cargo_capacity_guard as guard
import cargo_capacity_guard_native_cli_observation as observation
import cargo_capacity_guard_state as capacity_state

if TYPE_CHECKING:
    import produce_html_performance_evidence as typed_producer
    import verify_html_performance_evidence as gate
else:
    release_directory = str(Path(__file__).resolve().parents[1] / "release")
    sys.path.insert(0, release_directory)
    typed_producer = importlib.import_module("produce_html_performance_evidence")
    gate = importlib.import_module("verify_html_performance_evidence")


class CapacityStateCases(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name).resolve() / "repository"
        self.root.mkdir()
        self.target = self.root / "target"
        self.target.mkdir()
        (self.target / "fixture.bin").write_bytes(b"measured target data")
        self.state_path = self.root / "tmp" / "capacity-state.json"
        self.state_path.parent.mkdir()
        self.bootstrap_state_path = self.root / "tmp" / ".cargo-capacity-guard-v2.json"
        self.policy_path = self.root / capacity_state.REFERENCE_POLICY
        self.policy_path.parent.mkdir(parents=True)
        self.write_policy()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def write_state(self, state: object) -> None:
        self.state_path.write_text(json.dumps(state), encoding="utf-8")

    def write_policy(self, **overrides: object) -> None:
        policy: dict[str, object] = {
            "schema": capacity_state.REFERENCE_SCHEMA,
            "id": capacity_state.REFERENCE_ID,
            "baseline_bytes": capacity_state.REFERENCE_BASELINE_BYTES,
            "factor": capacity_state.REFERENCE_FACTOR,
            "metric": capacity_state.METRIC,
            "metric_version": capacity_state.METRIC_VERSION,
            "baseline_observed_at": capacity_state.REFERENCE_OBSERVED_AT,
            "source_samples_sha256": capacity_state.REFERENCE_SOURCE_SAMPLES_SHA256,
        }
        policy.update(overrides)
        self.policy_path.write_text(json.dumps(policy), encoding="utf-8")

    def run_initializer(
        self, *arguments: str, **environment: str
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env.pop("CI", None)
        env.pop("GITHUB_ACTIONS", None)
        env.update(environment)
        script = Path(__file__).with_name("initialize_ci_capacity_state.py")
        return subprocess.run(
            [sys.executable, "-S", str(script), "--root", str(self.root), *arguments],
            cwd=self.root,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )

    def inspect(self) -> guard.JsonObject:
        return guard.inspect(self.root, self.target, self.state_path, 2.0)

    def assert_physical_interaction_record(self, report: Path, registry_path: Path) -> None:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        self.assertEqual(registry["schema"], "krr-protected-refs-successor-v1")
        self.assertEqual(registry["physicalRefCount"], 1)
        self.assertEqual(len(registry["refs"]), 1)
        report_stat = report.stat()
        self.assertEqual(registry["refs"][0], {
            **observation.file_record(report),
            "dev": report_stat.st_dev,
            "ino": report_stat.st_ino,
            "mode": report_stat.st_mode,
        })

    def assert_binding_roundtrip(
        self, report: Path, binding_path: Path, registry_path: Path, binding_sha: str
    ) -> None:
        loaded = typed_producer.load_capacity_binding(self.root, binding_path, binding_sha)
        self.assertEqual(loaded.document, binding_path)
        self.assertEqual(loaded.references, (str(report),))
        self.assertEqual(loaded.state, self.bootstrap_state_path)
        self.assertEqual(loaded.registry, registry_path)
        self.assertEqual(loaded.state_sha256, gate.sha256(self.bootstrap_state_path))
        self.assertEqual(loaded.registry_sha256, gate.sha256(registry_path))
