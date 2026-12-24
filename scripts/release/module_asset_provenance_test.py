from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from freshness_metadata import cargo_metadata, release_cargo_manifests
from freshness_model import Package
from module_asset_provenance import OWNED, direct_assets, owner_directory, verify_asset
from module_svg_provenance import REGISTRY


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

    def test_owner_requires_compatible_declaration_and_exact_published_resolution(self) -> None:
        proof = self.root / "docs/release/module-proofs.json"
        proof.parent.mkdir(parents=True)
        self.owner.mkdir()
        manifest = self.owner / "Cargo.toml"
        manifest.touch()
        sha = "a" * 40
        checksum = "b" * 64
        (self.owner / ".cargo_vcs_info.json").write_text(json.dumps({"git": {"sha1": sha}}))
        version = "0.4.27"
        for name in sorted({owner for owner, _, _ in OWNED.values()}):
            row = {"version": version, "checksum": checksum, "source_sha": sha}
            proof.write_text(json.dumps({"crates": {name: row}}))
            (self.root / "Cargo.lock").write_text(
                f'[[package]]\nname="{name}"\nversion="{version}"\nsource="{REGISTRY}"\nchecksum="{checksum}"\n'
            )
            owner_id = f"{REGISTRY}#{name}@{version}"
            declaration = {"name": name, "req": f"^{version}", "source": REGISTRY}
            edge = {"name": name.replace("-", "_"), "pkg": owner_id}
            metadata: dict[str, object] = {
                "workspace_members": ["runtime"],
                "packages": [
                    {"name": "katana-render-runtime", "id": "runtime", "dependencies": [declaration]},
                    {"id": owner_id, "name": name, "version": version, "source": REGISTRY,
                     "manifest_path": str(manifest)},
                ],
                "resolve": {"nodes": [{"id": "runtime", "deps": [edge]}]},
            }
            with self.subTest(owner=name):
                self.assertEqual(owner_directory(self.root, metadata, name), self.owner)
                for req in (f"={version}", "^0.4.26", "*"):
                    declaration["req"] = req
                    with self.assertRaisesRegex(ValueError, name):
                        owner_directory(self.root, metadata, name)
                declaration["req"] = f"^{version}"
                edge["pkg"] = f"{REGISTRY}#{name}@0.4.28"
                with self.assertRaisesRegex(ValueError, "resolved"):
                    owner_directory(self.root, metadata, name)
                edge["pkg"] = owner_id
                row["checksum"] = "c" * 64
                proof.write_text(json.dumps({"crates": {name: row}}))
                with self.assertRaisesRegex(ValueError, "differs from module proof"):
                    owner_directory(self.root, metadata, name)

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
