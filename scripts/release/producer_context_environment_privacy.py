from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from producer_gate_fixture import producer


class ContextEnvironmentPrivacyTest(unittest.TestCase):
    def test_context_hashes_environment_without_changing_worker_environment(self) -> None:
        environment = {"PATH": os.environ.get("PATH", ""), "KRR_SYNTHETIC_SECRET": "credential-value"}
        root = Path.cwd()
        with patch.dict(os.environ, environment, clear=True), \
             patch.object(producer, "source", return_value={"head": "unit"}), \
             patch.object(producer, "inventory", return_value={"exists": True, "files": []}), \
             patch.object(producer, "command", return_value="tool version"):
            worker_environment_before = dict(os.environ)
            snapshot = producer.context(root, root / "target", [], root / "logs")
            context_json = json.dumps(snapshot, sort_keys=True)
            environment_sha = producer._environment_sha256(environment)
            self.assertNotIn("credential-value", context_json)
            self.assertEqual(snapshot["toolContext"]["environmentSha256"], environment_sha)
            self.assertEqual(producer._environment_sha256(environment), environment_sha)
            changed = {**environment, "KRR_SYNTHETIC_SECRET": "changed"}
            self.assertNotEqual(producer._environment_sha256(changed), environment_sha)
            self.assertEqual(dict(os.environ), worker_environment_before)
            worker = producer._performance_worker_environment(
                "rustc", "cargo", "context-pin", root / "Cargo.lock",
                {"path": "snapshot.json", "sha256": "s" * 64})
            self.assertEqual(worker, {**worker_environment_before, "KRR_PERF_RUSTC": "rustc",
                "KRR_PERF_CARGO": "cargo", "KRR_PERF_ENVIRONMENT_SHA256": "context-pin",
                "KRR_PERF_LOCK_PATH": str(root / "Cargo.lock"),
                "KRR_PERF_SOURCE_SNAPSHOT_PATH": "snapshot.json"})
