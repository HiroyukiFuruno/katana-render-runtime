from __future__ import annotations

import json
import unittest
from pathlib import Path
from verify_html_performance_evidence import Bundle
from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate


class BuildArtifactArgvTestFixture(unittest.TestCase):
    def guard_fixture(self, root: Path) -> tuple[Bundle, JsonObject, list[str], dict[str, Path]]:
        launcher = str(root / "deleted-uv" / "python")
        argv = [launcher, "guard.py"]
        binary = root / "python-executable"
        stdout = root / "stdout.raw"
        stderr = root / "stderr.raw"
        for path, content in ((binary, b"python"), (stdout, b"stdout"), (stderr, b"stderr")):
            path.write_bytes(content)
        binary.chmod(0o755)
        def pin(path: Path) -> JsonObject:
            return {"path": str(path), "sha256": gate.sha256(path)}
        lifecycle = root / "lifecycle.json"
        lifecycle.write_text(json.dumps({"schema": "krr-performance-command-lifecycle-v1",
            "argv": argv, "role": "build", "cwd": str(root), "exitCode": 0,
            "identity": {"pid": 11, "sessionId": 11, "processGroupId": 11},
            "groupClosed": True, "rawFdsClosed": True, "failure": None, "cleanupFailure": None,
            "raw": [pin(stdout), pin(stderr)]}))
        files = [{"originalPath": str(path), "relativePath": path.name, "sha256": gate.sha256(path)}
                 for path in (binary, stdout, stderr, lifecycle)]
        (root / "bundle.json").write_text(json.dumps({"schema": "krr-html-performance-release-bundle-v1", "files": files}))
        proof: JsonObject = {"guardPython": {"launcher": launcher, "executable": pin(binary)},
                             "guardLifecycleRef": pin(lifecycle)}
        return gate.Bundle(root), proof, argv, {"cargo.jsonl": stdout, "guard-cargo.stderr": stderr}
