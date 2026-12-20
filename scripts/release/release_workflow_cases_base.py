from __future__ import annotations

import unittest
import hashlib
import os
import shlex
import subprocess
import tempfile
import textwrap
from pathlib import Path
from urllib.parse import urlsplit
from just_source import read_justfile


PLANTUML_FIXTURE_SHA256 = hashlib.sha256(b"fixture").hexdigest()


class ReleaseWorkflowContractBase(unittest.TestCase):
    def setUp(self) -> None:
        root = Path(__file__).parents[2]
        self.release = (root / ".github/workflows/release.yml").read_text(
            encoding="utf-8"
        )
        self.preflight = (root / ".github/workflows/release-preflight.yml").read_text(
            encoding="utf-8"
        )
        self.retry = (root / ".github/workflows/release-publish-retry.yml").read_text(
            encoding="utf-8"
        )
        self.publisher = (root / "scripts/release/publish-crates.sh").read_text(
            encoding="utf-8"
        )
        self.justfile = read_justfile(root)
        self.ci = (root / ".github/workflows/test-and-build.yml").read_text(
            encoding="utf-8"
        )

    @staticmethod
    def just_dry_run(*arguments: str) -> str:
        result = subprocess.run(
            ["just", "--dry-run", *arguments],
            cwd=Path(__file__).parents[2],
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout + result.stderr

    @staticmethod
    def workflow_step(workflow: str, name: str) -> str:
        marker = f"      - name: {name}\n"
        start = workflow.index(marker)
        end = workflow.find("\n      - ", start + len(marker))
        return workflow[start:] if end < 0 else workflow[start:end]

    @classmethod
    def workflow_script(cls, workflow: str, name: str) -> str:
        step = cls.workflow_step(workflow, name)
        lines = step.splitlines()
        run_index = lines.index("        run: |\n".rstrip())
        script_lines = []
        for line in lines[run_index + 1 :]:
            if line and not line.startswith("          "):
                break
            script_lines.append(line)
        return textwrap.dedent("\n".join(script_lines))

    def run_plantuml_install(
        self,
        failures: int,
        expected_checksum: str,
        *,
        payload: str = "fixture",
        cached_bytes: bytes | None = None,
    ) -> tuple[subprocess.CompletedProcess[str], Path, tuple[str | None, ...]]:
        root = Path(__file__).parents[2]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        temp_path = Path(temp.name)
        fake_bin = temp_path / "bin"
        fake_bin.mkdir()
        attempts = temp_path / "attempts"
        curl = fake_bin / "curl"
        curl.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            f"attempts={attempts!s}\n"
            'for argument in "$@"; do\n'
            '  case "$argument" in https://*) printf \'%s\\n\' "$argument" >> "$attempts"; break;; esac\n'
            "done\n"
            'count=$(wc -l < "$attempts")\n'
            f'if [ "$count" -le {failures} ]; then exit 22; fi\n'
            'while [ "$#" -gt 0 ]; do\n'
            f'  if [ "$1" = "--output" ]; then printf %s {shlex.quote(payload)} > "$2"; exit 0; fi\n'
            "  shift\n"
            "done\n"
            "exit 64\n",
            encoding="utf-8",
        )
        curl.chmod(0o755)
        output = temp_path / "cache" / "plantuml.jar"
        if cached_bytes is not None:
            output.parent.mkdir()
            output.write_bytes(cached_bytes)
        environment = os.environ | {
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
            "KRR_PLANTUML_DOWNLOAD_RETRY_DELAY_SECONDS": "0",
        }
        completed = subprocess.run(
            [
                "just",
                "--set",
                "PLANTUML_JAR_CHECKSUM",
                expected_checksum,
                "plantuml-install",
                "1.2026.8",
                str(output),
            ],
            cwd=root,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        attempted_urls = attempts.read_text(encoding="utf-8").splitlines() if attempts.exists() else []
        hosts = tuple(urlsplit(url).hostname for url in attempted_urls)
        self.assertEqual(list(output.parent.glob("plantuml.jar.*")), [])
        return completed, output, hosts
