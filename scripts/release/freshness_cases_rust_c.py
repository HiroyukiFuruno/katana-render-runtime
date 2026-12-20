from freshness_svg_case import CasesMixin
from freshness_test_support import freshness


class RustCasesC(CasesMixin):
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
