from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from local_review_state import command


class RepositoryFixture(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        command(["git", "init", "--quiet", "--initial-branch=master"], self.root)
        (self.root / ".gitignore").write_text("tmp/\n")
        (self.root / "example.py").write_text("original\n")
        self.commit("initial")
        self.base = command(["git", "rev-parse", "HEAD"], self.root).strip()

    def commit(self, message: str) -> None:
        command(["git", "add", "-A"], self.root)
        command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", message], self.root)

    def commit_index(self, message: str) -> None:
        command(["git", "-c", "user.name=Review fixture", "-c", "user.email=review@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", message], self.root)
