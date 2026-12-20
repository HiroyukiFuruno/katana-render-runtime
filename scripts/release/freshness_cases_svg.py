from freshness_svg_case import CasesMixin
from freshness_test_support import freshness
import json


class SvgPairCases(CasesMixin):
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
