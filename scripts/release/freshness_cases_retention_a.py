import freshness_holds
import freshness_js
from freshness_svg_case import CasesMixin
from types import SimpleNamespace
from freshness_test_support import freshness
from unittest.mock import patch


class RetentionCasesA(CasesMixin):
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
        with patch.object(freshness_js, "js_packages", return_value=packages):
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
        with patch.object(freshness_holds, "load_pinned_parent_lock", return_value=parent):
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
        with patch.object(freshness_holds, "load_pinned_parent_lock", return_value=changed):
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
        with (patch.object(freshness_holds, "load_pinned_parent_lock", return_value=parent),
              patch.object(freshness_holds, "verify_utf8_iter_retention")):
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
