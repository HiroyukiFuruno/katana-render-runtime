from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, TypedDict
from urllib.request import Request
from unittest.mock import patch

MODULE_PATH = Path(__file__).with_name("verify_dependency_freshness.py")
MODULE_SPEC = importlib.util.spec_from_file_location("verify_dependency_freshness", MODULE_PATH)
assert MODULE_SPEC is not None and MODULE_SPEC.loader is not None
freshness = importlib.util.module_from_spec(MODULE_SPEC)
sys.modules[MODULE_SPEC.name] = freshness
MODULE_SPEC.loader.exec_module(freshness)


class MetadataDependency(TypedDict, total=False):
    name: str
    rename: str | None
    pkg: str
    req: str
    source: str
    kind: str | None
    target: str | None
    dep_kinds: list[dict[str, str | None]]


class MetadataPackage(TypedDict, total=False):
    id: str
    name: str
    version: str
    source: str | None
    manifest_path: str
    dependencies: list[MetadataDependency]


class MetadataNode(TypedDict):
    id: str
    deps: list[MetadataDependency]


class MetadataResolve(TypedDict):
    nodes: list[MetadataNode]


class CargoMetadata(TypedDict):
    workspace_members: list[str]
    packages: list[MetadataPackage]
    resolve: MetadataResolve


def load_fallback_without_toml(module_name: str) -> ModuleType:
    fallback_spec = importlib.util.spec_from_file_location(module_name, MODULE_PATH)
    assert fallback_spec is not None and fallback_spec.loader is not None
    fallback = importlib.util.module_from_spec(fallback_spec)
    prior_module = sys.modules.get(module_name)
    sys.modules[module_name] = fallback
    original_resolver = importlib.import_module

    def reject_toml(name: str, package: str | None = None) -> ModuleType:
        if name in {"tomllib", "tomli"}:
            raise ModuleNotFoundError(name=name)
        return original_resolver(name, package)

    try:
        with patch.object(importlib, "import_module", reject_toml):
            fallback_spec.loader.exec_module(fallback)
    finally:
        if prior_module is None:
            sys.modules.pop(module_name, None)
        else:
            sys.modules[module_name] = prior_module
    return fallback


class DependencyFreshnessTest(unittest.TestCase):
    @staticmethod
    def runtime_catalog_source(
        version: str = "1.0.0",
        source: str = "",
        *,
        reverse_properties: bool = False,
    ) -> str:
        properties = [
            'kind: "mermaid"',
            'displayName: "Mermaid.js"',
            f'version: "{version}"',
            'checksum: "0123456789abcdef"',
            'fileName: "mermaid.min.js"',
            'rustVersionConst: "MERMAID_JS_VERSION"',
            'rustChecksumConst: "MERMAID_JS_CHECKSUM"',
            'rustDownloadConst: "MERMAID_DOWNLOAD_URL"',
            'latestUrl: "https://example.test/runtime"',
            'releasePageUrl: (value: string) => `https://example.test/${value}`',
            'downloadUrl: (value: string) => `https://example.test/${value}`',
        ]
        if source:
            properties.insert(-2, source)
        if reverse_properties:
            properties.reverse()
        return "const DEFINITIONS: RuntimeAssetDefinition[] = [{\n" + ",\n".join(
            f"  {property}" for property in properties
        ) + "\n}];\n"

    def test_fetch_authenticates_only_exact_github_api_origin(self) -> None:
        seen_headers: list[dict[str, str]] = []

        class Response(io.BytesIO):
            status = 200

        class Opener:
            def open(self, req: Request, timeout: int) -> Response:
                seen_headers.append(dict(req.header_items()))
                return Response(b"{}")

        with patch.dict(os.environ, {"GH_TOKEN": "secret-gh-token", "GITHUB_TOKEN": "fallback-token"}):
            with patch.object(freshness.request, "build_opener", return_value=Opener()):
                for url in (
                    "https://api.github.com/repos/jgraph/drawio/releases/latest",
                    "https://crates.io/api/v1/crates/serde",
                    "https://api.github.com.evil.test/repos/example",
                    "http://api.github.com/repos/example",
                    "https://api.github.com:444/repos/example",
                ):
                    freshness.fetch(url)

        self.assertEqual(seen_headers[0].get("Authorization"), "Bearer secret-gh-token")
        self.assertTrue(all("Authorization" not in headers for headers in seen_headers[1:]))

    def test_fetch_uses_github_token_when_gh_token_is_absent(self) -> None:
        class Response(io.BytesIO):
            status = 200

        class Opener:
            def open(self, req: Request, timeout: int) -> Response:
                self.headers = dict(req.header_items())
                return Response(b"{}")

        opener = Opener()
        with patch.dict(os.environ, {"GITHUB_TOKEN": "fallback-token"}, clear=True):
            with patch.object(freshness.request, "build_opener", return_value=opener):
                freshness.fetch("https://api.github.com/repos/example/repo/releases/latest")
        self.assertEqual(opener.headers.get("Authorization"), "Bearer fallback-token")

    def test_fetch_rejects_invalid_token_without_exposing_it_or_opening_request(self) -> None:
        for token in ("secret\nvalue", "secret\rvalue", "secret\x01value", "secret value", "secret-é"):
            with self.subTest(token=repr(token)):
                with patch.dict(os.environ, {"GH_TOKEN": token}, clear=True):
                    with patch.object(freshness.request, "build_opener") as build_opener:
                        with self.assertRaises(ValueError) as error:
                            freshness.fetch("https://api.github.com/repos/example/repo/releases/latest")
                self.assertNotIn(token, str(error.exception))
                build_opener.assert_not_called()

    def test_fetch_without_github_token_remains_anonymous(self) -> None:
        class Response(io.BytesIO):
            status = 200

        class Opener:
            def open(self, req: Request, timeout: int) -> Response:
                self.headers = dict(req.header_items())
                return Response(b"{}")

        opener = Opener()
        with patch.dict(os.environ, {}, clear=True):
            with patch.object(freshness.request, "build_opener", return_value=opener):
                freshness.fetch("https://api.github.com/repos/example/repo/releases/latest")
        self.assertNotIn("Authorization", opener.headers)

    def test_redirect_handler_strips_authorization(self) -> None:
        original = freshness.request.Request(
            "https://api.github.com/repos/example/repo/releases/latest",
            headers={"Authorization": "Bearer secret-gh-token"},
        )
        handler = freshness._StripAuthorizationRedirectHandler()
        for target in (
            "https://attacker.example/collect",
            "https://api.github.com/repos/example/repo/redirected",
        ):
            with self.subTest(target=target):
                redirected = handler.redirect_request(original, None, 302, "Found", {}, target)
                self.assertIsNotNone(redirected)
                self.assertNotIn("Authorization", dict(redirected.header_items()))

    def test_python310_fallback_reads_single_quoted_alternate_registry_dependency(self) -> None:
        fallback_name = "verify_dependency_freshness_py310_fallback"
        fallback = load_fallback_without_toml(fallback_name)
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n"
            "[workspace.dependencies]\n"
            "renamed = { package = 'private-serde', version = '1', registry = 'private' }\n",
            encoding="utf-8",
        )
        dependencies = fallback.rust_alternate_registry_dependencies(self.root)
        self.assertEqual(dependencies[0].registry, "private")
        self.assertEqual(dependencies[0].package.name, "private-serde")
        self.assertEqual(dependencies[0].package.current, "1.0.0")

    def test_python310_fallback_reads_multiline_virtual_workspace_dependencies(self) -> None:
        fallback_name = "verify_dependency_freshness_virtual_workspace_fallback"
        fallback = load_fallback_without_toml(fallback_name)
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n"
            "[workspace.dependencies]\n"
            "serde = { version = \"\"\"\\\n"
            "1.0.0\\\n"
            "\"\"\", features = ['derive'] }\n"
            "[workspace.dependencies.renamed]\n"
            "package = 'serde_json'\n"
            "version = '2.0.0'\n",
            encoding="utf-8",
        )
        dependencies = fallback.rust_manifest_dependencies(self.root)
        self.assertEqual(
            [(dependency.name, dependency.current) for dependency in dependencies],
            [("serde", "1.0.0"), ("serde_json", "2.0.0")],
        )

    def test_forced_fallback_restores_existing_module_binding_and_paths(self) -> None:
        name = "verify_dependency_freshness_existing_fallback"
        existing = ModuleType(name)
        before = sys.path.copy()
        with patch.dict(sys.modules, {name: existing}):
            fallback = load_fallback_without_toml(name)
            self.assertIs(sys.modules[name], existing)
        self.assertIsNot(fallback, existing)
        self.assertEqual(sys.path, before)

    def test_semver_prerelease_precedence(self) -> None:
        versions = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0"]
        for index in range(len(versions) - 1):
            older, newer = versions[index], versions[index + 1]
            with self.subTest(older=older, newer=newer):
                self.assertLess(freshness.Version.parse(older), freshness.Version.parse(newer))
        self.assertLess(freshness.Version.parse("1.0.0-99"), freshness.Version.parse("1.0.0-A"))
        self.assertLess(freshness.Version.parse("1.0.0-alpha.2"), freshness.Version.parse("1.0.0-alpha.11"))
        self.assertLess(freshness.Version.parse("1.0.0-alpha.11"), freshness.Version.parse("1.0.0-alpha.beta"))
        self.assertLess(freshness.Version.parse("1.0.0-alpha.1"), freshness.Version.parse("1.0.0-alpha.1.1"))
        self.assertEqual(freshness.Version.parse("1.0.0+001"), freshness.Version.parse("1.0.0+other"))

    def test_invalid_semver_identifiers_are_rejected(self) -> None:
        for value in ["01.0.0", "1.0.0-01", "1.0.0-alpha..1", "1.0.0+build..1", "١.0.0"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                freshness.Version.parse(value)

    def test_latest_parses_each_supported_dependency_ecosystem(self) -> None:
        responses = {
            "https://crates.io/api/v1/crates/serde": json.dumps(
                {"crate": {"newest_version": "1.2.0"}}
            ).encode("utf-8"),
            "https://registry.npmjs.org/@scope%2Fexample/latest": json.dumps(
                {"version": "2.3.0"}
            ).encode("utf-8"),
            "https://example.test/drawio": json.dumps({"tag_name": "v3.4.0"}).encode("utf-8"),
            "https://example.test/plantuml": b"<metadata><version>1.0.0</version><version>1.1.0</version></metadata>",
            "https://example.test/mermaid": json.dumps({"version": "4.5.0"}).encode("utf-8"),
        }

        def fake_fetch(url: str) -> bytes:
            return responses[url]

        packages = [
            freshness.Package("Rust", "serde", "1.0.0"),
            freshness.Package("JavaScript", "@scope/example", "2.0.0"),
            freshness.Package("Runtime asset", "drawio|https://example.test/drawio", "3.0.0"),
            freshness.Package("Runtime asset", "plantuml|https://example.test/plantuml", "1.0.0"),
            freshness.Package("Runtime asset", "mermaid|https://example.test/mermaid", "4.0.0"),
        ]
        with patch.object(freshness, "fetch", fake_fetch):
            self.assertEqual([freshness.latest(package) for package in packages], [
                "1.2.0", "2.3.0", "3.4.0", "1.1.0", "4.5.0"
            ])

    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        (self.root / "crates/renderer").mkdir(parents=True)
        (self.root / "scripts/runtime-assets").mkdir(parents=True)
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"1\"\n",
            encoding="utf-8",
        )
        (self.root / "crates/renderer/Cargo.toml").write_text(
            "[package]\nname = \"renderer\"\nversion = \"0.1.0\"\n[dependencies]\nserde = { workspace = true }\n",
            encoding="utf-8",
        )
        (self.root / "Cargo.lock").write_text(
            "version = 4\n[[package]]\nname = \"serde\"\nversion = \"1.0.0\"\nsource = \"registry+https://github.com/rust-lang/crates.io-index\"\n",
            encoding="utf-8",
        )
        (self.root / "package.json").write_text(json.dumps({"devDependencies": {"example": "1.0.0"}}), encoding="utf-8")
        (self.root / "bun.lock").write_text(json.dumps({"packages": {"example": ["example@1.0.0", "", {}]}}), encoding="utf-8")
        (self.root / "scripts/runtime-assets/runtime-asset-common.ts").write_text(
            self.runtime_catalog_source(),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    @staticmethod
    def metadata_for_direct_serde(version: str = "1.0.0") -> CargoMetadata:
        member_id = "path+file:///workspace/crates/renderer#renderer@0.1.0"
        serde_id = f"registry+https://github.com/rust-lang/crates.io-index#serde@{version}"
        return {
            "workspace_members": [member_id],
            "packages": [
                {"id": member_id, "name": "renderer", "version": "0.1.0", "source": None},
                {"id": serde_id, "name": "serde", "version": version, "source": "registry+https://github.com/rust-lang/crates.io-index"},
            ],
            "resolve": {"nodes": [{"id": member_id, "deps": [{"name": "serde", "pkg": serde_id}]}]},
        }

    def run_check(
        self,
        responses: dict[str, object],
        metadata: CargoMetadata | None = None,
        rust_fresh: bool = True,
        javascript_fresh: bool = True,
    ) -> tuple[int, str, str]:
        def fake_fetch(url: str) -> bytes:
            response = responses[url]
            if isinstance(response, Exception):
                raise response
            return json.dumps(response).encode("utf-8")

        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.object(freshness, "fetch", fake_fetch),
            patch.object(freshness, "cargo_metadata", return_value=metadata or self.metadata_for_direct_serde()),
            patch.object(freshness, "verify_current_utf8_iter_retention"),
            patch.object(freshness, "rust_lock_is_latest_compatible", return_value=rust_fresh),
            patch.object(freshness, "js_lock_is_latest_compatible", return_value=javascript_fresh),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            result = freshness.main([str(self.root)])
        return result, stdout.getvalue(), stderr.getvalue()

    @staticmethod
    def clean_responses() -> dict[str, object]:
        return {
            "https://crates.io/api/v1/crates/serde": {"crate": {"newest_version": "1.0.0"}},
            "https://registry.npmjs.org/example/latest": {"version": "1.0.0"},
            "https://example.test/runtime": {"version": "1.0.0"},
        }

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

    @staticmethod
    def metadata_for_krr_usvg_skrifa(
        root: Path,
    ) -> CargoMetadata:
        registry = "registry+https://github.com/rust-lang/crates.io-index"
        runtime_id = "path+file:///workspace/crates/katana-render-runtime#katana-render-runtime@0.1.0"
        skrifa_id = f"{registry}#skrifa@0.50.0"
        harfrust_id = f"{registry}#harfrust@0.12.0"
        return {
            "workspace_members": [runtime_id],
            "packages": [
                {
                    "id": runtime_id,
                    "name": "katana-render-runtime",
                    "version": "0.1.0",
                    "source": None,
                    "manifest_path": str(root / "crates/katana-render-runtime/Cargo.toml"),
                    "dependencies": [
                        {"name": "skrifa", "source": registry, "req": "^0.50", "kind": None},
                        {
                            "name": "harfrust",
                            "rename": "svg_harfrust",
                            "source": registry,
                            "req": "^0.12.0",
                            "kind": None,
                        },
                    ],
                },
                {
                    "id": skrifa_id,
                    "name": "skrifa",
                    "version": "0.50.0",
                    "source": registry,
                    "manifest_path": "/registry/skrifa/Cargo.toml",
                    "dependencies": [],
                },
                {
                    "id": harfrust_id,
                    "name": "harfrust",
                    "version": "0.12.0",
                    "source": registry,
                    "manifest_path": "/registry/harfrust/Cargo.toml",
                    "dependencies": [],
                },
            ],
            "resolve": {
                "nodes": [
                    {
                        "id": runtime_id,
                        "deps": [
                            {"name": "skrifa", "pkg": skrifa_id, "dep_kinds": [{"kind": None}]},
                            {
                                "name": "svg_harfrust",
                                "pkg": harfrust_id,
                                "dep_kinds": [{"kind": None}],
                            },
                        ],
                    },
                    {"id": skrifa_id, "deps": []},
                ]
            },
        }

    def test_verified_krr_pair_skips_only_its_direct_skrifa_requirement(self) -> None:
        krr_manifest = self.write_krr_skrifa_manifest("0.50")
        other_manifest = self.root / "crates/other/Cargo.toml"
        other_manifest.parent.mkdir(parents=True)
        other_manifest.write_text(
            '[package]\nname = "other"\nversion = "0.1.0"\n'
            '[dependencies]\nskrifa = "=0.44"\nusvg = "=0.48.1"\n',
            encoding="utf-8",
        )
        diagnostic_manifest = self.root / "tmp/diagnostic/Cargo.toml"
        diagnostic_manifest.parent.mkdir(parents=True)
        diagnostic_manifest.write_text(
            '[package]\nname = "diagnostic"\nversion = "0.1.0"\n'
            '[dependencies]\nskrifa = "=0.44"\n',
            encoding="utf-8",
        )

        metadata = self.metadata_for_krr_usvg_skrifa(self.root)
        coupled_manifest = freshness.verified_krr_usvg_skrifa_manifest(self.root, metadata)
        self.assertEqual(coupled_manifest, krr_manifest.resolve())
        dependencies = freshness.rust_manifest_dependencies(self.root, coupled_manifest)
        self.assertEqual(
            [(dependency.name, dependency.current, dependency.requirement_operator) for dependency in dependencies],
            [("serde", "1.0.0", None), ("skrifa", "0.44.0", "="), ("usvg", "0.48.1", "=")],
        )

    def write_krr_skrifa_manifest(self, requirement: str, harfrust_requirement: str = "^0.12.0") -> Path:
        krr_manifest = self.root / "crates/katana-render-runtime/Cargo.toml"
        krr_manifest.parent.mkdir(parents=True, exist_ok=True)
        krr_manifest.write_text(
            '[package]\nname = "katana-render-runtime"\nversion = "0.1.0"\n'
            f'[dependencies]\nskrifa = "{requirement}"\n'
            f'svg_harfrust = {{ package = "harfrust", version = "{harfrust_requirement}" }}\n',
            encoding="utf-8",
        )
        engine = self.root / "crates/katana-render-runtime/vendor/svg-engine"
        (engine / "usvg").mkdir(parents=True, exist_ok=True)
        (engine / "resvg").mkdir(parents=True, exist_ok=True)
        (engine / "usvg/lib.rs").write_text("pub struct EmbeddedUsvg;\n", encoding="utf-8")
        (engine / "resvg/lib.rs").write_text("pub struct EmbeddedResvg;\n", encoding="utf-8")
        (engine / "PROVENANCE.json").write_text(
            json.dumps(
                {
                    "schema": "krr-svg-engine-source-provenance-v1",
                    "sourceCommit": "c01f0165059e472f45472cccddc573d32c13548a",
                    "licenseExpression": "Apache-2.0 OR MIT",
                    "sourceFileCount": 48,
                }
            ),
            encoding="utf-8",
        )
        return krr_manifest

    def test_non_krr_fixture_does_not_require_a_skrifa_pair(self) -> None:
        self.assertIsNone(freshness.verified_krr_usvg_skrifa_manifest(self.root, self.metadata_for_direct_serde()))

    def test_embedded_skrifa_resolution_mismatch_fails_closed(self) -> None:
        self.write_krr_skrifa_manifest("0.50")
        metadata = self.metadata_for_krr_usvg_skrifa(self.root)
        old_id = "registry+https://github.com/rust-lang/crates.io-index#skrifa@0.49.0"
        metadata["packages"].append(
            {"id": old_id, "name": "skrifa", "version": "0.49.0", "source": "registry+https://github.com/rust-lang/crates.io-index"}
        )
        metadata["resolve"]["nodes"].append({"id": old_id, "deps": []})
        metadata["resolve"]["nodes"][0]["deps"][0]["pkg"] = old_id
        with self.assertRaisesRegex(ValueError, "not compatible"):
            freshness.verified_krr_usvg_skrifa_manifest(self.root, metadata)

    def test_embedded_source_missing_fails_closed(self) -> None:
        self.write_krr_skrifa_manifest("0.50")
        metadata = self.metadata_for_krr_usvg_skrifa(self.root)
        (self.root / "crates/katana-render-runtime/vendor/svg-engine/usvg/lib.rs").unlink()
        with self.assertRaisesRegex(ValueError, "source is missing"):
            freshness.verified_krr_usvg_skrifa_manifest(self.root, metadata)

    def test_embedded_provenance_corruption_fails_closed(self) -> None:
        self.write_krr_skrifa_manifest("0.50")
        provenance = self.root / "crates/katana-render-runtime/vendor/svg-engine/PROVENANCE.json"
        provenance.write_text(
            json.dumps(
                {
                    "schema": "krr-svg-engine-source-provenance-v1",
                    "sourceCommit": "unexpected",
                    "licenseExpression": "Apache-2.0 OR MIT",
                    "sourceFileCount": 48,
                }
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "unexpected source commit"):
            freshness.verified_krr_usvg_skrifa_manifest(
                self.root, self.metadata_for_krr_usvg_skrifa(self.root)
            )

    def test_embedded_skrifa_requirement_and_old_dependency_fail_closed(self) -> None:
        self.write_krr_skrifa_manifest("0.50")
        metadata = self.metadata_for_krr_usvg_skrifa(self.root)
        metadata["packages"][0]["dependencies"][0]["req"] = "^0.49"
        with self.assertRaisesRegex(ValueError, "KRR direct skrifa requirement"):
            freshness.verified_krr_usvg_skrifa_manifest(self.root, metadata)
        self.write_krr_skrifa_manifest("0.50")
        (self.root / "crates/katana-render-runtime/Cargo.toml").write_text(
            '[package]\nname = "katana-render-runtime"\nversion = "0.1.0"\n'
            '[dependencies]\nskrifa = "^0.50"\nusvg = { path = "../usvg" }\n',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "external resvg/usvg"):
            freshness.verified_krr_usvg_skrifa_manifest(self.root, self.metadata_for_krr_usvg_skrifa(self.root))

    def test_embedded_harfrust_alias_contract_rejects_invalid_shape(self) -> None:
        cases = (
            (
                "requirement",
                lambda metadata: metadata["packages"][0]["dependencies"][1].__setitem__("req", "^0.13"),
                "alias requirement",
            ),
            (
                "metadata-shape",
                lambda metadata: metadata["packages"][0]["dependencies"][1].__setitem__("name", "wrong-package"),
                "direct normal SVG HarfRust alias",
            ),
            ("package", lambda metadata: self._rewrite_alias_manifest_package("wrong-package"), "alias"),
            (
                "resolved-version",
                lambda metadata: self._rewrite_harfrust_package(metadata, "0.13.0"),
                "0.12 API",
            ),
            (
                "registry",
                lambda metadata: self._rewrite_harfrust_package(
                    metadata, "0.12.0", "git+https://example.test/harfrust"
                ),
                "approved registry",
            ),
            (
                "edge",
                lambda metadata: metadata["resolve"]["nodes"][0]["deps"][1].__setitem__("pkg", "missing"),
                "resolved KRR SVG HarfRust alias",
            ),
            ("missing", lambda metadata: self._remove_alias_manifest(), "alias"),
        )
        for _, mutate, message in cases:
            with self.subTest(message=message):
                self.write_krr_skrifa_manifest("0.50")
                metadata = self.metadata_for_krr_usvg_skrifa(self.root)
                mutate(metadata)
                with self.assertRaisesRegex(ValueError, message):
                    freshness.verified_krr_usvg_skrifa_manifest(self.root, metadata)

        self.write_krr_skrifa_manifest("0.50", harfrust_requirement="^0.13")
        with self.assertRaisesRegex(ValueError, "alias requirement"):
            freshness.verified_krr_usvg_skrifa_manifest(
                self.root, self.metadata_for_krr_usvg_skrifa(self.root)
            )

        self.write_krr_skrifa_manifest("0.50", harfrust_requirement="^0.12.99")
        with self.assertRaisesRegex(ValueError, "does not match"):
            freshness.verified_krr_usvg_skrifa_manifest(
                self.root, self.metadata_for_krr_usvg_skrifa(self.root)
            )

        self.write_krr_skrifa_manifest("0.50", harfrust_requirement="^0.12.99")
        metadata = self.metadata_for_krr_usvg_skrifa(self.root)
        metadata["packages"][0]["dependencies"][1]["req"] = "^0.12.99"
        with self.assertRaisesRegex(ValueError, "0.12 API"):
            freshness.verified_krr_usvg_skrifa_manifest(self.root, metadata)

    def _rewrite_alias_manifest_package(self, package: str) -> None:
        manifest = self.root / "crates/katana-render-runtime/Cargo.toml"
        manifest.write_text(
            manifest.read_text(encoding="utf-8").replace('package = "harfrust"', f'package = "{package}"'),
            encoding="utf-8",
        )

    def _remove_alias_manifest(self) -> None:
        manifest = self.root / "crates/katana-render-runtime/Cargo.toml"
        manifest.write_text(
            manifest.read_text(encoding="utf-8").replace(
                'svg_harfrust = { package = "harfrust", version = "^0.12.0" }\n', ""
            ),
            encoding="utf-8",
        )

    @staticmethod
    def _rewrite_harfrust_package(metadata: CargoMetadata, version: str, source: str | None = None) -> None:
        package = next(package for package in metadata["packages"] if package["name"] == "harfrust")
        package["version"] = version
        if source is not None:
            package["source"] = source

    def test_stale_direct_rust_manifest_dependency_rejects_release(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"=1.0.0\"\n",
            encoding="utf-8",
        )
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.1.0"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency serde: 1.0.0 -> 1.1.0", stderr)
        self.assertIn("just depends-update-all", stderr)

    def test_target_specific_rust_manifest_dependencies_are_collected(self) -> None:
        (self.root / "crates/renderer/Cargo.toml").write_text(
            """[package]
name = "renderer"
version = "0.1.0"

[target.'cfg(unix)'.dependencies]
target-runtime = "=1.0.0"

[target.'cfg(unix)'.dev-dependencies]
target-test = "=2.0.0"

[target.'cfg(unix)'.build-dependencies]
target-build = "=3.0.0"
""",
            encoding="utf-8",
        )
        dependencies = freshness.rust_manifest_dependencies(self.root)
        self.assertEqual(
            [(dependency.name, dependency.current) for dependency in dependencies],
            [
                ("serde", "1.0.0"),
                ("target-build", "3.0.0"),
                ("target-runtime", "1.0.0"),
                ("target-test", "2.0.0"),
            ],
        )

    def test_alternate_registry_dependency_is_deferred_to_cargo_resolution(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n"
            "[workspace.dependencies]\nserde = { version = \"1\", registry = \"private\" }\n",
            encoding="utf-8",
        )
        (self.root / "crates/renderer/Cargo.toml").write_text(
            "[package]\nname = \"renderer\"\nversion = \"0.1.0\"\n"
            "[dependencies]\nserde = { workspace = true }\n",
            encoding="utf-8",
        )
        dependencies = freshness.rust_manifest_dependencies(self.root)
        self.assertEqual(dependencies, [])

        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = AssertionError(
            "alternate registry dependency queried crates.io"
        )
        with patch.object(freshness, "cargo_registry_latest", return_value="1.0.0"):
            result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 0, stderr)

    def test_alternate_registry_dependency_is_collected_for_breaking_update_check(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n"
            "[workspace.dependencies]\nrenamed = { package = \"private-serde\", version = \"1\", registry = \"private\" }\n",
            encoding="utf-8",
        )
        dependencies = freshness.rust_alternate_registry_dependencies(self.root)
        self.assertEqual(len(dependencies), 1)
        self.assertEqual(dependencies[0].registry, "private")
        self.assertEqual(dependencies[0].package.name, "private-serde")
        self.assertEqual(dependencies[0].package.current, "1.0.0")
        self.assertEqual(dependencies[0].package.incompatible_prefix_length, 1)

    def test_alternate_registry_breaking_update_rejects_release(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n"
            "[workspace.dependencies]\nserde = { version = \"1\", registry = \"private\" }\n",
            encoding="utf-8",
        )
        dependencies = freshness.rust_alternate_registry_dependencies(self.root)
        with patch.object(freshness, "cargo_registry_latest", return_value="2.0.0"):
            self.assertFalse(freshness.rust_alternate_registries_are_fresh(self.root, dependencies))
        with patch.object(freshness, "cargo_registry_latest", return_value="1.9.0"):
            self.assertTrue(freshness.rust_alternate_registries_are_fresh(self.root, dependencies))

    def test_benchmark_baseline_registry_pin_is_retained_only_with_original_checksum(self) -> None:
        harness = self.root / "scripts/html/performance-harness"
        harness.mkdir(parents=True)
        (harness / "Cargo.toml").write_text(
            '[dependencies]\n'
            'baseline = { package = "katana-render-runtime", version = "=0.4.23", '
            'registry = "crates-io", optional = true }\n',
            encoding="utf-8",
        )
        parent = (
            'version = 4\n[[package]]\nname = "katana-render-runtime"\nversion = "0.4.23"\n'
            'source = "registry+https://github.com/rust-lang/crates.io-index"\n'
            f'checksum = "{"a" * 64}"\n'
        ).encode()
        lock = harness / "Cargo.lock"
        lock.write_bytes(parent)
        with patch.object(freshness, "load_pinned_parent_lock", return_value=parent):
            self.assertEqual(freshness.rust_alternate_registry_dependencies(self.root), [])
            lock.write_bytes(parent.replace(b"a" * 64, b"b" * 64))
            with self.assertRaisesRegex(ValueError, "baseline package differs"):
                freshness.rust_alternate_registry_dependencies(self.root)

    def test_alternate_registry_compound_requirement_uses_its_upper_bound(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\n"
            "serde = { version = \">=1, <2\", registry = \"private\" }\n",
            encoding="utf-8",
        )
        dependencies = freshness.rust_alternate_registry_dependencies(self.root)
        self.assertEqual(dependencies[0].package.cargo_requirement, ">=1, <2")
        with patch.object(freshness, "cargo_registry_latest", return_value="1.9.0"):
            self.assertTrue(freshness.rust_alternate_registries_are_fresh(self.root, dependencies))
        with patch.object(freshness, "cargo_registry_latest", return_value="2.0.0"):
            self.assertFalse(freshness.rust_alternate_registries_are_fresh(self.root, dependencies))

    def test_alternate_registry_compound_prerelease_rejects_different_release_tuple(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\n"
            'private-serde = { version = ">=1.0.0-alpha, <2", registry = "private" }\n',
            encoding="utf-8",
        )
        dependencies = freshness.rust_alternate_registry_dependencies(self.root)
        self.assertEqual(dependencies[0].package.cargo_requirement, ">=1.0.0-alpha, <2")
        with patch.object(freshness, "cargo_registry_latest", return_value="1.0.0-beta"):
            self.assertTrue(freshness.rust_alternate_registries_are_fresh(self.root, dependencies))
        with patch.object(freshness, "cargo_registry_latest", return_value="1.0.1-alpha"):
            self.assertFalse(freshness.rust_alternate_registries_are_fresh(self.root, dependencies))

    def test_alternate_registry_partial_exact_requirement_rejects_a_new_minor(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\n"
            "serde = { version = \"=1.2\", registry = \"private\" }\n",
            encoding="utf-8",
        )
        dependencies = freshness.rust_alternate_registry_dependencies(self.root)
        self.assertEqual(dependencies[0].package.incompatible_prefix_length, 2)
        with patch.object(freshness, "cargo_registry_latest", return_value="1.2.9"):
            self.assertTrue(freshness.rust_alternate_registries_are_fresh(self.root, dependencies))
        with patch.object(freshness, "cargo_registry_latest", return_value="1.3.0"):
            self.assertFalse(freshness.rust_alternate_registries_are_fresh(self.root, dependencies))

    def test_alternate_registry_query_is_registry_aware_and_does_not_expose_error_output(self) -> None:
        dependency = freshness.AlternateRegistryDependency(
            freshness.Package("Rust manifest dependency", "private-serde", "1.0.0", 1),
            "private",
        )
        completed = SimpleNamespace(returncode=0, stdout='private-serde = "2.0.0" # private\n', stderr="token=secret")
        with patch.object(freshness.subprocess, "run", return_value=completed) as run:
            self.assertEqual(freshness.cargo_registry_latest(self.root, dependency), "2.0.0")
        command = run.call_args.args[0]
        self.assertIn("--registry", command)
        self.assertIn("private", command)
        self.assertNotIn("secret", command)

        failed = SimpleNamespace(returncode=1, stdout="", stderr="token=secret")
        with patch.object(freshness.subprocess, "run", return_value=failed):
            with self.assertRaisesRegex(ValueError, "Cargo registry query failed") as raised:
                freshness.cargo_registry_latest(self.root, dependency)
        self.assertNotIn("secret", str(raised.exception))

    def test_alternate_registry_index_url_uses_index_option(self) -> None:
        index_url = "sparse+https://registry.example.test/index/"
        dependency = freshness.AlternateRegistryDependency(
            freshness.Package("Rust manifest dependency", "private-serde", "1.0.0", 1),
            index_url,
        )
        completed = SimpleNamespace(returncode=0, stdout='private-serde = "2.0.0"\n', stderr="")
        with patch.object(freshness.subprocess, "run", return_value=completed) as run:
            self.assertEqual(freshness.cargo_registry_latest(self.root, dependency), "2.0.0")
        command = run.call_args.args[0]
        self.assertIn("--index", command)
        self.assertIn(index_url, command)
        self.assertNotIn("--registry", command)

    def test_stale_incompatible_rust_manifest_dependency_rejects_release(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"1.0.0\"\n",
            encoding="utf-8",
        )
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "2.0.0"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency serde: 1.0.0 -> 2.0.0", stderr)
        self.assertIn("just depends-update-all", stderr)

    def test_tilde_requirement_preserves_operator_and_rejects_next_minor(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"~1.2\"\n",
            encoding="utf-8",
        )
        dependency = freshness.rust_manifest_dependencies(self.root)[0]
        self.assertEqual(dependency.requirement_operator, "~")
        self.assertEqual(dependency.current, "1.2.0")
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.3.0"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency serde: 1.2.0 -> 1.3.0", stderr)

    def test_tilde_requirement_with_patch_defers_same_minor_patch_update(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"~1.2.3\"\n",
            encoding="utf-8",
        )
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.2.4"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 0, stderr)

    def test_tilde_major_requirement_rejects_the_next_major(self) -> None:
        self.assertTrue(
            freshness.cargo_requirement_matches("~1", freshness.Version.parse("1.9.9"))
        )
        self.assertFalse(
            freshness.cargo_requirement_matches("~1", freshness.Version.parse("2.0.0"))
        )

    def test_partial_strict_greater_requirement_uses_its_declared_precision(self) -> None:
        for requirement, rejected, accepted in [
            (">1", "1.99.99", "2.0.0"),
            (">1.2", "1.2.99", "1.3.0"),
        ]:
            with self.subTest(requirement=requirement):
                self.assertFalse(
                    freshness.cargo_requirement_matches(requirement, freshness.Version.parse(rejected))
                )
                self.assertTrue(
                    freshness.cargo_requirement_matches(requirement, freshness.Version.parse(accepted))
                )

    def test_wildcard_comparator_preserves_its_lower_bound_operator(self) -> None:
        self.assertTrue(
            freshness.cargo_requirement_matches(">=1.2.*", freshness.Version.parse("1.3.0"))
        )
        self.assertFalse(
            freshness.cargo_requirement_matches(">=1.2.*", freshness.Version.parse("1.1.9"))
        )

    def test_full_version_without_operator_uses_an_implicit_caret(self) -> None:
        dependency = freshness.cargo_requirement_package("serde", "1.2.3")
        self.assertEqual(dependency.incompatible_prefix_length, 1)
        self.assertFalse(freshness.is_stale(dependency, "1.9.0"))
        self.assertTrue(freshness.is_stale(dependency, "2.0.0"))

    def test_partial_exact_requirement_rejects_a_new_minor(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"=1.2\"\n",
            encoding="utf-8",
        )
        dependency = freshness.rust_manifest_dependencies(self.root)[0]
        self.assertEqual(dependency.incompatible_prefix_length, 2)
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.3.0"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency serde: 1.2.0 -> 1.3.0", stderr)

    def test_partial_exact_requirement_defers_same_minor_patch_update(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"=1.2\"\n",
            encoding="utf-8",
        )
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.2.9"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 0, stderr)

    def test_prerelease_cargo_requirement_uses_cargo_prerelease_rules(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\n"
            "serde = \"1.0.0-alpha\"\n",
            encoding="utf-8",
        )
        dependency = freshness.rust_manifest_dependencies(self.root)[0]
        self.assertEqual(dependency.current, "1.0.0-alpha")
        self.assertEqual(dependency.cargo_requirement, "1.0.0-alpha")
        self.assertTrue(freshness.cargo_requirement_matches("1.0.0-alpha", freshness.Version.parse("1.0.0-beta")))
        self.assertFalse(freshness.cargo_requirement_matches("1.0.0-alpha", freshness.Version.parse("1.0.1-alpha")))
        self.assertTrue(freshness.cargo_requirement_matches("1.0.0-alpha", freshness.Version.parse("1.2.0")))
        self.assertFalse(freshness.cargo_requirement_matches("=1.0.0-alpha", freshness.Version.parse("1.0.0")))
        self.assertTrue(freshness.cargo_requirement_matches(">=1.0.0-alpha", freshness.Version.parse("1.0.0")))
        self.assertTrue(
            freshness.cargo_requirement_matches(
                ">=1.0.0-alpha, <2", freshness.Version.parse("1.0.0-beta")
            )
        )
        self.assertFalse(
            freshness.cargo_requirement_matches(
                ">=1.0.0-alpha, <2", freshness.Version.parse("1.0.1-alpha")
            )
        )
        self.assertTrue(
            freshness.cargo_requirement_matches(
                ">=1.0.0-alpha, <2", freshness.Version.parse("1.1.0")
            )
        )
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.0.1-alpha"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency serde: 1.0.0-alpha -> 1.0.1-alpha", stderr)

    def test_cargo_build_metadata_requirements_preserve_semver_precedence(self) -> None:
        for requirement, accepted, rejected in [
            ("=1.0.0+manifest", "1.0.0+registry", "1.0.1+registry"),
            ("1.0.0+manifest", "1.9.0+registry", "2.0.0+registry"),
            (">=1.0.0+lower, <2.0.0+upper", "1.5.0+registry", "2.0.0+registry"),
            ("=1.0.0-alpha+manifest", "1.0.0-alpha+registry", "1.0.0-beta+registry"),
        ]:
            with self.subTest(requirement=requirement):
                self.assertTrue(
                    freshness.cargo_requirement_matches(
                        requirement, freshness.Version.parse(accepted)
                    )
                )
                self.assertFalse(
                    freshness.cargo_requirement_matches(
                        requirement, freshness.Version.parse(rejected)
                    )
                )

        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\n"
            'serde = "=1.0.0+manifest"\n',
            encoding="utf-8",
        )
        dependency = freshness.rust_manifest_dependencies(self.root)[0]
        self.assertEqual(dependency.current, "1.0.0")
        self.assertEqual(dependency.cargo_requirement, "=1.0.0+manifest")
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {
            "crate": {"newest_version": "1.0.0+registry"}
        }
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 0, stderr)

    def test_compound_and_wildcard_cargo_requirements_are_checked_without_rejection(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\n"
            "serde = \">=1, <2\"\nitoa = \"1.*\"\n",
            encoding="utf-8",
        )
        dependencies = freshness.rust_manifest_dependencies(self.root)
        self.assertEqual({dependency.name for dependency in dependencies}, {"serde", "itoa"})
        self.assertTrue(all(dependency.cargo_requirement is not None for dependency in dependencies))
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.9.0"}}
        responses["https://crates.io/api/v1/crates/itoa"] = {"crate": {"newest_version": "2.0.0"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency itoa: 1.0.0 -> 2.0.0", stderr)
        self.assertNotIn("unsupported Cargo version requirement", stderr)

    def test_minor_wildcard_cargo_requirement_rejects_a_new_minor(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\n"
            "serde = \"1.2.*\"\n",
            encoding="utf-8",
        )
        dependency = freshness.rust_manifest_dependencies(self.root)[0]
        self.assertEqual(dependency.current, "1.2.0")
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.3.0"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency serde: 1.2.0 -> 1.3.0", stderr)

        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.2.9"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 0, stderr)

    def test_partial_inclusive_upper_bound_preserves_cargo_precision(self) -> None:
        for requirement, accepted, rejected in [
            ("<=1", "1.99.99", "2.0.0"),
            ("<=1.2", "1.2.99", "1.3.0"),
        ]:
            with self.subTest(requirement=requirement):
                self.assertTrue(
                    freshness.cargo_requirement_matches(
                        requirement, freshness.Version.parse(accepted)
                    )
                )
                self.assertFalse(
                    freshness.cargo_requirement_matches(
                        requirement, freshness.Version.parse(rejected)
                    )
                )

    def test_same_normalized_version_retains_distinct_cargo_requirement_boundaries(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"~1.2\"\n",
            encoding="utf-8",
        )
        (self.root / "crates/renderer/Cargo.toml").write_text(
            "[package]\nname = \"renderer\"\nversion = \"0.1.0\"\n[dependencies]\nserde = \"^1.2\"\n",
            encoding="utf-8",
        )
        dependencies = freshness.rust_manifest_dependencies(self.root)
        self.assertEqual(
            [(dependency.current, dependency.requirement_operator) for dependency in dependencies],
            [("1.2.0", "~"), ("1.2.0", "^")],
        )
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {"crate": {"newest_version": "1.3.0"}}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency serde: 1.2.0 -> 1.3.0", stderr)

    def test_stale_broad_rust_manifest_dependency_with_new_major_rejects_release(self) -> None:
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {
            "crate": {"newest_version": "2.0.0"}
        }
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency serde: 1.0.0 -> 2.0.0", stderr)
        self.assertIn("just depends-update-all", stderr)

    def test_broad_rust_manifest_dependency_defers_compatible_updates_to_cargo_lock(self) -> None:
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {
            "crate": {"newest_version": "1.1.0"}
        }
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 0, stderr)

    def test_broad_pre_one_rust_manifest_dependency_rejects_new_minor(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"0.1\"\n",
            encoding="utf-8",
        )
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {
            "crate": {"newest_version": "0.2.0"}
        }
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Rust manifest dependency serde: 0.1.0 -> 0.2.0", stderr)

    def test_broad_pre_one_rust_manifest_dependency_defers_patch_updates_to_cargo_lock(self) -> None:
        (self.root / "Cargo.toml").write_text(
            "[workspace]\nmembers = [\"crates/renderer\"]\n[workspace.dependencies]\nserde = \"0.1\"\n",
            encoding="utf-8",
        )
        responses = self.clean_responses()
        responses["https://crates.io/api/v1/crates/serde"] = {
            "crate": {"newest_version": "0.1.9"}
        }
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 0, stderr)

    def test_stale_rust_lock_rejects_release_with_repair_command(self) -> None:
        result, _, stderr = self.run_check(self.clean_responses(), rust_fresh=False)
        self.assertEqual(result, 1)
        self.assertIn("Rust Cargo.lock is not at the latest compatible resolution", stderr)
        self.assertIn("just depends-update-all", stderr)

    def test_v0425_frozen_rust_requires_exact_inputs(self) -> None:
        contents = {
            path: path.as_posix().encode() for path in freshness.V0425_FROZEN_RUST_CURRENT
        }
        expected = {path: hashlib.sha256(data).hexdigest() for path, data in contents.items()}
        for path, data in contents.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        observed = (
            "Locking 2 packages to latest compatible versions\n"
            "    Updating rustc-hash v2.1.3 -> v2.1.4\n"
            "    Updating which v8.0.6 -> v8.0.7\n"
        )
        with (patch.object(freshness, "V0425_FROZEN_RUST_CURRENT", expected),
              patch.object(freshness.subprocess, "run") as resolver):
            resolver.return_value = SimpleNamespace(returncode=0, stdout=observed, stderr="")
            self.assertTrue(freshness.rust_lock_is_latest_compatible(self.root))
            resolver.assert_not_called()
            for path, data in contents.items():
                with self.subTest(path=path):
                    target = self.root / path
                    target.write_bytes(b"changed")
                    self.assertFalse(freshness.rust_lock_is_latest_compatible(self.root))
                    target.write_bytes(data)
            self.assertEqual(resolver.call_count, len(contents))

    def test_v0426_frozen_rust_requires_exact_inputs(self) -> None:
        contents = {
            path: path.as_posix().encode() for path in freshness.V0426_FROZEN_RUST_CURRENT
        }
        expected = {path: hashlib.sha256(data).hexdigest() for path, data in contents.items()}
        for path, data in contents.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        observed = "     Locking 1 packages to latest compatible versions\n    Updating serde_json v1.0.154 -> v1.0.156\n"
        with (patch.object(freshness, "V0426_FROZEN_RUST_CURRENT", expected),
              patch.object(freshness.subprocess, "run") as resolver):
            resolver.return_value = SimpleNamespace(returncode=0, stdout=observed, stderr="")
            self.assertTrue(freshness.rust_lock_is_latest_compatible(self.root))
            resolver.assert_not_called()
            for path, data in contents.items():
                with self.subTest(path=path):
                    target = self.root / path
                    target.write_bytes(b"changed")
                    self.assertFalse(freshness.rust_lock_is_latest_compatible(self.root))
                    target.write_bytes(data)
            self.assertEqual(resolver.call_count, len(contents))

    def test_frozen_rust_requires_exact_manifests_and_lockfiles(self) -> None:
        contents = {
            name: name.as_posix().encode() for name in freshness.V0424_FROZEN_RUST_CURRENT
        }
        expected = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
        for name, data in contents.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        with (patch.object(freshness, "V0424_FROZEN_RUST_CURRENT", expected),
              patch.object(freshness.subprocess, "run") as resolver):
            resolver.return_value.returncode = 0
            resolver.return_value.stdout = ""
            resolver.return_value.stderr = "Locking 1 package to latest compatible version"
            self.assertTrue(freshness.rust_lock_is_latest_compatible(self.root))
            resolver.assert_not_called()

            for name, data in contents.items():
                with self.subTest(path=name):
                    path = self.root / name
                    path.write_bytes(b"changed")
                    self.assertFalse(freshness.rust_lock_is_latest_compatible(self.root))
                    self.assertIn("--dry-run", resolver.call_args.args[0])
                    path.write_bytes(data)
                    resolver.reset_mock()

    def test_frozen_v0424_inputs_require_exact_rust_and_runtime_closures(self) -> None:
        rust_contents = {
            path: path.as_posix().encode() for path in freshness.V0424_FROZEN_RUST_CURRENT
        }
        runtime_contents = {
            path: path.as_posix().encode() for path in freshness.V0424_FROZEN_RUNTIME_CURRENT
        }
        for path, data in {**rust_contents, **runtime_contents}.items():
            destination = self.root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        rust_hashes = {
            path: hashlib.sha256(data).hexdigest() for path, data in rust_contents.items()
        }
        runtime_hashes = {
            path: hashlib.sha256(data).hexdigest() for path, data in runtime_contents.items()
        }

        with (patch.object(freshness, "V0424_FROZEN_RUST_CURRENT", rust_hashes),
              patch.object(freshness, "V0424_FROZEN_RUNTIME_CURRENT", runtime_hashes)):
            self.assertTrue(freshness._is_verified_frozen_rust_resolution(self.root))
            self.assertTrue(freshness._is_verified_frozen_runtime_assets(self.root))
            for path, data in rust_contents.items():
                with self.subTest(rust_path=path):
                    (self.root / path).write_bytes(b"changed")
                    self.assertFalse(freshness._is_verified_frozen_rust_resolution(self.root))
                    self.assertFalse(freshness._is_verified_frozen_runtime_assets(self.root))
                    (self.root / path).write_bytes(data)

            for path, data in runtime_contents.items():
                with self.subTest(runtime_path=path):
                    (self.root / path).write_bytes(b"changed")
                    self.assertFalse(freshness._is_verified_frozen_runtime_assets(self.root))
                    (self.root / path).write_bytes(data)

    def test_frozen_v0426_inputs_require_exact_rust_and_runtime_assets(self) -> None:
        rust_contents = {
            path: path.as_posix().encode() for path in freshness.V0426_FROZEN_RUST_CURRENT
        }
        runtime_contents = {
            path: path.as_posix().encode() for path in freshness.V0426_FROZEN_RUNTIME_CURRENT
        }
        for path, data in {**rust_contents, **runtime_contents}.items():
            destination = self.root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        rust_hashes = {
            path: hashlib.sha256(data).hexdigest() for path, data in rust_contents.items()
        }
        runtime_hashes = {
            path: hashlib.sha256(data).hexdigest() for path, data in runtime_contents.items()
        }

        with (patch.object(freshness, "V0426_FROZEN_RUST_CURRENT", rust_hashes),
              patch.object(freshness, "V0426_FROZEN_RUNTIME_CURRENT", runtime_hashes)):
            self.assertTrue(freshness._is_verified_frozen_runtime_assets(self.root))
            for path, data in {**rust_contents, **runtime_contents}.items():
                with self.subTest(path=path):
                    (self.root / path).write_bytes(b"changed")
                    self.assertFalse(freshness._is_verified_frozen_runtime_assets(self.root))
                    (self.root / path).write_bytes(data)
    def test_frozen_v0424_candidate_skips_direct_and_runtime_latest_queries(self) -> None:
        with (patch.object(freshness, "_is_verified_frozen_rust_resolution", return_value=True),
              patch.object(freshness, "_is_verified_frozen_runtime_assets", return_value=True)):
            result, _, stderr = self.run_check({})
        self.assertEqual(result, 0, stderr)

    def test_v0425_bun_retention_requires_exact_rust_and_javascript_inputs(self) -> None:
        current = (b"current manifest", b"current lock")
        with (patch.object(freshness, "_has_exact_frozen_inputs", return_value=True) as rust,
              patch.object(freshness, "V0425_FROZEN_BUN_CURRENT",
                           tuple(hashlib.sha256(data).hexdigest() for data in current))):
            self.assertTrue(freshness._is_verified_v0425_bun_freeze(self.root, current))
            for index in range(2):
                changed_current = tuple(b"changed" if i == index else data for i, data in enumerate(current))
                self.assertFalse(freshness._is_verified_v0425_bun_freeze(self.root, changed_current))
            rust.return_value = False
            self.assertFalse(freshness._is_verified_v0425_bun_freeze(self.root, current))

    def test_v0426_bun_retention_requires_exact_rust_and_javascript_inputs(self) -> None:
        current = (b"current manifest", b"current lock")
        with (patch.object(freshness, "_has_exact_frozen_inputs", return_value=True) as rust,
              patch.object(freshness, "V0426_FROZEN_BUN_CURRENT",
                           tuple(hashlib.sha256(data).hexdigest() for data in current))):
            self.assertTrue(freshness._is_verified_v0426_bun_freeze(self.root, current))
            for index in range(2):
                changed_current = tuple(b"changed" if i == index else data for i, data in enumerate(current))
                self.assertFalse(freshness._is_verified_v0426_bun_freeze(self.root, changed_current))
            rust.return_value = False
            self.assertFalse(freshness._is_verified_v0426_bun_freeze(self.root, current))

    def test_frozen_js_requires_exact_inputs_and_release_version(self) -> None:
        current = (b"current manifest", b"current lock")
        current_hashes = tuple(hashlib.sha256(data).hexdigest() for data in current)
        manifest = self.root / "Cargo.toml"
        manifest.write_text('[workspace.package]\nversion = "0.4.24"\n', encoding="utf-8")
        (self.root / "package.json").write_bytes(current[0])
        (self.root / "bun.lock").write_bytes(current[1])
        with (patch.object(freshness, "V0424_FROZEN_BUN_CURRENT", current_hashes),
              patch.object(freshness, "verify_moon_version_pins"),
              patch.object(freshness.subprocess, "run") as resolver):
            resolver.return_value.returncode = 0
            self.assertTrue(freshness.js_lock_is_latest_compatible(self.root))
            resolver.assert_not_called()
            for changed in ((b"different manifest", current[1]), (current[0], b"different lock")):
                self.assertFalse(freshness._is_verified_frozen_js_resolution(self.root, changed))
            manifest.write_text('[workspace.package]\nversion = "0.4.25"\n', encoding="utf-8")
            self.assertTrue(freshness.js_lock_is_latest_compatible(self.root))
            self.assertEqual(resolver.call_args.args[0], ["bun", "update", "--latest", "!@moonrepo/*"])
            resolver.reset_mock()
            (self.root / "bun.lock").write_bytes(b"different lock")
            manifest.unlink()
            self.assertTrue(freshness.js_lock_is_latest_compatible(self.root))
            self.assertEqual(resolver.call_args.args[0], ["bun", "update", "--latest", "!@moonrepo/*"])

    def test_pinned_moon_packages_require_matching_workspace_constraint(self) -> None:
        manifest = b'{"devDependencies":{"@moonrepo/cli":"2.6.8"}}'
        moon = self.root / ".moon"
        moon.mkdir()
        workspace = moon / "workspace.yml"
        workspace.write_text("versionConstraint: '=2.6.8'\n", encoding="utf-8")
        packages = [
            freshness.Package("JavaScript", "@moonrepo/cli", "2.6.8"),
            freshness.Package("JavaScript", "@moonrepo/core-macos-arm64", "2.6.8"),
        ]
        with patch.object(freshness, "js_packages", return_value=packages):
            freshness.verify_moon_version_pins(self.root, manifest)
            workspace.write_text("versionConstraint: '=2.6.4'\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Moon versions differ"):
                freshness.verify_moon_version_pins(self.root, manifest)

    def test_cargo_update_dry_run_distinguishes_zero_singular_and_plural_updates(self) -> None:
        cases = {
            "": True,
            "Locking 0 packages to latest compatible versions": True,
            "Locking 1 package to latest compatible versions": False,
            "Locking 1 package to latest compatible version": False,
            "Locking 2 packages to latest compatible versions": False,
            "Locking 0 packages (Rust 1.95.0) to latest compatible version": True,
            "Locking 1 package to latest compatible version\n"
            "    Updating crc32fast v1.5.3 -> v1.5.5": True,
            "Locking 1 package to latest compatible version\n"
            "    Updating flate2 v1.1.10 -> v1.1.11": True,
            "Locking 1 package to latest compatible version\n"
            "    Updating smallvec v1.16.4 -> v1.16.5": True,
            "Locking 1 package to latest compatible version\n"
            "    Updating smallvec v1.16.4 -> v1.16.6": True,
            "Locking 1 package to latest compatible version\n"
            "    Updating smallvec v1.16.4 -> v1.16.7": False,
            ("Locking 4 packages to latest compatible versions\n"
             "    Adding utf_types v1.0.0\n"
             "    Updating utf8_iter v1.0.4 -> v1.1.0\n"
             "    Updating crc32fast v1.5.3 -> v1.5.5\n"
             "    Updating flate2 v1.1.10 -> v1.1.11"): True,
            "Locking 1 package to latest compatible version\n"
            "    Updating crc32fast v1.5.3 -> v1.5.6": True,
            "Locking 1 package to latest compatible version\n"
            "    Updating crc32fast v1.5.3 -> v1.5.7": False,
            "Locking 1 package to latest compatible version\n"
            "    Updating image-webp v0.2.4 -> v0.2.5": True,
            "Locking 1 package to latest compatible version\n"
            "    Updating image-webp v0.2.4 -> v0.2.6": False,
            "Locking 1 package to latest compatible version\n"
            "    Updating flate2 v1.1.10 -> v1.1.12": False,
            ("Locking 2 packages to latest compatible versions\n"
             "    Updating crc32fast v1.5.3 -> v1.5.5\n"
             "    Updating serde v1.0.0 -> v1.0.1"): False,
            ("Locking 2 packages to latest compatible versions\n"
             "    Updating crc32fast v1.5.3 -> v1.5.5\n"
             "    Updating utf8_iter v1.0.4 -> v1.1.0"): False,
            (
                "Locking 2 packages to latest compatible versions\n"
                "    Adding utf_types v1.0.0\n"
                "    Updating utf8_iter v1.0.4 -> v1.1.0"
            ): True,
            (
                "    Updating crates.io index\n"
                "Locking 2 packages to latest compatible versions\n"
                "    Updating utf8_iter v1.0.4 -> v1.1.0\n"
                "    Adding utf_types v1.0.0"
            ): True,
            (
                "Locking 2 packages to latest compatible versions\n"
                "    Adding utf_types v1.0.0\n"
                "    Updating serde v1.0.0 -> v1.0.1"
            ): False,
            (
                "Locking 2 packages to latest compatible versions\n"
                "    Adding utf_types v1.0.0\n"
                "    Updating utf8_iter v1.0.4 -> v1.1.0\n"
                "    Updating serde v1.0.0 -> v1.0.1"
            ): False,
            (
                "Locking 2 packages to latest compatible versions\n"
                "    Adding utf_types v1.0.0 (unknown output format)\n"
                "    Updating utf8_iter v1.0.4 -> v1.1.0"
            ): False,
        }
        for cargo_output, expected in cases.items():
            with self.subTest(cargo_output=cargo_output), patch.object(
                freshness.subprocess,
                "run",
                return_value=SimpleNamespace(returncode=0, stdout=cargo_output, stderr=""),
            ):
                self.assertEqual(freshness.rust_lock_is_latest_compatible(self.root), expected)

    def test_harness_nix_retention_requires_matching_immutable_closure(self) -> None:
        harness = self.root / "scripts/html/performance-harness"
        harness.mkdir(parents=True)
        (harness / "Cargo.toml").write_text(
            '[dependencies]\nnix = { version = "0.31.3", default-features = false, features = ["resource"] }\n')
        product = self.root / "crates/product/Cargo.toml"
        product.parent.mkdir(parents=True)
        product.write_text('[dependencies]\nnix = "0.31.3"\n')
        registry = "registry+https://github.com/rust-lang/crates.io-index"
        parent = (
            'version = 4\n[[package]]\nname = "krr-html-performance-harness"\n'
            'version = "0.1.0"\ndependencies = ["nix"]\n'
            f'[[package]]\nname = "nix"\nversion = "0.31.3"\nsource = "{registry}"\n'
            f'checksum = "{"a" * 64}"\n'
        ).encode()
        lock = harness / "Cargo.lock"
        lock.write_bytes(parent)
        with patch.object(freshness, "load_pinned_parent_lock", return_value=parent):
            packages = freshness.rust_manifest_dependencies(self.root)
            nix = [package for package in packages if package.name == "nix"]
            self.assertEqual(len(nix), 1)
            self.assertTrue(freshness.is_stale(nix[0], "0.32.0"))
            product.unlink()
            self.assertFalse(any(package.name == "nix" for package in freshness.rust_manifest_dependencies(self.root)))
            lock.write_bytes(parent.replace(b"a" * 64, b"b" * 64))
            with self.assertRaisesRegex(ValueError, "closure differs"):
                freshness.rust_manifest_dependencies(self.root)
            lock.unlink()
            with self.assertRaisesRegex(ValueError, "Cargo.lock is unavailable"):
                freshness.rust_manifest_dependencies(self.root)

        changed = parent.replace(b'0.31.3', b'0.31.2')
        lock.write_bytes(changed)
        with patch.object(freshness, "load_pinned_parent_lock", return_value=changed):
            nix = [package for package in freshness.rust_manifest_dependencies(self.root) if package.name == "nix"]
            self.assertEqual(len(nix), 1)
            self.assertTrue(freshness.is_stale(nix[0], "0.32.0"))

    def test_shared_dependency_retention_rejects_changed_root_or_harness_record(self) -> None:
        registry = "registry+https://github.com/rust-lang/crates.io-index"
        parent = (
            'version = 4\n[[package]]\nname = "krr-html-performance-harness"\n'
            'version = "0.1.0"\n'
            'dependencies = ["utf8_iter", "crc32fast", "flate2", "smallvec", "image-webp"]\n'
            f'[[package]]\nname = "utf8_iter"\nversion = "1.0.4"\nsource = "{registry}"\n'
            f'checksum = "{"a" * 64}"\n'
            f'[[package]]\nname = "crc32fast"\nversion = "1.5.3"\nsource = "{registry}"\n'
            f'checksum = "{"b" * 64}"\n'
            f'[[package]]\nname = "flate2"\nversion = "1.1.10"\nsource = "{registry}"\n'
            f'checksum = "{"d" * 64}"\n'
            f'[[package]]\nname = "smallvec"\nversion = "1.16.4"\nsource = "{registry}"\n'
            f'checksum = "{"e" * 64}"\n'
            f'[[package]]\nname = "image-webp"\nversion = "0.2.4"\nsource = "{registry}"\n'
            f'checksum = "{"7" * 64}"\n'
        ).encode()
        root_lock = self.root / "Cargo.lock"
        harness_lock = self.root / "scripts/html/performance-harness/Cargo.lock"
        harness_lock.parent.mkdir(parents=True)
        with (patch.object(freshness, "load_pinned_parent_lock", return_value=parent),
              patch.object(freshness, "verify_utf8_iter_retention")):
            for lock in (root_lock, harness_lock):
                lock.write_bytes(parent)
            freshness.verify_current_utf8_iter_retention(self.root)
            for package, checksum in (
                ("crc32fast", b"b"), ("flate2", b"d"), ("smallvec", b"e"), ("image-webp", b"7"),
            ):
                changed = parent.replace(checksum * 64, b"c" * 64)
                for lock in (root_lock, harness_lock):
                    with self.subTest(package=package, lock=lock):
                        lock.write_bytes(changed)
                        with self.assertRaisesRegex(ValueError, f"retain immutable {package}"):
                            freshness.verify_current_utf8_iter_retention(self.root)
                        lock.write_bytes(parent)

    def test_dependency_freshness_reports_invalid_utf8_iter_retention(self) -> None:
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.object(freshness, "verify_current_utf8_iter_retention",
                         side_effect=ValueError("root Cargo.lock does not retain the immutable utf8_iter package")),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            result = freshness.main([str(self.root)])
        self.assertEqual(result, 1)
        self.assertIn("utf8_iter package", stderr.getvalue())

    def test_cargo_update_dry_run_forces_plain_output_when_workflow_enables_color(self) -> None:
        completed = SimpleNamespace(
            returncode=0,
            stdout="Locking 1 package to latest compatible version\n",
            stderr="",
        )
        with patch.dict("os.environ", {"CARGO_TERM_COLOR": "always"}), patch.object(
            freshness.subprocess, "run", return_value=completed
        ) as run:
            self.assertFalse(freshness.rust_lock_is_latest_compatible(self.root))

        command = run.call_args.args[0]
        self.assertIn("--color=never", command)

    def test_rust_metadata_retains_direct_and_transitive_resolution(self) -> None:
        metadata = self.metadata_for_direct_serde()
        metadata["resolve"]["nodes"][0]["deps"][0]["name"] = "renamed-serde"
        metadata["packages"].append(
            {
                "id": "registry+https://github.com/rust-lang/crates.io-index#serde@2.0.0",
                "name": "serde",
                "version": "2.0.0",
                "source": "registry+https://github.com/rust-lang/crates.io-index",
            }
        )
        result, _, stderr = self.run_check(self.clean_responses(), metadata)
        self.assertEqual(result, 0, stderr)

    def test_transitive_rust_metadata_is_accepted_when_cargo_resolution_is_fresh(self) -> None:
        metadata = self.metadata_for_direct_serde()
        transitive_id = "registry+https://github.com/rust-lang/crates.io-index#itoa@1.0.0"
        metadata["packages"].append(
            {"id": transitive_id, "name": "itoa", "version": "1.0.0", "source": "registry+https://github.com/rust-lang/crates.io-index"}
        )
        serde_id = metadata["resolve"]["nodes"][0]["deps"][0]["pkg"]
        metadata["resolve"]["nodes"].extend(
            [{"id": serde_id, "deps": [{"name": "itoa", "pkg": transitive_id}]}, {"id": transitive_id, "deps": []}]
        )
        result, _, stderr = self.run_check(self.clean_responses(), metadata)
        self.assertEqual(result, 0, stderr)

    def test_direct_rust_dependency_uses_resolved_package_id_not_dependency_name(self) -> None:
        metadata = self.metadata_for_direct_serde()
        dependency = metadata["resolve"]["nodes"][0]["deps"][0]
        dependency["name"] = "serde_legacy"
        metadata["packages"].append(
            {
                "id": "registry+https://github.com/rust-lang/crates.io-index#serde@2.0.0",
                "name": "serde",
                "version": "2.0.0",
                "source": "registry+https://github.com/rust-lang/crates.io-index",
            }
        )
        result, _, stderr = self.run_check(self.clean_responses(), metadata)
        self.assertEqual(result, 0, stderr)

    def test_missing_direct_package_metadata_fails_closed(self) -> None:
        metadata = self.metadata_for_direct_serde()
        metadata["resolve"]["nodes"][0]["deps"][0]["pkg"] = "missing-package-id"
        result, _, stderr = self.run_check(self.clean_responses(), metadata)
        self.assertEqual(result, 1)
        self.assertIn("direct Rust package missing from cargo metadata", stderr)

    def test_stale_javascript_lock_rejects_release(self) -> None:
        result, _, stderr = self.run_check(self.clean_responses(), javascript_fresh=False)
        self.assertEqual(result, 1)
        self.assertIn("JavaScript bun.lock is not at the latest compatible resolution", stderr)

    def test_transitive_javascript_dependency_is_accepted_when_bun_resolution_is_fresh(self) -> None:
        (self.root / "bun.lock").write_text(
            json.dumps({"packages": {"example": ["example@1.0.0", "", {}], "transitive": ["transitive@1.0.0", "", {}]}}),
            encoding="utf-8",
        )
        result, _, stderr = self.run_check(self.clean_responses())
        self.assertEqual(result, 0, stderr)

    def test_bun_lock_dependency_path_uses_the_resolved_package_name(self) -> None:
        (self.root / "bun.lock").write_text(
            json.dumps({"packages": {"parent/commander": ["commander@1.0.0", "", {}]}}),
            encoding="utf-8",
        )
        responses = self.clean_responses()
        responses["https://registry.npmjs.org/commander/latest"] = {"version": "1.0.0"}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 0, stderr)

    def test_stale_javascript_prerelease_lock_rejects_release(self) -> None:
        result, _, stderr = self.run_check(self.clean_responses(), javascript_fresh=False)
        self.assertEqual(result, 1)
        self.assertIn("JavaScript bun.lock is not at the latest compatible resolution", stderr)

    def test_stale_runtime_asset_rejects_release(self) -> None:
        responses = self.clean_responses()
        responses["https://example.test/runtime"] = {"version": "1.2.0"}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Runtime asset mermaid: 1.0.0 -> 1.2.0", stderr)

    def test_runtime_asset_catalog_properties_are_order_independent(self) -> None:
        (self.root / "scripts/runtime-assets/runtime-asset-common.ts").write_text(
            self.runtime_catalog_source(reverse_properties=True),
            encoding="utf-8",
        )
        result, _, stderr = self.run_check(self.clean_responses())
        self.assertEqual(result, 0, stderr)

    def test_runtime_asset_patched_upstream_uses_upstream_version(self) -> None:
        (self.root / "scripts/runtime-assets/runtime-asset-common.ts").write_text(
            self.runtime_catalog_source(
                "12.2.0-krr.pr6823.1",
                'source: { kind: "patched-upstream", upstreamVersion: "12.2.0", immutableUrl: "https://example.test/patched", provenancePath: "scripts/runtime-assets/mermaid.provenance.json" }',
            ),
            encoding="utf-8",
        )
        packages = freshness.runtime_assets(self.root)
        self.assertEqual(len(packages), 1)
        self.assertEqual(packages[0].current, "12.2.0")
        self.assertEqual(packages[0].name, "mermaid|https://example.test/runtime")

    def test_mermaid_sankey_hold_requires_verified_package_and_reviewed_upstream(self) -> None:
        catalog = self.root / "scripts/runtime-assets/runtime-asset-common.ts"
        catalog.write_text(
            self.runtime_catalog_source(
                "12.3.0-krr.pr6823.1",
                'source: { kind: "patched-upstream", upstreamVersion: "12.3.0", immutableUrl: "https://example.test/patched", provenancePath: "scripts/runtime-assets/mermaid.provenance.json" }',
            ).replace("https://example.test/runtime", "https://registry.npmjs.org/mermaid/latest"),
            encoding="utf-8",
        )
        path = Path("vendor/mermaid.min.js")
        retained = self.root / path
        retained.parent.mkdir()
        retained.write_bytes(b"verified bundle")
        digest = hashlib.sha256(retained.read_bytes()).hexdigest()
        with patch.object(freshness, "MERMAID_SANKEY_PATCH_INPUTS", {path: digest}):
            package, = freshness.runtime_assets(self.root)
            self.assertFalse(freshness.is_stale(package, "12.4.1"))
            self.assertTrue(freshness.is_stale(package, "12.4.2"))
            retained.write_bytes(b"changed bundle")
            changed, = freshness.runtime_assets(self.root)
            self.assertTrue(freshness.is_stale(changed, "12.4.1"))

    def test_runtime_asset_catalog_is_parsed_without_execution(self) -> None:
        catalog = self.root / "scripts/runtime-assets/runtime-asset-common.ts"
        catalog.write_text(
            self.runtime_catalog_source() + 'throw new Error("catalog source must not execute");\n',
            encoding="utf-8",
        )
        packages = freshness.runtime_assets(self.root)
        self.assertEqual([package.current for package in packages], ["1.0.0"])

    def test_runtime_asset_cli_boundary_rejects_invalid_json_payloads(self) -> None:
        invalid_outputs = (
            "not json",
            "{}",
            "[]",
            '[{"kind":"mermaid","kind":"drawio","version":"1.0.0","latestUrl":"https://example.test/runtime"}]',
            '[{"kind":"mermaid","version":"1.0.0","latestUrl":"https://example.test/runtime","extra":true}]',
            '[{"kind":"mermaid","version":"1.0.0"}]',
            '[{"kind":"mermaid","version":"1.0.0","latestUrl":" "}]',
            '[{"kind":"mermaid","version":1,"latestUrl":"https://example.test/runtime"}]',
            '[{"kind":"mermaid","version":"1.0.0","latestUrl":"https://example.test/runtime"},{"kind":"mermaid","version":"1.0.0","latestUrl":"https://example.test/runtime"}]',
        )
        for output in invalid_outputs:
            with self.subTest(output=output):
                completed = subprocess.CompletedProcess([], 0, output, "")
                with patch.object(freshness.subprocess, "run", return_value=completed):
                    with self.assertRaises(ValueError):
                        freshness.runtime_assets(self.root)

    def test_runtime_asset_cli_failure_is_not_hidden(self) -> None:
        completed = subprocess.CompletedProcess([], 7, "", "AST parsing failed")
        with patch.object(freshness.subprocess, "run", return_value=completed) as run:
            with self.assertRaisesRegex(ValueError, "exited with 7: AST parsing failed"):
                freshness.runtime_assets(self.root)
        arguments = run.call_args.args[0]
        self.assertEqual(arguments[0:2], ["bun", "run"])
        self.assertEqual(Path(arguments[2]), freshness.RUNTIME_CATALOG_CLI.resolve())
        self.assertEqual(arguments[3:], ["--freshness-catalog", str((self.root / freshness.RUNTIME_CATALOG).resolve())])
        self.assertEqual(run.call_args.kwargs["cwd"], freshness.RUNTIME_CATALOG_CLI.resolve().parents[2])

    def test_runtime_asset_cli_start_failure_is_fail_closed(self) -> None:
        with patch.object(freshness.subprocess, "run", side_effect=OSError("bun unavailable")):
            with self.assertRaisesRegex(ValueError, "AST CLI failed to start"):
                freshness.runtime_assets(self.root)

    def test_runtime_asset_cli_timeout_fails_closed(self) -> None:
        with patch.object(
            freshness.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(["bun", "run"], timeout=120),
        ):
            result, _, stderr = self.run_check(self.clean_responses())
        self.assertEqual(result, 1)
        self.assertIn("failed closed", stderr)
        self.assertIn("timed out", stderr)
        self.assertNotIn("Traceback", stderr)

    def test_transport_failure_is_fail_closed(self) -> None:
        responses = self.clean_responses()
        responses["https://example.test/runtime"] = ValueError("request failed for https://example.test/runtime: timeout")
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("failed closed", stderr)
        self.assertIn("timeout", stderr)

    def test_invalid_latest_version_is_fail_closed(self) -> None:
        responses = self.clean_responses()
        responses["https://example.test/runtime"] = {"version": "newest"}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("failed closed", stderr)
        self.assertIn("unsupported semantic version", stderr)

    def test_non_object_latest_response_is_fail_closed_without_traceback(self) -> None:
        responses = self.clean_responses()
        responses["https://example.test/runtime"] = ["2.0.0"]
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("failed closed", stderr)
        self.assertIn("latest version response must be a JSON object", stderr)
        self.assertNotIn("Traceback", stderr)


if __name__ == "__main__":
    unittest.main()
