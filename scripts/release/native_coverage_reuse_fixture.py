from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import cast

import native_coverage_result as coverage_result
import native_coverage_result_test as fixture_helpers


SCRIPT = Path(__file__).with_name("native_coverage_reuse.py").resolve()


class CoverageReuseCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.tested_sha, self.profile, self.tools = fixture_helpers.initialize_fixture_repository(self.root)
        self.context = {
            "schema": coverage_result.COVERAGE_CONTEXT_SCHEMA,
            "testedSha": self.tested_sha,
            "workflowSha": "b" * 40,
            "profile": dict(self.profile),
            "tools": dict(self.tools),
        }
        self.output = self.root / "tmp/quality/native-coverage-reuse"
        self.output.mkdir(parents=True)
        self.context_path = self.output / "context.json"
        self.manifest_path = self.output / "manifest.json"
        self.context_path.write_text(json.dumps(self.context), encoding="utf-8")
        self._create_manifest()

    def _create_manifest(self) -> None:
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("native_coverage_result_cli.py")),
             "--repo", str(self.root), "create", "--context", str(self.context_path),
             "--output", str(self.manifest_path.relative_to(self.root))],
            cwd=self.root, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def _invoke(self, command: str, *arguments: str, extra_env: dict[str, str] | None = None
                ) -> subprocess.CompletedProcess[str]:
        environment = dict(os.environ)
        if extra_env is not None:
            environment.update(extra_env)
        return subprocess.run(
            [sys.executable, str(SCRIPT), command, *arguments], cwd=self.root,
            text=True, capture_output=True, check=False, env=environment,
        )

    def _invoke_cache_verification(self, source_ref: str) -> subprocess.CompletedProcess[str]:
        return self._invoke(
            "verify-cache", "--repo", str(self.root), "--manifest", str(self.manifest_path),
            "--context", str(self.context_path), "--repository", "owner/repository",
            "--tested-sha", self.tested_sha,
            "--workflow-sha", cast(str, self.context["workflowSha"]), "--source-ref", source_ref,
        )

    def _write_seed_status(self, fresh: bool) -> Path:
        status_path = self.output / "status.json"
        status_path.write_text(json.dumps({
            "schema": "krr-native-test-coverage-seed-v1", "fresh": fresh,
            "runId": "123", "runAttempt": "2",
        }), encoding="utf-8")
        return status_path

    def _write_current_cache_key(self) -> Path:
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("native_coverage_result_cli.py")),
             "--repo", str(self.root), "cache-key", "--context", str(self.context_path)],
            cwd=self.root, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        key_path = self.output / "cache-key.txt"
        key_path.write_text(cast(str, json.loads(result.stdout)["key"]), encoding="ascii")
        return key_path

    def _invoke_seed_verification(self, key_path: Path, status_path: Path
                                  ) -> subprocess.CompletedProcess[str]:
        return self._invoke(
            "verify-seed", "--repo", str(self.root), "--manifest", str(self.manifest_path),
            "--context", str(self.context_path), "--cache-key", str(key_path),
            "--status", str(status_path), "--tested-sha", self.tested_sha,
            "--workflow-sha", cast(str, self.context["workflowSha"]), "--run-id", "123",
            "--run-attempt", "2",
        )
