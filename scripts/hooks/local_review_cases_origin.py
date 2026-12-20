from __future__ import annotations

import tempfile
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from local_review_state import command


class OriginFixture(unittest.TestCase):
    @contextmanager
    def invalid_origin_git_fixture(
        self, origin: str, *, add_remote: bool = False
    ) -> Iterator[tuple[Path, list[list[str]]]]:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            command(["git", "init", "--quiet"], root)
            if add_remote:
                command(["git", "remote", "add", "origin", origin], root)
            else:
                command(["git", "config", "remote.origin.url", origin], root)
            gh_calls: list[list[str]] = []

            def record_gh_calls(
                arguments: list[str], cwd: Path, input_bytes: bytes | None = None
            ) -> str:
                if arguments[0] == "gh":
                    gh_calls.append(arguments)
                    return "{}"
                return command(arguments, cwd, input_bytes)

            with patch("local_review_state.command", side_effect=record_gh_calls):
                yield root, gh_calls
