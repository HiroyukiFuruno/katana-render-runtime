import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from just_source import read_justfile


class JustSourceTest(TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.just = self.root / "Justfile"
        self.part = self.root / "scripts/just/build-assets.just"
        self.part.parent.mkdir(parents=True)
        self.directive = "import 'scripts/just/build-assets.just'\n"
        self.just.write_text(self.directive)
        self.part.write_text("assets:\n    echo assets\n")

    def test_import_order_and_whitespace(self) -> None:
        self.just.write_text("first:\n" + self.directive + "last:\n")
        self.assertEqual(read_justfile(self.root), "first:\nassets:\n    echo assets\n\nlast:\n")

    def test_cli_outputs_utf8_and_lf_under_a_legacy_code_page(self) -> None:
        script = self.root / "scripts/release/just_source.py"
        script.parent.mkdir()
        script.write_bytes(Path(__file__).with_name(script.name).read_bytes())
        self.just.write_bytes(self.directive.replace("\n", "\r\n").encode())
        self.part.write_bytes("assets:\r\n    echo 公開\r\n".encode())
        output = subprocess.check_output(
            [sys.executable, "-B", str(script)], env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        )
        self.assertEqual(output, "assets:\n    echo 公開\n\n".encode())

    def test_unsupported_and_duplicate_imports(self) -> None:
        for value in [
            "import? 'missing.just'", "import '../build.just'", "import 'scripts/just/../bad.just'",
            'import "scripts/just/build-assets.just"', self.directive * 2,
        ]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.just.write_text(value)
                read_justfile(self.root)

    def test_nested_missing_and_nonregular_fragments(self) -> None:
        self.part.write_text("import 'scripts/just/other.just'")
        with self.assertRaises(ValueError):
            read_justfile(self.root)
        self.part.unlink()
        with self.assertRaises(FileNotFoundError):
            read_justfile(self.root)
        self.part.mkdir()
        with self.assertRaises(ValueError):
            read_justfile(self.root)

    def test_aliases_cannot_escape_the_declared_tree(self) -> None:
        self.part.unlink()
        self.part.symlink_to(self.just)
        with self.assertRaises(ValueError):
            read_justfile(self.root)
