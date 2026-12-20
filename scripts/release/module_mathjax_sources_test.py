from __future__ import annotations

import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

import module_mathjax_sources as gate

VERSION = "0.4.28"


class MathJaxSourcesTest(unittest.TestCase):
    def fixture(self) -> tuple[Path, Path]:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        directory = root / "registry/src/index" / f"{gate.MATHJAX}-{VERSION}"
        files = {name: f"fixture:{name}\n".encode() for name in gate.REQUIRED}
        for name, data in files.items():
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        krr = root / "crates/katana-render-runtime"
        for name in gate.SHARED_JS:
            path = krr / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(files[name])
        archive = root / "registry/cache/index" / f"{gate.MATHJAX}-{VERSION}.crate"
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, "w:gz") as output:
            for name, data in files.items():
                item = tarfile.TarInfo(f"{gate.MATHJAX}-{VERSION}/{name}")
                item.size = len(data)
                output.addfile(item, io.BytesIO(data))
        proof = root / "docs/release/module-proofs.json"
        proof.parent.mkdir(parents=True, exist_ok=True)
        proof.write_text(json.dumps({"crates": {gate.MATHJAX: {
            "version": VERSION,
            "checksum": hashlib.sha256(archive.read_bytes()).hexdigest(),
        }}}), encoding="utf-8")
        return root, directory

    def test_registry_and_generated_sources_match(self) -> None:
        root, directory = self.fixture()
        result = gate.mathjax_sources(root, directory)
        self.assertEqual(set(result), set(gate.REQUIRED))
        self.assertTrue(all(len(value) == 64 for value in result.values()))

    def test_generated_javascript_difference_is_rejected(self) -> None:
        root, directory = self.fixture()
        (root / "crates/katana-render-runtime" / gate.SHARED_JS[1]).write_text("changed\n")
        with self.assertRaisesRegex(ValueError, "differs from published"):
            gate.mathjax_sources(root, directory)

    def test_generated_javascript_symlink_is_rejected(self) -> None:
        root, directory = self.fixture()
        source = root / "crates/katana-render-runtime/src/markdown/mathjax_renderer/js_runtime/render_mathjax.js"
        source.unlink()
        source.symlink_to(directory / gate.SHARED_JS[0])
        with self.assertRaisesRegex(ValueError, "not canonical"):
            gate.mathjax_sources(root, directory)


if __name__ == "__main__":
    unittest.main()
