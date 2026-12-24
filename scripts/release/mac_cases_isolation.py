from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import macos_host
import macos_policy
import os
import shutil
import subprocess
import tempfile
import unittest

from mac_fixture_api import EVIDENCE
from mac_fixture_base import EvidenceCase
from mac_fixture_collector import collector_environment


class IsolationEvidenceTest(EvidenceCase):
    @unittest.skipUnless(os.name == "posix", "POSIX test executable fixture is required")
    def test_fresh_cargo_target_rebuilds_instead_of_reusing_tampered_test_binary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repository"
            (root / "src").mkdir(parents=True)
            (root / "Cargo.toml").write_text(
                '[package]\nname = "fixture"\nversion = "0.1.0"\nedition = "2021"\n',
                encoding="utf-8",
            )
            (root / "src/lib.rs").write_text(
                '#[test]\nfn actual_failure() { assert!(false); }\n', encoding="utf-8",
            )
            old_target = root / "target"
            environment = {
                "HOME": str(base), "CARGO_HOME": str(base / "cargo-home"),
                "RUSTUP_HOME": EVIDENCE.os.environ.get("RUSTUP_HOME", str(Path(EVIDENCE.os.environ["HOME"]) / ".rustup")),
                "PATH": EVIDENCE.os.environ["PATH"],
            }
            rust_verbose = subprocess.run(
                ("rustc", "-vV"), env={**os.environ, **environment},
                text=True, capture_output=True, check=True,
            ).stdout
            rust_host = next(line.removeprefix("host: ") for line in rust_verbose.splitlines() if line.startswith("host: "))
            with patch.object(macos_policy, "ROOT", root), patch.object(
                macos_host, "detect_java_home", return_value="/validated/JDK25",
            ), patch.dict(EVIDENCE.SCOPE_PARAMETERS, {"CARGO_BUILD_TARGET": rust_host}), patch.dict(
                EVIDENCE.os.environ, environment, clear=True,
            ):
                reused_environment = collector_environment(old_target)
                reused_environment["PATH"] = environment["PATH"]
                build = subprocess.run(
                    ("cargo", "test", "--no-run", "--lib", "--manifest-path", str(root / "Cargo.toml")),
                    cwd=root, env=reused_environment, text=True, capture_output=True,
                )
                self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
                test_binaries = [
                    path for path in old_target.rglob("fixture-*")
                    if path.name.startswith("fixture-") and path.is_file() and path.suffix == ""
                ]
                self.assertEqual(len(test_binaries), 1)
                shutil.copyfile("/usr/bin/true", test_binaries[0])
                test_binaries[0].chmod(0o755)
                reused = subprocess.run(
                    ("cargo", "test", "--lib", "--manifest-path", str(root / "Cargo.toml")),
                    cwd=root, env=reused_environment, text=True, capture_output=True,
                )
                self.assertEqual(reused.returncode, 0, reused.stdout + reused.stderr)
                self.assertIn("unittests src/lib.rs", reused.stdout + reused.stderr)
                self.assertNotIn("actual_failure", reused.stdout + reused.stderr)

                isolated_target = base / "fresh-cargo-target"
                isolated_environment = collector_environment(isolated_target)
                isolated_environment["PATH"] = environment["PATH"]
                self.assertFalse(isolated_target.exists())
                isolated = subprocess.run(
                    ("cargo", "test", "--lib", "--manifest-path", str(root / "Cargo.toml")),
                    cwd=root, env=isolated_environment, text=True, capture_output=True,
                )
                self.assertNotEqual(isolated.returncode, 0)
                self.assertIn("actual_failure ... FAILED", isolated.stdout + isolated.stderr)

                passing_root = base / "passing"
                (passing_root / "src").mkdir(parents=True)
                (passing_root / "Cargo.toml").write_text(
                    '[package]\nname = "passing"\nversion = "0.1.0"\nedition = "2021"\n',
                    encoding="utf-8",
                )
                (passing_root / "src/lib.rs").write_text(
                    '#[test]\nfn actual_success() { assert!(true); }\n', encoding="utf-8",
                )
                positive_environment = collector_environment(base / "positive-cargo-target")
                positive_environment["PATH"] = environment["PATH"]
                positive = subprocess.run(
                    ("cargo", "test", "--lib", "--manifest-path", str(passing_root / "Cargo.toml")),
                    cwd=passing_root, env=positive_environment, text=True, capture_output=True,
                )
                self.assertEqual(positive.returncode, 0, positive.stdout + positive.stderr)
                self.assertIn("actual_success ... ok", positive.stdout + positive.stderr)


    def test_clean_node_modules_repairs_tampered_dependency_before_frozen_install(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "repository"
            dependency = base / "fixture-dependency"
            root.mkdir()
            dependency.mkdir()
            (dependency / "package.json").write_text(
                '{"name":"fixture-dependency","version":"1.0.0","main":"index.js"}', encoding="utf-8",
            )
            trusted_bytes = "trusted dependency bytes\n"
            (dependency / "index.js").write_text(trusted_bytes, encoding="utf-8")
            (root / "package.json").write_text(
                '{"name":"fixture-root","version":"1.0.0",'
                '"dependencies":{"fixture-dependency":"file:../fixture-dependency"}}',
                encoding="utf-8",
            )

            with patch.object(macos_policy, "ROOT", root), patch.object(
                macos_host, "detect_java_home", return_value="/validated/JDK25",
            ), patch.dict(EVIDENCE.os.environ, {
                "HOME": str(base), "CARGO_HOME": str(base / "parent-cargo-home"),
                "PATH": EVIDENCE.os.environ["PATH"],
            }, clear=True):
                environment = collector_environment(base / "isolated-cargo-target")
                environment["PATH"] = EVIDENCE.os.environ["PATH"]

            def bun_install(*args: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    ("bun", "install", *args), cwd=root, env=environment,
                    text=True, capture_output=True,
                )

            initial = bun_install()
            self.assertEqual(initial.returncode, 0, initial.stdout + initial.stderr)
            installed_file = root / "node_modules/fixture-dependency/index.js"
            self.assertEqual(installed_file.read_text(encoding="utf-8"), trusted_bytes)
            installed_file.unlink()
            installed_file.write_text("tampered ignored dependency bytes\n", encoding="utf-8")
            self.assertEqual((dependency / "index.js").read_text(encoding="utf-8"), trusted_bytes)

            with patch.object(macos_policy, "ROOT", root):
                EVIDENCE.clean_existing_node_modules()
            self.assertFalse((root / "node_modules").exists())
            frozen_clean = bun_install("--frozen-lockfile")
            self.assertEqual(frozen_clean.returncode, 0, frozen_clean.stdout + frozen_clean.stderr)
            self.assertEqual(installed_file.read_text(encoding="utf-8"), trusted_bytes)
