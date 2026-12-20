from freshness_svg_case import CasesMixin
from typing import Any
from freshness_test_support import CargoMetadata
from freshness_test_support import freshness


class CoreCases(CasesMixin):
    def test_clean_resolved_dependencies_and_runtime_assets_pass(self) -> None:
        result, stdout, stderr = self.run_check(self.clean_responses())
        self.assertEqual(result, 0, stderr)
        self.assertIn(
            "utf8_iter 1.0.4 is retained to preserve the immutable HTML performance parent closure",
            stdout,
        )

    def test_ast_lint_hold_requires_exact_workspace_owner_and_candidate(self) -> None:
        manifest = self.root / "crates/kdr-linter/Cargo.toml"
        manifest.parent.mkdir(parents=True)
        manifest.write_text('[package]\nname = "kdr-linter"\nversion = "0.1.0"\n'
                            '[dependencies]\nkatana-ast-lint = { workspace = true }\n', encoding="utf-8")
        (self.root / "Cargo.toml").write_text(
            '[workspace]\nmembers = ["crates/kdr-linter"]\n'
            '[workspace.dependencies]\nkatana-ast-lint = "=0.5.3"\n', encoding="utf-8")
        registry = "registry+https://github.com/rust-lang/crates.io-index"
        owner_id, lint_id = "owner", registry + "#katana-ast-lint@0.5.3"
        metadata: CargoMetadata = {
            "workspace_members": [owner_id],
            "packages": [
                {"id": owner_id, "name": "kdr-linter", "source": None, "manifest_path": str(manifest),
                 "dependencies": [{"name": "katana-ast-lint", "rename": None, "kind": None,
                                   "target": None, "req": "=0.5.3", "source": registry}]},
                {"id": lint_id, "name": "katana-ast-lint", "version": "0.5.3", "source": registry},
            ],
            "resolve": {"nodes": [{"id": owner_id, "deps": [{"name": "katana_ast_lint", "pkg": lint_id,
                                  "dep_kinds": [{"kind": None, "target": None}]}]}]},
        }

        def held() -> bool:
            packages = freshness.rust_manifest_dependencies(self.root, metadata=metadata)
            return not freshness.is_stale(next(p for p in packages if p.name == "katana-ast-lint"), "0.5.4")

        self.assertTrue(held())
        package = next(p for p in freshness.rust_manifest_dependencies(self.root, metadata=metadata)
                       if p.name == "katana-ast-lint")
        self.assertFalse(freshness.is_stale(package, "0.5.5"))
        self.assertTrue(freshness.is_stale(package, "0.5.6"))
        direct: Any = metadata["packages"][0]["dependencies"][0]
        for field, value in [("rename", "other"), ("kind", "dev"), ("target", "cfg(unix)"),
                             ("req", "^0.5.3"), ("source", "git+https://example.test/lint")]:
            original = direct[field]
            direct[field] = value
            self.assertFalse(held(), field)
            direct[field] = original
        resolved: Any = metadata["packages"][1]
        for field, value in [("version", "0.5.4"), ("source", "git+https://example.test/lint")]:
            original = resolved[field]
            resolved[field] = value
            self.assertFalse(held(), field)
            resolved[field] = original
        edge: Any = metadata["resolve"]["nodes"][0]["deps"][0]
        edge["dep_kinds"] = [{"kind": "dev", "target": None}]
        self.assertFalse(held())
        edge["dep_kinds"] = [{"kind": None, "target": None}]
        metadata["packages"][0]["manifest_path"] = str(self.root / "other/Cargo.toml")
        self.assertFalse(held())
        metadata["packages"][0]["manifest_path"] = str(manifest)
        metadata["packages"][0]["name"] = "other"
        self.assertFalse(held())

    def test_skia_hold_is_scoped_to_verified_native_dependency_and_known_version(self) -> None:
        manifest = self.root / "crates/katana-render-runtime/Cargo.toml"
        manifest.parent.mkdir(parents=True)
        declaration = 'skia-safe = { version = "=0.156.0", default-features = false, features = ["binary-cache", "pdf"] }\n'
        target = 'cfg(any(target_os = "macos", target_os = "linux", target_os = "windows"))'
        manifest.write_text('[package]\nname = "katana-render-runtime"\nversion = "0.1.0"\n'
                            f"[target.'{target}'.dependencies]\n" + declaration,
                            encoding="utf-8")
        registry = "registry+https://github.com/rust-lang/crates.io-index"
        runtime_id = "runtime"
        skia_id = registry + "#skia-safe@0.156.0"
        metadata: CargoMetadata = {
            "workspace_members": [runtime_id],
            "packages": [
                {"id": runtime_id, "name": "katana-render-runtime", "manifest_path": str(manifest),
                 "dependencies": [{"name": "skia-safe", "rename": None, "kind": None,
                                   "target": target, "req": "=0.156.0", "source": registry}]},
                {"id": skia_id, "name": "skia-safe", "version": "0.156.0", "source": registry},
            ],
            "resolve": {"nodes": [{"id": runtime_id, "deps": [{"name": "skia_safe", "pkg": skia_id,
                          "dep_kinds": [{"kind": None, "target": target}]}]}]},
        }

        def skia_packages() -> list[Any]:
            return [p for p in freshness.rust_manifest_dependencies(self.root, metadata=metadata)
                    if p.name == "skia-safe"]

        package = skia_packages()[0]
        self.assertTrue(package.skia_hold_candidate)
        self.assertFalse(freshness.is_stale(package, "0.157.0"))
        self.assertTrue(freshness.is_stale(package, "0.157.1"))

        other = self.root / "crates/other/Cargo.toml"
        other.parent.mkdir(parents=True)
        other.write_text('[package]\nname = "other"\nversion = "0.1.0"\n[dependencies]\n' + declaration,
                         encoding="utf-8")
        candidates = skia_packages()
        self.assertEqual(len(candidates), 2)
        self.assertEqual(sum(freshness.is_stale(p, "0.157.0") for p in candidates), 1)

        metadata["packages"][1]["source"] = "git+https://example.test/skia"
        self.assertTrue(all(freshness.is_stale(p, "0.157.0") for p in skia_packages()))
        metadata["packages"][1]["source"] = registry
        metadata["resolve"]["nodes"][0]["deps"][0]["dep_kinds"] = [{"kind": None, "target": None}]
        self.assertTrue(all(freshness.is_stale(p, "0.157.0") for p in skia_packages()))
        metadata["resolve"]["nodes"][0]["deps"][0]["dep_kinds"] = [{"kind": None, "target": target}]
        manifest.write_text(manifest.read_text(encoding="utf-8").replace('"=0.156.0"', '"=0.155.0"'),
                            encoding="utf-8")
        self.assertTrue(all(freshness.is_stale(p, "0.157.0") for p in skia_packages()))
