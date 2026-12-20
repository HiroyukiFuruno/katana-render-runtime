from freshness_svg_case import CasesMixin
from freshness_test_support import CargoMetadata
from freshness_test_support import freshness


class SvgAliasCases(CasesMixin):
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
