from freshness_catalog_case import CatalogCase
from freshness_test_support import CargoMetadata
from pathlib import Path
import json

class CasesMixin(CatalogCase):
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
