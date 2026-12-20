"""配布ファイルの所有者が変わっても従来の必須ファイルと禁止条件を維持する。"""
from __future__ import annotations

import hashlib
import io
import tarfile
import tempfile
import unittest
from pathlib import Path

from module_package_contract import (
    GENERATED, MERMAID_JS, PROBES, RAW_IMAGES, RESOURCES, RUNTIME, verify_archive,
    verify_bundles, verify_owner, verify_runtime,
)

MERMAID = "katana-render-mermaid"
HTML = "katana-render-html"


class ModulePackageContractTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.files: dict[str, bytes] = {}

    def resource(self, name: str, data: bytes) -> None:
        path = self.root / RUNTIME / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.files[name] = data

    def test_probe_fixture_loss(self) -> None:
        verify_runtime(PROBES)
        for name in PROBES:
            with self.assertRaisesRegex(ValueError, "probe"):
                verify_runtime(set(PROBES) - {name})

    def test_no_runtime_duplicates(self) -> None:
        for name in [RAW_IMAGES + "image.png", MERMAID_JS, MERMAID_JS + ".br",
                     "vendor/plantuml/test/plantuml.jar", *RESOURCES.values()]:
            with self.assertRaisesRegex(ValueError, "duplicate"):
                verify_runtime([*PROBES, name])

    def test_drawio_raw_images(self) -> None:
        with self.assertRaisesRegex(ValueError, "raw images"):
            verify_owner(self.root, "katana-render-drawio", [RAW_IMAGES + "image.png"], bytes_from_empty)

    def test_separate_manifest_per_owner(self) -> None:
        data = b"runtime"
        self.files[f"{GENERATED}/mermaid-runtime.min.js"] = data
        self.files[f"{GENERATED}/zenuml-runtime.min.js"] = data
        names = ("zenuml", "mermaid")
        rows = [f"{hashlib.sha256(data).hexdigest()}  {name}-runtime.min.js" for name in names]
        for malformed in [rows[1:], [*rows, rows[0]], [rows[0], rows[0]], [*rows, "unknown"]]:
            self.files[f"{GENERATED}/runtime-bundles.sha256"] = "\n".join(malformed).encode()
            with self.assertRaisesRegex(ValueError, "checksums"):
                verify_bundles(names, self.files.__getitem__)
        self.files[f"{GENERATED}/runtime-bundles.sha256"] = "\n".join(rows).encode()
        self.resource(RESOURCES[MERMAID], b"assets")
        self.resource(MERMAID_JS + ".br", b"compressed")
        verify_owner(self.root, MERMAID, self.files.keys(), self.files.__getitem__)
        self.files[f"{GENERATED}/zenuml-runtime.min.js"] = b"different"
        with self.assertRaisesRegex(ValueError, "checksums"):
            verify_owner(self.root, MERMAID, self.files.keys(), self.files.__getitem__)

    def test_plantuml_must_not_include_jar(self) -> None:
        for files in [[], ["vendor/plantuml/1.0/plantuml.jar.sha256", "vendor/plantuml/1.0/plantuml.jar"]]:
            with self.assertRaisesRegex(ValueError, "no JAR"):
                verify_owner(self.root, "katana-render-plantuml", files, bytes_from_empty)

    def html_archive(self, entries: list[str]) -> None:
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as archive:
            for name in entries:
                item = tarfile.TarInfo(f"{HTML}-0.1.0/{name}")
                data = self.files.get(name, b"unexpected")
                item.size = len(data)
                archive.addfile(item, io.BytesIO(data))
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:gz") as archive:
            verify_archive(self.root, HTML, "0.1.0", archive)

    def test_html_uses_verified_archive_members(self) -> None:
        path = RESOURCES[HTML]
        self.resource(path, b"bootstrap")
        self.html_archive([path])
        for members in [[], [path, path], [path, "../elsewhere"]]:
            with self.assertRaises(ValueError):
                self.html_archive(members)
        self.files[path] = b"modified"
        with self.assertRaisesRegex(ValueError, "differs"):
            self.html_archive([path])


def bytes_from_empty(path: str) -> bytes:
    raise AssertionError(f"unexpected resource: {path}")


if __name__ == "__main__":
    unittest.main()
