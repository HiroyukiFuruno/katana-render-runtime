"""Diagnostic inventory tests; no result is admitted to the production cache."""
from __future__ import annotations

import json
import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import runtime_script_tool_fingerprint_inputs as inputs


class ToolFingerprintFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve() / "repo"
        self.root.mkdir()
        self.home = Path(self.temporary.name).resolve() / "home"
        self.home.mkdir()
        for name in inputs.SOURCE_FILES:
            self.write(name, b"source")
        reviewed = {name: hashlib.sha256(b"source").hexdigest() for name in inputs.REVIEWED_SOURCES}
        reviewed_patch = patch.object(inputs, "REVIEWED_SOURCES", reviewed)
        reviewed_patch.start()
        self.addCleanup(reviewed_patch.stop)
        self.write("scripts/release/adapter.py", b"source")
        for name in ("node_modules/zod/index.js", "node_modules/@moonrepo/cli/utils.js",
                     "node_modules/@moonrepo/cli/package.json", "node_modules/@moonrepo/core-test/moon",
                     "node_modules/@moonrepo/core-test/package.json"):
            self.write(name, b"package")
        libc = None
        if sys.platform == "linux":
            libc = str(self.write("node_modules/detect-libc/index.js", b"package"))
        self.resolved = {"zod": str(self.root / "node_modules/zod/index.js"),
                         "utils": str(self.root / "node_modules/@moonrepo/cli/utils.js"),
                         "cli": str(self.root / "node_modules/@moonrepo/cli/package.json"),
                         "moon": str(self.root / "node_modules/@moonrepo/core-test/moon"),
                         "libc": libc, "bun": str(self.write("tools/bun", b"bun")),
                         "platform": "linux" if sys.platform == "linux" else "darwin",
                         "arch": "fixture"}
        self.environment = {"HOME": str(self.home), "PATH": "/fixture/bin"}

    def write(self, name: str, content: bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def collect(self) -> dict[str, object]:
        process = subprocess.CompletedProcess([], 0, json.dumps(self.resolved).encode(), b"")
        with patch.object(subprocess, "run", return_value=process):
            return inputs.collect(self.root, self.environment)
