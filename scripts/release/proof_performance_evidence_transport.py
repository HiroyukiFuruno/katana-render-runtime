from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from performance_gate_fixture import JsonMutation
from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate
from performance_json_fixture import json_array_at
from performance_json_fixture import json_object
from performance_json_fixture import json_object_at
from performance_json_fixture import json_path_name
from proof_attempt_fixture import make_attempt


class TransportFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.temp: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        # 一時リポジトリの架空の履歴に開発者の署名設定やフックを持ち込まない。
        config = Path(self.temp.name) / "gitconfig"
        config.touch(exist_ok=False)
        self.enterContext(patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(config)}))
        self.root: Path = Path(self.temp.name).resolve() / "repo"
        self.root.mkdir()
        self.bundle: Path = Path(self.temp.name).resolve() / "bundle"
        self.bundle.mkdir()
        (self.root / "source.rs").write_text("fn main() {}\n")
        history = self.root / "docs/performance/html-performance-history.json"
        history.parent.mkdir(parents=True)
        history.write_text("historical fixture\n")
        fixture_lock = Path(__file__).resolve().parents[1] / "html/performance-harness/Cargo.lock"
        lock_path = self.root / gate.HARNESS_ROOT / "Cargo.lock"
        lock_path.parent.mkdir(parents=True)
        lock_path.write_bytes(fixture_lock.read_bytes())
        fixture_path = self.root / "tests/fixtures/html/interaction-fidelity.html"
        fixture_path.parent.mkdir(parents=True)
        fixture_path.write_text("<button>fixture</button>\n")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid", "commit", "-qm", "fixture"], check=True)
        self.head: str = gate.git(self.root, "rev-parse", "HEAD").strip()
        self.transport: JsonObject = {
            "schema": "krr-html-performance-release-bundle-v1",
            "head": self.head,
            "files": [],
            "attempts": [],
        }
        self.fixture_sha: str = gate.sha256(fixture_path)
        self.dom_pin: JsonObject = self.add_file(
            "/captured/dom.json",
            "common/dom.json",
            {"inputSha256": self.fixture_sha, "states": {"js": {"expanded": True, "result": "opened"}}},
        )
        self.plan_pin: JsonObject = self.add_file(
            "/captured/plan.json",
            "common/plan.json",
            {
                "fixture_sha256": self.fixture_sha,
                "operation": "toggle",
                "expected_dom_state_path": self.dom_pin["path"],
                "expected_dom_state_sha256": self.dom_pin["sha256"],
            },
        )
        self.binary_refs: dict[str, JsonObject] = {
            arm: self.add_file(f"/captured/{arm}-binary", f"common/{arm}-binary", arm.encode())
            for arm in ("baseline", "candidate")
        }
        self.artifact_refs: dict[str, JsonObject] = {
            arm: self.add_file(f"/captured/{arm}-build.json", f"common/{arm}-build.json",
                               {"frozenBinary": binary})
            for arm, binary in self.binary_refs.items()
        }
        self.snapshot_pin: JsonObject | None = None
        self.context_pins: dict[str, JsonObject] | None = None
        self.report_paths: list[list[Path]] = []
        self.expected_paths: list[Path] = []
        self.result_paths: list[Path] = []
        self.manifest_paths: list[Path] = []
        for index, (width, height) in enumerate(gate.VIEWPORTS):
            self.make_attempt(index, width, height)
        self.save_transport()

    def add_file(self, original: str, relative: str, data: object) -> JsonObject:
        path = self.bundle / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else json.dumps(data, sort_keys=True).encode())
        checksum = gate.sha256(path)
        json_array_at(self.transport, "files").append(
            {"originalPath": original, "relativePath": relative, "sha256": checksum}
        )
        return {"path": original, "sha256": checksum}

    def save_transport(self) -> None:
        (self.bundle / "bundle.json").write_text(json.dumps(self.transport))

    def repin(self, path: Path) -> None:
        relative = str(path.relative_to(self.bundle))
        row = next(
            json_object(item)
            for item in json_array_at(self.transport, "files")
            if json_object(item)["relativePath"] == relative
        )
        row["sha256"] = gate.sha256(path)
        for attempt in json_array_at(self.transport, "attempts"):
            for ref in json_object(attempt).values():
                reference = json_object(ref)
                if reference["path"] == row["originalPath"]:
                    reference["sha256"] = row["sha256"]
        self.save_transport()

    def mutate_json(self, path: Path, action: JsonMutation) -> None:
        value = json_object(gate.read_json(path))
        action(value)
        path.write_text(json.dumps(value))
        self.repin(path)

    def mutate_report(self, path: Path, action: JsonMutation) -> None:
        self.mutate_json(path, action)
        index = int(path.relative_to(self.bundle).parts[0])
        expected = json_object(gate.read_json(self.expected_paths[index]))
        pin = next(
            json_object(item)
            for item in json_array_at(expected, "reportPins")
            if json_path_name(json_object(item)["path"]) == path.name
        )
        pin["sha256"] = gate.sha256(path)
        self.expected_paths[index].write_text(json.dumps(expected))
        self.repin(self.expected_paths[index])

    def reaggregate(self, index: int) -> None:
        expected = gate.read_json(self.expected_paths[index])
        policy = gate.evaluate_measurement_policy(self.report_paths[index], expected)
        self.mutate_json(
            self.result_paths[index],
            lambda value: json_object_at(value, "policy").update(policy),
        )

    def reject(self) -> None:
        with self.assertRaises((ValueError, KeyError)):
            gate._verify_legacy_diagnostic(self.bundle, self.root)

    def make_attempt(self, index: int, width: int, height: int) -> None:
        make_attempt(self, index, width, height)
