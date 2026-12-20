from __future__ import annotations

import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

import html_diagnostic_sources as gate


VERSION = "0.1.0"


class HtmlDiagnosticSourcesTest(unittest.TestCase):
    def fixture(
        self, *, duplicate: bool = False, archive_link: bool = False
    ) -> tuple[Path, Path, list[str]]:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        directory = root / "registry/src/index" / f"katana-render-html-{VERSION}"
        files = {name: f"fixture:{name}\n".encode() for name in gate.REQUIRED}
        for name, data in files.items():
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        interaction = root / "tests/fixtures/html/interaction-fidelity.html"
        interaction.parent.mkdir(parents=True, exist_ok=True)
        interaction.write_bytes(files["tests/fixtures/html/interaction-fidelity.html"])
        archive = root / "registry/cache/index" / f"{gate.PACKAGE}-{VERSION}.crate"
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, "w:gz") as output:
            for name, data in files.items():
                item = tarfile.TarInfo(f"{gate.PACKAGE}-{VERSION}/{name}")
                item.size = len(data)
                if archive_link and name == gate.REQUIRED[0]:
                    item.type = tarfile.SYMTYPE
                    item.linkname = f"{gate.PACKAGE}-{VERSION}/{gate.REQUIRED[1]}"
                output.addfile(item, io.BytesIO(data))
                if duplicate and name == gate.REQUIRED[0]:
                    output.addfile(item, io.BytesIO(data))
        proof = root / "docs/release/module-proofs.json"
        proof.parent.mkdir(parents=True, exist_ok=True)
        proof.write_text(json.dumps({"crates": {gate.PACKAGE: {
            "version": VERSION,
            "checksum": hashlib.sha256(archive.read_bytes()).hexdigest(),
        }}}), encoding="utf-8")
        return root, directory, list(files)

    def test_registry_archive_and_krr_input_match(self) -> None:
        root, directory, names = self.fixture()
        result = gate.diagnostic_sources(root, directory)
        self.assertEqual(list(result), names)
        self.assertTrue(all(len(value) == 64 for value in result.values()))

    def test_selects_cache_for_resolved_registry_outside_the_repo(self) -> None:
        root, directory, _ = self.fixture()
        project = root / "krr"
        project.mkdir()
        for name in ("docs", "tests"):
            (root / name).rename(project / name)
        other = root / "registry/cache/other" / f"{directory.name}.crate"
        other.parent.mkdir()
        other.write_bytes(b"other registry")
        self.assertEqual(list(gate.diagnostic_sources(project, directory)), list(gate.REQUIRED))

    def test_archive_checksum_mismatch_is_rejected(self) -> None:
        root, directory, _ = self.fixture()
        proof = root / "docs/release/module-proofs.json"
        data = json.loads(proof.read_text(encoding="utf-8"))
        data["crates"][gate.PACKAGE]["checksum"] = "0" * 64
        proof.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "archive checksum"):
            gate.diagnostic_sources(root, directory)

    def test_duplicate_archive_member_is_rejected(self) -> None:
        root, directory, _ = self.fixture(duplicate=True)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            gate.diagnostic_sources(root, directory)

    def test_source_symlink_is_rejected(self) -> None:
        root, directory, _ = self.fixture()
        source = directory / gate.REQUIRED[0]
        source.unlink()
        source.symlink_to(directory / gate.REQUIRED[1])
        with self.assertRaisesRegex(ValueError, "not regular"):
            gate.diagnostic_sources(root, directory)

    def test_archive_link_is_rejected(self) -> None:
        root, directory, _ = self.fixture(archive_link=True)
        with self.assertRaisesRegex(ValueError, "non-regular"):
            gate.diagnostic_sources(root, directory)

    def test_missing_source_is_rejected(self) -> None:
        root, directory, _ = self.fixture()
        (directory / gate.REQUIRED[0]).unlink()
        with self.assertRaisesRegex(ValueError, "missing"):
            gate.diagnostic_sources(root, directory)

    def test_archive_source_and_krr_input_mismatches_are_rejected(self) -> None:
        root, directory, _ = self.fixture()
        (directory / gate.REQUIRED[-1]).write_text("changed\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "archive differs"):
            gate.diagnostic_sources(root, directory)
        root, directory, _ = self.fixture()
        (root / "tests/fixtures/html/interaction-fidelity.html").write_text(
            "changed\n", encoding="utf-8"
        )
        with self.assertRaisesRegex(ValueError, "KRR"):
            gate.diagnostic_sources(root, directory)


if __name__ == "__main__":
    unittest.main()
