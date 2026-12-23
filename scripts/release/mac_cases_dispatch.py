from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import macos_policy
import macos_analysis_tools
import os
import shutil
import subprocess
import tempfile
import unittest

from mac_fixture_api import EVIDENCE, JustBinding
from mac_fixture_bun import BUN_BINARY, BUN_BINARY_SHA256
from mac_fixture_collector import command_binding_patches
from mac_fixture_dispatch import install_host, install_rust
from mac_fixture_metadata import fixture_host_tool_proof
from mac_fixture_selectors import check_shell_commands, tool_selectors


class DispatcherTest(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "POSIX production dispatcher fixture is required")
    def test_production_dispatcher_binds_just_and_blocks_real_grep_and_shasum_shadows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            inputs = root / "krr-local-macos-inputs-fixture"
            just_dir = inputs / "trusted-just"
            just_dir.mkdir(parents=True)
            just_path = just_dir / "just"
            marker = root / "nested-cargo-ran"
            just_path.write_text("#!/bin/sh\ncargo nested-recipe\n", encoding="utf-8")
            just_path.chmod(0o755)
            just_sha = EVIDENCE.sha256_bytes(just_path.read_bytes())
            just = EVIDENCE.JustBinding(
                just_path, "just 1.40.0", "1.40.0", "just-1.40.0-aarch64-apple-darwin.tar.gz",
                "https://github.com/casey/just/releases/download/1.40.0/just-1.40.0-aarch64-apple-darwin.tar.gz",
                "a" * 64, just_sha,
            )

            account, rustup_home, standard_library, rust_proof = install_rust(root, marker)
            (
                homebrew, brew_bin, install_marker, dot_path, java_root, java_home,
                java_library, graphviz_library, official_dot, host_proof,
            ) = install_host(root)
            nextest_path = root / "cargo-nextest"
            nextest_path.write_bytes(b"nextest fixture")
            nextest_path.chmod(0o755)
            nextest_patcher = patch.object(macos_policy, "NEXTEST_BINARY_SHA256", EVIDENCE.sha256_bytes(nextest_path.read_bytes()))
            nextest_patcher.start()
            self.addCleanup(nextest_patcher.stop)
            parent_environment = {"RUSTUP_HOME": str(rustup_home), "PATH": str(brew_bin)}
            select_executable, select_java_home = tool_selectors(self, root, host_proof, java_home)

            def install_analysis_tools(destination: Path) -> dict[str, tuple[str, str]]:
                directory = destination / "trusted-analysis"
                directory.mkdir(parents=True, exist_ok=True)
                identities = {}
                for name in ("uv", "uvx", "shellcheck"):
                    path = directory / name
                    path.write_bytes(f"#!/bin/sh\n# {name} fixture\n".encode())
                    path.chmod(0o755)
                    identities[name] = (str(path), EVIDENCE.sha256_bytes(path.read_bytes()))
                return identities

            analysis_tools_patcher = patch.object(
                macos_analysis_tools, "install_analysis_tools", side_effect=install_analysis_tools,
            )
            analysis_tools_patcher.start()
            self.addCleanup(analysis_tools_patcher.stop)
            original_run = subprocess.run
            with command_binding_patches(account, homebrew, java_root, select_executable, select_java_home):
                with self.assertRaises(EVIDENCE.EvidenceError):
                    EVIDENCE.command_binding(parent_environment, just, BUN_BINARY_SHA256, rust_proof, host_proof, nextest_path)
                self.assertFalse(install_marker.exists(), "an unauthenticated Homebrew bootstrap must not run")
                shutil.rmtree(just_dir.parent / "trusted-commands")
                dot_path.write_bytes(official_dot)
                dot_path.chmod(0o755)
                binding = EVIDENCE.command_binding(parent_environment, just, BUN_BINARY_SHA256, rust_proof, host_proof, nextest_path)
                rustup_path = account / ".cargo/bin/rustup"
                self.assertEqual(binding.executables["rustup"][0], str(rustup_path))
                rustup_bytes = rustup_path.read_bytes()
                rustup_path.write_bytes(b"#!/bin/sh\n# forged rustup\n")
                with self.assertRaises(EVIDENCE.EvidenceError):
                    EVIDENCE.assert_command_binding(binding, just)
                rustup_path.write_bytes(rustup_bytes)
                graphviz_library.write_bytes(b"tampered-graphviz-library")
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "authenticated artifact"):
                    EVIDENCE.assert_command_binding(binding, just)
                graphviz_library.write_bytes(b"authenticated-graphviz-library-fixture")
                java_library.write_bytes(b"tampered-jvm-fixture")
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "authenticated artifact"):
                    EVIDENCE.assert_command_binding(binding, just)
                java_library.write_bytes(b"authenticated-jvm-fixture")
                standard_library.write_bytes(b"tampered-stdlib-fixture")
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "differs from official"):
                    EVIDENCE.assert_command_binding(binding, just)
                standard_library.write_bytes(b"official-stdlib-fixture")
                EVIDENCE.assert_command_binding(binding, just)
                wrapper = (
                    b"#!/bin/sh\n# no-op wrapper with a different digest\n"
                    b"if [ \"$1\" = \"--version\" ]; then echo 1.4.5; fi\nexit 0\n"
                )
                (brew_bin / "bun").write_bytes(wrapper)
                alternate_just_dir = inputs / "recheck/trusted-just"
                alternate_just_dir.mkdir(parents=True)
                alternate_just_path = alternate_just_dir / "just"
                shutil.copyfile(just_path, alternate_just_path)
                alternate_just_path.chmod(0o755)
                alternate_just = EVIDENCE.JustBinding(
                    alternate_just_path, just.version, just.release_tag, just.asset_name,
                    just.asset_url, just.asset_sha256, just.binary_sha256,
                )
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "official Bun release"):
                    EVIDENCE.command_binding(parent_environment, alternate_just, BUN_BINARY_SHA256, rust_proof, fixture_host_tool_proof(), nextest_path)
                (brew_bin / "bun").write_bytes(BUN_BINARY)
                wrapper_version = original_run(
                    (str(brew_bin / "bun"), "--version"), capture_output=True, text=True, check=False,
                )
                wrapper_install = original_run(
                    (str(brew_bin / "bun"), "install", "--frozen-lockfile"),
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual((wrapper_version.returncode, wrapper_version.stdout.strip()), (0, "1.4.5"))
                self.assertEqual(wrapper_install.returncode, 0)
                self.assertEqual(binding.executables["bun"][1], BUN_BINARY_SHA256)
                for name in ("uv", "uvx", "shellcheck"):
                    self.assertEqual(binding.executables[name][0], str(inputs / "trusted-analysis" / name))
                    self.assertEqual(binding.executables[name][1], EVIDENCE.sha256_bytes((inputs / "trusted-analysis" / name).read_bytes()))

            self.assertFalse(install_marker.exists(), "existing Graphviz must not trigger Homebrew install")
            check_shell_commands(self, root, brew_bin, binding, just, marker)

            def fixture_just(name: str) -> JustBinding:
                directory = root / name / "trusted-just"
                directory.mkdir(parents=True)
                executable = directory / "just"
                executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                executable.chmod(0o755)
                binding: object = EVIDENCE.JustBinding(
                    executable, "just 1.40.0", "1.40.0", "just-1.40.0-aarch64-apple-darwin.tar.gz",
                    "https://github.com/casey/just/releases/download/1.40.0/just-1.40.0-aarch64-apple-darwin.tar.gz",
                    "a" * 64, EVIDENCE.sha256_bytes(executable.read_bytes()),
                )
                if not isinstance(binding, JustBinding):
                    raise AssertionError("fixture just binding does not match its contract")
                return binding

            dot_path.unlink()
            provisioned_just = fixture_just("missing-dot-inputs")
            with command_binding_patches(account, homebrew, java_root, select_executable, select_java_home):
                with self.assertRaises(EVIDENCE.EvidenceError):
                    EVIDENCE.command_binding(
                        parent_environment, provisioned_just, BUN_BINARY_SHA256, rust_proof, host_proof, nextest_path,
                    )
            self.assertFalse(install_marker.exists(), "missing Graphviz must not run Homebrew")

            outside_dot = root / "outside-dot"
            outside_dot.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            outside_dot.chmod(0o755)
            dot_path.symlink_to(outside_dot)
            invalid_just = fixture_just("invalid-dot-inputs")
            with command_binding_patches(account, homebrew, java_root, select_executable, select_java_home):
                with self.assertRaises(EVIDENCE.EvidenceError):
                    EVIDENCE.command_binding(parent_environment, invalid_just, BUN_BINARY_SHA256, rust_proof, host_proof, nextest_path)
            self.assertFalse(install_marker.exists())

            dot_path.unlink()
            dot_path.symlink_to(root / "missing-dot-target")
            broken_just = fixture_just("broken-dot-inputs")
            with command_binding_patches(account, homebrew, java_root, select_executable, select_java_home):
                with self.assertRaises(EVIDENCE.EvidenceError):
                    EVIDENCE.command_binding(parent_environment, broken_just, BUN_BINARY_SHA256, rust_proof, host_proof, nextest_path)
            self.assertFalse(install_marker.exists())

            self.assertFalse(install_marker.exists())

            commands_dir = Path(binding.path.split(os.pathsep)[0])
            (commands_dir / "grep").symlink_to(brew_bin / "grep")
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "authenticated artifact|directory changed"):
                EVIDENCE.assert_command_binding(binding, just)
