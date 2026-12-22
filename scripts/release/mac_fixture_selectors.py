from __future__ import annotations

from pathlib import Path
from typing import Protocol
from unittest.mock import patch
import macos_host
import os
import stat
import subprocess
import sys
import unittest

from mac_fixture_api import EVIDENCE, HostToolProof, JavaHomeRunner, JustBinding, TrustedExecutableSelector


class CommandBinding(Protocol):
    path: str
    executables: dict[str, tuple[str, str]]


def tool_selectors(
    case: unittest.TestCase, root: Path, host_proof: HostToolProof, java_home: Path,
) -> tuple[TrustedExecutableSelector, JavaHomeRunner]:
    python_tool = root / "python/bin/python3"
    python_tool.parent.mkdir(parents=True)
    python_tool.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    python_tool.chmod(0o755)
    os_bin = root / "os-tools"
    os_bin.mkdir()
    system_tools = {}
    for name in ("git", "sw_vers", "uname"):
        tool = os_bin / name
        tool.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        tool.chmod(0o755)
        system_tools[Path("/usr/bin") / name] = tool
    chrome = os_bin / "Google Chrome"
    chrome.write_bytes(b"chrome fixture")
    chrome.chmod(0o755)
    system_tools[Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")] = chrome
    system_tools[Path("/bin/bash")] = Path("/bin/bash").resolve(strict=True)

    original_trusted = EVIDENCE.trusted_executable

    def select_executable(path: Path, roots: tuple[Path, ...]) -> Path:
        candidate = Path(path)
        if candidate in system_tools:
            return system_tools[candidate].resolve(strict=True)
        if candidate == Path(sys.executable):
            return python_tool.resolve(strict=True)
        executable = original_trusted(candidate, roots)
        if not isinstance(executable, Path):
            raise AssertionError("trusted executable fixture must resolve to a path")
        return executable

    original_run = subprocess.run

    def verify_fixture_host_tools(proof: HostToolProof, selected_java_home: Path) -> None:
        case.assertEqual(proof, host_proof)
        for raw_path, identity in proof.graphviz_files.items():
            path = Path(raw_path)
            if (not path.is_file() or path.is_symlink()
                    or stat.S_IMODE(path.stat().st_mode) & 0o111 != identity.mode
                    or EVIDENCE.sha256_bytes(path.read_bytes()) != identity.value):
                raise EVIDENCE.EvidenceError(
                    "installed Graphviz fixture differs from authenticated artifact",
                )
        for relative_path, identity in proof.java_files.items():
            path = selected_java_home / relative_path
            if (not path.is_file() or path.is_symlink()
                    or stat.S_IMODE(path.stat().st_mode) & 0o111 != identity.mode
                    or EVIDENCE.sha256_bytes(path.read_bytes()) != identity.value):
                raise EVIDENCE.EvidenceError(
                    "installed Java fixture differs from authenticated artifact",
                )

    host_tools_patcher = patch.object(
        macos_host, "verify_installed_host_tools", side_effect=verify_fixture_host_tools,
    )
    host_tools_patcher.start()
    case.addCleanup(host_tools_patcher.stop)

    def select_java_home(
        arguments: tuple[str, ...], *, cwd: Path, env: dict[str, str],
        text: bool, capture_output: bool, check: bool,
    ) -> subprocess.CompletedProcess[str]:
        if tuple(arguments) == ("/usr/libexec/java_home", "-v", "25"):
            return subprocess.CompletedProcess(arguments, 0, stdout=str(java_home) + "\n", stderr="")
        return original_run(
            arguments, cwd=cwd, env=env, text=text, capture_output=capture_output, check=check,
        )
    return select_executable, select_java_home


def check_shell_commands(
    case: unittest.TestCase, root: Path, brew_bin: Path, binding: CommandBinding, just: JustBinding, marker: Path,
) -> None:
    case.assertEqual(binding.executables["bash"][0], str(Path("/bin/bash").resolve(strict=True)))
    environment = {"PATH": binding.path}
    EVIDENCE.assert_command_binding(binding, just)
    case.assertEqual(binding.executables["bunx"], binding.executables["bun"])
    case.assertTrue((just.path.parent.parent / "trusted-commands/bunx").samefile(binding.executables["bun"][0]))
    nested = subprocess.run(
        EVIDENCE.bind_command(("just", "nested-recipe"), just),
        env=environment, text=True, capture_output=True, check=False,
    )
    EVIDENCE.assert_command_binding(binding, just)
    case.assertEqual(nested.returncode, 0, nested.stdout + nested.stderr)
    case.assertEqual(marker.read_text().strip(), "rust-cargo")
    system_bash = subprocess.run(
        (binding.executables["bash"][0], "-c", "printf system-bash"),
        env=environment, text=True, capture_output=True, check=False,
    )
    EVIDENCE.assert_command_binding(binding, just)
    case.assertEqual(system_bash.returncode, 0, system_bash.stderr)
    case.assertEqual(system_bash.stdout, "system-bash")

    shadow_markers = root / "shadow-executed"
    (brew_bin / "grep").write_text(
        f"#!/bin/sh\nprintf '%s\\n' grep >> '{shadow_markers}'\nexit 1\n", encoding="utf-8",
    )
    (brew_bin / "grep").chmod(0o755)
    (brew_bin / "shasum").write_text(
        f"#!/bin/sh\nprintf '%s\\n' shasum >> '{shadow_markers}'\nexit 0\n", encoding="utf-8",
    )
    (brew_bin / "shasum").chmod(0o755)
    grep_check = ("/bin/sh", "-c", "if printf 'forbidden egui\\n' | grep -E 'forbidden[[:space:]]+egui'; then exit 1; fi")
    checksums = root / "bad.sha256"
    (root / "prohibited.txt").write_text("wrong checksum\n", encoding="utf-8")
    checksums.write_text("0" * 64 + "  prohibited.txt\n", encoding="utf-8")
    checksum_check = ("shasum", "-a", "256", "-c", str(checksums))
    old_environment = {"PATH": os.pathsep.join((str(brew_bin), *EVIDENCE.SYSTEM_COMMAND_PATH))}
    for command in (grep_check, checksum_check):
        old_result = subprocess.run(command, cwd=root, env=old_environment, text=True, capture_output=True)
        case.assertEqual(old_result.returncode, 0, old_result.stdout + old_result.stderr)
    case.assertEqual(shadow_markers.read_text().splitlines(), ["grep", "shasum"])
    shadow_markers.unlink()

    for command in (grep_check, checksum_check):
        EVIDENCE.assert_command_binding(binding, just)
        safe_result = subprocess.run(command, cwd=root, env=environment, text=True, capture_output=True)
        EVIDENCE.assert_command_binding(binding, just)
        case.assertNotEqual(safe_result.returncode, 0, safe_result.stdout + safe_result.stderr)
    case.assertFalse(shadow_markers.exists())
    EVIDENCE.assert_command_binding(binding, just)
