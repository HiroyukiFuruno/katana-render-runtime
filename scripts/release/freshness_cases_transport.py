from freshness_svg_case import CasesMixin
from types import ModuleType
from urllib.request import Request
from freshness_test_support import freshness
import io
import json
from freshness_test_support import load_fallback_without_toml
import os
from unittest.mock import patch
import sys


class TransportCases(CasesMixin):
    def test_cargo_latest_prefers_stable_over_a_newer_backport(self) -> None:
        for ecosystem in ("Rust", "Rust manifest dependency"):
            package = freshness.Package(ecosystem, "nix", "0.31.3")
            crate: dict[str, object] = {"newest_version": "0.31.4"}
            with patch.object(freshness, "fetch") as fetch:
                fetch.return_value = json.dumps({"crate": crate}).encode()
                self.assertEqual(freshness.latest(package), "0.31.4")
                crate["max_stable_version"] = "0.32.0"
                fetch.return_value = json.dumps({"crate": crate}).encode()
                self.assertEqual(freshness.latest(package), "0.32.0")
                for value in (None, "bad", "0.32.0-rc.1"):
                    crate["max_stable_version"] = value
                    fetch.return_value = json.dumps({"crate": crate}).encode()
                    with self.subTest(ecosystem=ecosystem, value=value), self.assertRaises(ValueError):
                        freshness.latest(package)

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
