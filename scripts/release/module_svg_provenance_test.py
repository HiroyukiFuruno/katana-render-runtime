from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from typing import cast


SPEC = importlib.util.spec_from_file_location("module_svg_provenance", Path(__file__).with_name("module_svg_provenance.py"))
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

REGISTRY = MODULE.REGISTRY
VERSION = MODULE.ENGINE_VERSION
ENGINE_ID = f"{REGISTRY}#katana-svg-engine@{VERSION}"


def dependency(name: str, req: str, rename: str | None = None) -> dict[str, object]:
    return {"name": name, "source": REGISTRY, "req": req, "kind": None, "rename": rename}


def package(name: str, version: str, source: str | None, manifest_path: str, dependencies: list[dict[str, object]]) -> dict[str, object]:
    return {"id": f"{source}#{name}@{version}" if source else f"path+file:///workspace/{name}#{version}", "name": name, "version": version, "source": source, "manifest_path": manifest_path, "dependencies": dependencies}


class ModuleSvgProvenanceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        engine_manifest = self.root / "registry/katana-svg-engine/Cargo.toml"
        engine_manifest.parent.mkdir(parents=True)
        engine_manifest.write_text(
            "[dependencies.harfrust]\nversion = \"0.16.2\"\n"
            "[dependencies.skrifa]\nversion = \"^0.50\"\n"
            "[dependencies.svg_harfrust]\nversion = \"0.12.0\"\npackage = \"harfrust\"\n",
            encoding="utf-8",
        )
        (engine_manifest.parent / ".cargo_vcs_info.json").write_text(json.dumps({"git": {"sha1": "a" * 40, "dirty": False}}), encoding="utf-8")
        proof_path = self.root / "docs/release"
        proof_path.mkdir(parents=True)
        proof_path.joinpath("module-proofs.json").write_text(json.dumps({"crates": {"katana-svg-engine": {"source_sha": "a" * 40, "checksum": "b" * 64}}}), encoding="utf-8")
        (self.root / "Cargo.lock").write_text(
            f"[[package]]\nname = \"katana-svg-engine\"\nversion = \"{VERSION}\"\n"
            f"source = \"{REGISTRY}\"\nchecksum = \"{'b' * 64}\"\n\n"
            "[[package]]\nname = \"harfrust\"\nversion = \"0.12.0\"\n"
            f"source = \"{REGISTRY}\"\nchecksum = \"{'c' * 64}\"\n\n"
            "[[package]]\nname = \"harfrust\"\nversion = \"0.16.2\"\n"
            f"source = \"{REGISTRY}\"\nchecksum = \"{'d' * 64}\"\n\n"
            "[[package]]\nname = \"skrifa\"\nversion = \"0.50.0\"\n"
            f"source = \"{REGISTRY}\"\nchecksum = \"{'e' * 64}\"\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.directory.cleanup()

    def metadata(self, alias: bool = True) -> dict[str, object]:
        engine_dependencies = [dependency("harfrust", "^0.16.2"), dependency("skrifa", "^0.50")]
        if alias:
            engine_dependencies.append(dependency("harfrust", "^0.12.0", "svg_harfrust"))
        runtime_id = "path+file:///workspace/katana-render-runtime#0.4.27"
        return {
            "packages": [
                package("katana-render-runtime", "0.4.27", None, "/workspace/katana-render-runtime/Cargo.toml", [dependency("katana-svg-engine", f"^{VERSION}")]),
                package("katana-svg-engine", VERSION, REGISTRY, str(self.root / "registry/katana-svg-engine/Cargo.toml"), engine_dependencies),
                package("harfrust", "0.12.0", REGISTRY, "/registry/harfrust/Cargo.toml", []),
                package("harfrust", "0.16.2", REGISTRY, "/registry/harfrust/Cargo.toml", []),
                package("skrifa", "0.50.0", REGISTRY, "/registry/skrifa/Cargo.toml", []),
            ],
            "resolve": {"nodes": [
                {"id": runtime_id, "deps": [{"name": "katana_svg_engine", "pkg": ENGINE_ID}]},
                {"id": ENGINE_ID, "deps": [{"name": "svg_harfrust", "pkg": f"{REGISTRY}#harfrust@0.12.0"}, {"name": "harfrust", "pkg": f"{REGISTRY}#harfrust@0.16.2"}, {"name": "skrifa", "pkg": f"{REGISTRY}#skrifa@0.50.0"}]},
            ]},
        }

    def test_registry_engine_and_font_closure_pass(self) -> None:
        MODULE.verify_split_svg(self.root, self.metadata())

    def test_missing_engine_alias_fails_closed(self) -> None:
        manifest = self.root / "registry/katana-svg-engine/Cargo.toml"
        manifest.write_text(manifest.read_text(encoding="utf-8").split("[dependencies.svg_harfrust]")[0], encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "manifest dependency"):
            MODULE.verify_split_svg(self.root, self.metadata(alias=False))

    def test_lock_checksum_or_source_proof_mismatch_fails_closed(self) -> None:
        lock = self.root / "Cargo.lock"
        lock.write_text(lock.read_text(encoding="utf-8").replace("b" * 64, "f" * 64), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "source SHA or checksum"):
            MODULE.verify_split_svg(self.root, self.metadata())

    def test_previous_pinned_font_requirement_fails_closed(self) -> None:
        manifest = self.root / "registry/katana-svg-engine/Cargo.toml"
        body = manifest.read_text(encoding="utf-8")
        manifest.write_text(body.replace('"0.12.0"', '"=0.12.0"'), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "manifest dependency"):
            MODULE.verify_split_svg(self.root, self.metadata())

    def test_pinned_engine_requirement_fails_closed(self) -> None:
        metadata = self.metadata()
        packages = cast(list[dict[str, object]], metadata["packages"])
        dependencies = cast(list[dict[str, object]], packages[0]["dependencies"])
        dependencies[0]["req"] = f"={VERSION}"
        with self.assertRaisesRegex(ValueError, "approved registry requirement"):
            MODULE.verify_split_svg(self.root, metadata)

    def test_non_registry_engine_fails_closed(self) -> None:
        metadata = self.metadata()
        packages = cast(list[dict[str, object]], metadata["packages"])
        packages[1]["source"] = "git+https://github.com/example/katana-svg-engine"
        with self.assertRaisesRegex(ValueError, "approved registry package"):
            MODULE.verify_split_svg(self.root, metadata)


if __name__ == "__main__":
    unittest.main()
