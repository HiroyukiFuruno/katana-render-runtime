#!/usr/bin/env python3
"""Regression tests for the consecutive KRR release target guard."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from importlib import util
from pathlib import Path


SCRIPT = Path(__file__).with_name("verify-release-target.py")
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
MODULE_SPEC = util.spec_from_file_location("verify_release_target", SCRIPT)
assert MODULE_SPEC is not None and MODULE_SPEC.loader is not None
VERIFY_RELEASE_TARGET = util.module_from_spec(MODULE_SPEC)
sys.modules[MODULE_SPEC.name] = VERIFY_RELEASE_TARGET
MODULE_SPEC.loader.exec_module(VERIFY_RELEASE_TARGET)
CANDIDATE_VERSION = "v0.4.28"
PREVIOUS_VERSION = "v0.4.27"
REQUIRED_RELEASE_COMMITS = VERIFY_RELEASE_TARGET.REQUIRED_RELEASE_COMMITS
REQUIRED_CANDIDATE_ANCESTORS = (
    VERIFY_RELEASE_TARGET.REQUIRED_RELEASE_CANDIDATE_ANCESTORS
)
# Git履歴fixtureは祖先・version・内容契約を検証し、完全品質の証跡には使わない。
REJECTED_STALE_V0426_VALIDATION_SNAPSHOT = "536658729364519837b50b10e1fb2ad8139ced1e"
REJECTED_V0426_VALIDATION_SNAPSHOT = "db20e187c39e56589dadb2356da150bd3e820987"
PUBLISHED_V0427_SNAPSHOT = "c2bb1dea0b958e92a2b617ffff12850b11e3c032"
PUBLISHED_V0426_SNAPSHOT = "e48463b05508d2562193407d2147633b5e546f5c"
PUBLISHED_V0422_SNAPSHOT = "185d056de67282a4056729296e57c164a6a343d6"
PUBLISHED_V0422_RELEASE_BASE = "7f984d16400fe3e097a3380dd7641d78c5852352"
PUBLISHED_V0422_RELEASE_MANIFEST = "1ddeddc37c0735a7278755f26f8985aee9176fc978b437766d57be7d0e342d9e"
PUBLISHED_V0422_REQUIRED_PINS = (
    "1bc497bdfd3b8c4318e9ee1609d147b6925b43e5",
    "d0ab9c408e9b876f130dbd5a8f33051cc44b5242",
    "78ed1b87cc94bcdd158b42e7c00e69e882bbb094",
    "a8481e9c13ceb43d9e08388958c32f507f9ddb85",
    "f5ff74ecf7287375bc0e835e8db374766145a55b",
    "4d1ec0a03c6fd95a8ca9f4c1ad8a30d4ad84f76e",
)


def isolated_git_environment() -> dict[str, str]:
    """Keep test repositories independent from a caller's Git worktree."""
    return {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("GIT_")
    }


class ReleaseCase(unittest.TestCase):
    def run_candidate(
        self, head_ref: str, cwd: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        return self.run_check(CANDIDATE_VERSION, PREVIOUS_VERSION, head_ref, cwd)

    def run_published_v0427(self, latest: str, ref: str) -> subprocess.CompletedProcess[str]:
        # 公開当時の検査器と補助モジュールを同じコミットから取り出す。
        with tempfile.TemporaryDirectory() as directory:
            for filename in (
                SCRIPT.name, "release_target_cli.py", "release_target_core.py", "release_target_manifest.py",
            ):
                revision = f"{PUBLISHED_V0427_SNAPSHOT}:scripts/release/{filename}"
                content = subprocess.check_output(
                    ["git", "show", revision], cwd=REPOSITORY_ROOT, env=isolated_git_environment()
                )
                (Path(directory) / filename).write_bytes(content)
            return self.run_check(
                "v0.4.27", latest, ref, REPOSITORY_ROOT, script=Path(directory) / SCRIPT.name
            )

    def run_check(
        self,
        target: str,
        latest: str,
        head_ref: str = "HEAD",
        cwd: Path | None = None,
        *,
        script: Path = SCRIPT,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(script),
                "--target-version",
                target,
                "--latest-version",
                latest,
                "--head-ref",
                head_ref,
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=cwd,
            env=isolated_git_environment(),
        )

    def source_git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=REPOSITORY_ROOT,
            check=True,
            capture_output=True,
            text=True,
            env=isolated_git_environment(),
        ).stdout.strip()

    def historical_v0422_checker(self) -> str:
        return self.source_git(
            "show",
            f"{PUBLISHED_V0422_SNAPSHOT}:scripts/release/verify-release-target.py",
        )

    def run_historical_check(
        self,
        source: str,
        target: str,
        latest: str,
        head_ref: str = PUBLISHED_V0422_SNAPSHOT,
        cwd: Path = REPOSITORY_ROOT,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                "-c",
                source,
                "--target-version",
                target,
                "--latest-version",
                latest,
                "--head-ref",
                head_ref,
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=cwd,
            env=isolated_git_environment(),
        )
