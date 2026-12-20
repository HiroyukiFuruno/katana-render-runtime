import unittest
from freshness_test_support import CargoMetadata, freshness
from pathlib import Path
from unittest.mock import patch
import contextlib
import io
import json
import tempfile

class CatalogCase(unittest.TestCase):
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
