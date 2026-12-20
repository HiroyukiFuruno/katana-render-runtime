"""同梱依存とKRR実装が混在する行数検査の回帰。"""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path, PurePosixPath

from implementation_length import DRAWIO, SVG, TOMLI, VENDOR, main


class ImplementationLengthTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.git("init", "--quiet")
        self.manifest = self.root / SVG / "PROVENANCE.json"
        self.manifest.parent.mkdir(parents=True)
        self.manifest.write_text(json.dumps({
            "files": [{"destination": "resvg/clip.rs"}],
            "localFiles": [{"destination": "resvg/image_sampling.rs"}],
        }), encoding="utf-8")

    def git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def write(self, name: PurePosixPath, lines: int) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("source\n" * lines, encoding="utf-8")
        return path

    def check(self, mode: str, status: int) -> str:
        with contextlib.redirect_stdout(io.StringIO()) as log:
            result = main(["--mode", mode, "--root", str(self.root)])
        self.assertEqual(result, status, log.getvalue())
        return log.getvalue()

    def test_external_upgrades_do_not_change_the_rule(self) -> None:
        for name in [
            VENDOR / "mermaid/next/mermaid.min.js", VENDOR / "drawio/future/drawio.min.js",
            VENDOR / "private-v8/src/binding.cc", SVG / "resvg/clip.rs", TOMLI / "_parser.py",
            DRAWIO / "shapes/test.js",
        ]:
            self.write(name, 201)
        self.write(PurePosixPath("scripts/tool.py"), 200)
        self.git("add", ".")
        for mode in ["full", "staged", "changed"]:
            self.assertIn("1 owned, 6 external", self.check(mode, 0))

    def test_local_adapters_remain_owned(self) -> None:
        for name in [
            SVG / "resvg/image_sampling.rs", SVG / "resvg/local.rs",
            VENDOR / "private-v8/build.rs", DRAWIO.parent / "drawio_svg_crop.js",
            PurePosixPath("scripts/vendor/owned.ts"), VENDOR / "unknown/source.js",
            VENDOR / "mermaid/import.ts", VENDOR / "private-v8/build-support/checksum.rs",
        ]:
            self.write(name, 201)
        self.git("add", ".")
        for mode in ["full", "staged", "changed"]:
            self.assertIn("8 violations", self.check(mode, 1))

    def test_staged_implementation_cannot_be_hidden_by_working_tree(self) -> None:
        path = SVG / "resvg/local.rs"
        self.write(path, 201)
        self.git("add", ".")
        self.write(path, 200)
        self.manifest.write_text(json.dumps({
            "files": [{"destination": "resvg/local.rs"}], "localFiles": [],
        }), encoding="utf-8")
        self.assertIn(path.as_posix(), self.check("staged", 1))

    def test_removing_an_external_file_from_the_manifest_rechecks_it(self) -> None:
        self.write(SVG / "resvg/clip.rs", 201)
        self.manifest.unlink()
        self.assertIn("1 violations", self.check("full", 1))


if __name__ == "__main__":
    unittest.main()
