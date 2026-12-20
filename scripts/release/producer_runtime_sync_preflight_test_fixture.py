from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import html_performance_host_load_validation as load_validation


class RuntimeSyncPreflightTestFixture(unittest.TestCase):
    def setUp(self) -> None:
        guard = patch.object(load_validation, "require_current_cpu_observer_sources")
        guard.start()
        self.addCleanup(guard.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "repo"
        self.root.mkdir()
        self.output = self.root / "tmp" / "evidence"
