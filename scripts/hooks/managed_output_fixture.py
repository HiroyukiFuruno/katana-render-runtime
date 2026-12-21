from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import managed_validation_output as managed


class ManagedOutputFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = patch.dict(os.environ, {"CARGO_CAPACITY_PROTECTED_REFS": "[]"})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        (self.root / "tmp").mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def output(self, family: str, name: str) -> Path:
        return self.root / "tmp" / ("html-fidelity-runs" if family == "html-fidelity" else "") / name

    def execute(self, family: str, output: Path, code: str) -> int:
        return managed.run_managed(family, output, [sys.executable, "-c", code], self.root)
