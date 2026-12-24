from dataclasses import replace
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import macos_analysis_tools as analysis
from macos_model import EvidenceError, sha256_bytes


def fixture(names: tuple[str, ...]) -> tuple[analysis.AnalysisArchive, bytes]:
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as archive:
        for name in names:
            data = name.encode()
            member = tarfile.TarInfo(f"bundle/{name}")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    payload = stream.getvalue()
    digests = tuple((name, sha256_bytes(name.encode())) for name in ("uv", "uvx"))
    return analysis.AnalysisArchive("fixture", sha256_bytes(payload), "bundle", digests), payload


class AnalysisToolsTest(unittest.TestCase):
    def test_isolated_commands_match_native_workflow(self) -> None:
        root = Path(__file__).resolve().parents[2]
        workflow = (root / ".github/actions/native-tools/action.yml").read_text()
        uv, shellcheck = analysis.ARCHIVES
        version = uv.url.split("/")[-2]
        self.assertIn(f'version: "{version}"', workflow)
        self.assertIn(shellcheck.url, workflow)
        self.assertIn(shellcheck.sha256, workflow)
        self.assertEqual(set(analysis.expected_analysis_tools(root)), {"uv", "uvx", "shellcheck"})

    def test_places_uvx_and_uv_together_in_new_directory(self) -> None:
        spec, payload = fixture(("uv", "uvx", "extra"))
        with tempfile.TemporaryDirectory() as folder, patch.object(analysis, "ARCHIVES", (spec,)), \
                patch.object(analysis, "download_archive", return_value=payload):
            target = Path(folder)
            installed = analysis.install_analysis_tools(target)
            self.assertEqual({p.name for p in (target / "trusted-analysis").iterdir()}, {"uv", "uvx"})
            for path, digest in installed.values():
                self.assertEqual(sha256_bytes(Path(path).read_bytes()), digest)
                self.assertEqual(Path(path).stat().st_mode & 0o777, 0o700)
            with self.assertRaises(FileExistsError):
                analysis.install_analysis_tools(target)

    def test_rejects_duplicate_and_missing_binaries(self) -> None:
        for names in [("uv", "uvx", "uv"), ("uv", "../uvx")]:
            with self.subTest(names=names), self.assertRaises(EvidenceError):
                analysis.checked_binaries(*fixture(names))

    def test_rejects_archive_and_executable_substitution(self) -> None:
        spec, payload = fixture(("uv", "uvx"))
        with self.assertRaisesRegex(EvidenceError, "archive digest"):
            analysis.checked_binaries(spec, payload + b"!")
        with self.assertRaisesRegex(EvidenceError, "tool digest"):
            analysis.checked_binaries(replace(spec, binaries=(("uvx", "0" * 64),)), payload)
