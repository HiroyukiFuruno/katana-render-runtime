from __future__ import annotations

import os
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate


class MeasurementLifecycleIntegrationTestsFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.logs = Path(self.temporary.name) / "raw"

    def create_git_fixture(self, parent: Path) -> tuple[Path, Path]:
        root = parent / "repo"
        root.mkdir()
        source_path = root / "source.py"
        source_path.write_text("value = 1\n")
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        self.commit_git_fixture(root, "fixture")
        return root, source_path

    def commit_git_fixture(self, root: Path, message: str) -> None:
        subprocess.run(["git", "-C", str(root), "add", "source.py"], check=True)
        subprocess.run(
            ["git", "-C", str(root), "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
             "commit", "-qm", message],
            check=True,
        )

    def invoke(self, mode: str, *, native: bool = False) -> subprocess.CompletedProcess[bytes]:
        return typed_producer._measurement_command(
            [sys.executable, str(Path(__file__).with_name("produce_html_performance_evidence_test.py").resolve()), "--lifecycle-fixture", mode],
            role="worker", log_directory=self.logs,
            cwd=Path(self.temporary.name).resolve() if native else None,
            env={"PATH": os.environ["PATH"]} if native else None,
            native_attempt_token="f" * 64 if native else None,
        )

    def evidence(self) -> gate.JsonObject:
        paths = list(self.logs.glob("worker-*/lifecycle.json"))
        self.assertEqual(len(paths), 1)
        result = gate.read_json(paths[0])
        self.assertIs(result["groupClosed"], True)
        self.assertIs(result["rawFdsClosed"], True)
        identity = gate._object(result["identity"], "identity")
        pid = gate._integer(identity["pid"], "pid")
        self.assertFalse(typed_producer._measurement_group_exists(pid))
        self.assertEqual(identity["sessionId"], pid)
        self.assertEqual(identity["processGroupId"], pid)
        self.assertEqual(identity["parentPid"], os.getpid())
        for row in gate._objects(result["raw"], "raw"):
            path = Path(gate._text(row["path"], "raw path"))
            self.assertEqual(gate.sha256(path), row["sha256"])
        return result
