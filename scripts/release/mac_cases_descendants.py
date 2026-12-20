from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import macos_host
import os
import shutil
import subprocess
import tempfile
import unittest

from mac_fixture_api import EVIDENCE
from mac_fixture_metadata import RUST_COMPONENT_DIGESTS, fixture_host_tool_proof


class DescendantToolTest(unittest.TestCase):
    def test_descendant_tools_resolve_from_one_binding_and_ignore_parent_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            inputs = root / "krr-local-macos-inputs-fixture"
            trusted = inputs / "trusted-tools"
            trusted_commands = inputs / "trusted-commands"
            trusted_just = inputs / "trusted-just"
            hostile = root / "hostile"
            trusted.mkdir(parents=True)
            trusted_commands.mkdir(mode=0o700)
            trusted_just.mkdir()
            hostile.mkdir()
            names = (
                "just", "cargo", "rustc", "cargo-clippy", "clippy-driver", "rustfmt", "bun",
                "dot", "bash", "python3", "java", "git", "source_git", "sw_vers", "uname",
            )
            trusted_markers = root / "trusted-markers"
            hostile_markers = root / "hostile-markers"
            trusted_markers.mkdir()
            hostile_markers.mkdir()
            entries = {}
            for name in names:
                trusted_binary = trusted / name
                trusted_binary.write_text(
                    f"#!/bin/sh\nprintf trusted > '{trusted_markers / name}'\nexit 0\n", encoding="utf-8",
                )
                trusted_binary.chmod(0o755)
                hostile_binary = hostile / name
                hostile_binary.write_text(
                    f"#!/bin/sh\nprintf hostile > '{hostile_markers / name}'\nexit 0\n", encoding="utf-8",
                )
                hostile_binary.chmod(0o755)
                if name == "just":
                    just_binary = trusted_just / "just"
                    shutil.copyfile(trusted_binary, just_binary)
                    just_binary.chmod(0o755)
                    trusted_binary = just_binary
                entries[name] = (str(trusted_binary), EVIDENCE.sha256_bytes(trusted_binary.read_bytes()))
                if name != "source_git":
                    (trusted_commands / name).symlink_to(trusted_binary)
            just_path = Path(entries["just"][0])
            just = EVIDENCE.JustBinding(
                just_path, "just 1.40.0", "1.40.0", "just-1.40.0-aarch64-apple-darwin.tar.gz",
                "https://github.com/casey/just/releases/download/1.40.0/just-1.40.0-aarch64-apple-darwin.tar.gz",
                "a" * 64, entries["just"][1],
            )
            source_git = Path("/usr/bin/git").resolve(strict=True)
            entries["source_git"] = (str(source_git), EVIDENCE.sha256_bytes(source_git.read_bytes()))
            path = os.pathsep.join((str(trusted_commands), *EVIDENCE.SYSTEM_COMMAND_PATH))
            binding = EVIDENCE.CommandBinding(
                path, entries, {}, RUST_COMPONENT_DIGESTS, fixture_host_tool_proof(),
            )
            host_tools_patcher = patch.object(macos_host, "verify_installed_host_tools")
            host_tools_patcher.start()
            self.addCleanup(host_tools_patcher.stop)
            EVIDENCE.assert_command_binding(binding, just)
            environment = {"PATH": path, "HOSTILE_PARENT_PATH": str(hostile)}
            result = subprocess.run(
                ("/bin/sh", "-c", "for tool in cargo rustc bun python3 bash java dot git; do \"$tool\" nested; done"),
                env=environment, text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({path.name for path in trusted_markers.iterdir()}, {"cargo", "rustc", "bun", "python3", "bash", "java", "dot", "git"})
            self.assertFalse(any(hostile_markers.iterdir()))
            EVIDENCE.assert_command_binding(binding, just)

            injected = trusted_commands / "grep"
            injected.symlink_to(hostile / "grep")
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "directory changed"):
                EVIDENCE.assert_command_binding(binding, just)
            injected.unlink()
            (trusted_commands / "cargo").unlink()
            (trusted_commands / "cargo").symlink_to(trusted / "rustc")
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "alias changed"):
                EVIDENCE.assert_command_binding(binding, just)

    @unittest.skipUnless(os.name == "posix", "POSIX child shell fixture is required")
    def test_excluded_homebrew_shadows_cannot_turn_failing_child_check_into_success(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            commands = root / "trusted-commands"
            commands.mkdir(mode=0o700)
            homebrew = root / "opt-homebrew-bin"
            homebrew.mkdir()
            markers = root / "shadow-executed"
            for name in ("grep", "shasum"):
                shadow = homebrew / name
                shadow.write_text(
                    f"#!/bin/sh\nprintf '{name}\\n' >> '{markers}'\nexit 0\n", encoding="utf-8",
                )
                shadow.chmod(0o755)
            input_file = root / "input.txt"
            input_file.write_text("actual content\n", encoding="utf-8")
            environment = {"PATH": os.pathsep.join((str(commands), *EVIDENCE.SYSTEM_COMMAND_PATH))}
            result = subprocess.run(
                ("/bin/sh", "-c", f"grep required-token '{input_file}' && shasum -a 256 '{input_file}'"),
                env=environment, text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(markers.exists())
