import freshness_registries
from freshness_svg_case import CasesMixin
from types import SimpleNamespace
from freshness_test_support import freshness
from unittest.mock import patch


class RustCasesA(CasesMixin):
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
        with patch.object(freshness_registries, "load_pinned_parent_lock", return_value=parent):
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
