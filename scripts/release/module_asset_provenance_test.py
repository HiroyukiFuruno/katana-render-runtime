from __future__ import annotations

import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from freshness_metadata import cargo_metadata, release_cargo_manifests
from freshness_model import Package
from module_asset_provenance import OWNED, direct_assets, verify_asset


class ModuleAssetTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.owner = self.root / "published"

    def test_metadata_is_utf8_independent_of_the_host_locale(self) -> None:
        metadata = subprocess.CompletedProcess(["cargo"], 0, '{"workspace_root":"検証"}'.encode())
        with patch.object(subprocess, "run", return_value=metadata) as run:
            self.assertEqual(cargo_metadata(self.root), {"workspace_root": "検証"})
        self.assertFalse(run.call_args.kwargs.get("text"))

    def test_metadata_rejects_invalid_utf8(self) -> None:
        invalid = subprocess.CompletedProcess(["cargo"], 0, b'{"workspace_root":"\xff"}')
        with patch.object(subprocess, "run", return_value=invalid), self.assertRaisesRegex(
            ValueError, "cargo metadata failed",
        ):
            cargo_metadata(self.root)

    def prepare(self, kind: str) -> tuple[Path, Path, str]:
        _, version, name = OWNED[kind]
        relative = Path("vendor", kind, version, name)
        original = self.root / "crates/katana-render-runtime" / relative
        published = self.owner / relative
        original.parent.mkdir(parents=True)
        published.parent.mkdir(parents=True)
        original.write_bytes(b"sample")
        if kind == "drawio":
            published = published.with_suffix(".js.sha256")
            published.write_bytes(f"{hashlib.sha256(b'sample').hexdigest()}  {name}\n".encode())
        else:
            published.write_bytes(original.read_bytes())
        return original, published, version.split("-")[0]

    def test_changed_source_or_owner_is_rejected(self) -> None:
        for kind in OWNED:
            with self.subTest(kind=kind):
                original, published, version = self.prepare(kind)
                verify_asset(self.root, self.owner, kind, version)
                with self.assertRaisesRegex(ValueError, "version differs"):
                    verify_asset(self.root, self.owner, kind, "0.0.0")
                original.write_bytes(b"other")
                with self.assertRaisesRegex(ValueError, "differs from published"):
                    verify_asset(self.root, self.owner, kind, version)
                original.write_bytes(b"sample")
                published.write_bytes(b"invalid")
                with self.assertRaisesRegex(ValueError, "differs from published"):
                    verify_asset(self.root, self.owner, kind, version)

    def test_cannot_drop_owner_proof(self) -> None:
        metadata: dict[str, object] = {"packages": [{"name": "katana-render-mermaid"}]}
        with self.assertRaisesRegex(ValueError, "missing asset ownership"):
            direct_assets(self.root, metadata, [])

    def test_missing_assets_rejected(self) -> None:
        proof = self.root / "docs/release/module-proofs.json"
        proof.parent.mkdir(parents=True)
        proof.write_text("{}")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            direct_assets(self.root, {}, [Package("Runtime asset", "other|url", "1.0.0")])

    def test_installed_tools_are_not_product_manifests(self) -> None:
        expected = self.root / "crates/runtime/Cargo.toml"
        for path in (expected, self.root / "node_modules/tool/Cargo.toml", self.root / "krr-modules/test/Cargo.toml"):
            path.parent.mkdir(parents=True)
            path.touch()
        self.assertEqual(release_cargo_manifests(self.root), [expected])


if __name__ == "__main__":
    unittest.main()
