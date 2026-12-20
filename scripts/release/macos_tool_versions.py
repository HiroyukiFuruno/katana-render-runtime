from __future__ import annotations

from pathlib import Path
import platform
import re
import subprocess

import macos_binding_check
import macos_environment
import macos_policy
from macos_commands import SCOPE_PARAMETERS
from macos_host import is_supported_macos, java_vendor_from_settings
from macos_model import BunBinding, CommandBinding, EvidenceError, JustBinding
from macos_pinned_tools import validate_pinned_tools


def cargo_component_versions(
    environment: dict[str, str], binding: CommandBinding, just_binding: JustBinding,
) -> dict[str, str]:
    found: dict[str, str] = {}
    for name, command in (
        ("clippy", ("cargo", "clippy", "--version")),
        ("rustfmt", ("cargo", "fmt", "--version")),
    ):
        macos_binding_check.assert_command_binding(binding, just_binding)
        result = subprocess.run(
            command, cwd=macos_policy.ROOT, env=environment, text=True, capture_output=True, check=True,
        )
        macos_binding_check.assert_command_binding(binding, just_binding)
        versions = (result.stdout + result.stderr).strip().splitlines()
        if not versions or not versions[0].strip():
            raise EvidenceError(f"tool version is empty: {name}")
        found[name] = versions[0].strip()
    return found


def tool_versions(
    cargo_target_dir: Path, cargo_home: Path, bun_cache_dir: Path, just_binding: JustBinding,
    bun_binding: BunBinding, binding: CommandBinding,
) -> dict[str, str]:
    macos_binding_check.assert_command_binding(binding, just_binding)
    environment = macos_environment.command_environment(cargo_target_dir, cargo_home, bun_cache_dir, binding, just_binding)
    commands = {
        "macos": ("/usr/bin/sw_vers", "-productVersion"),
        "architecture": ("/usr/bin/uname", "-m"),
        "rustc": ("rustc", "--version"),
        "cargo": ("cargo", "--version"),
        "java": ("java", "-version"),
        "bun": ("bun", "--version"),
        "just": (str(just_binding.path), "--version"),
        "graphviz": ("dot", "-V"),
    }
    found: dict[str, str] = {}
    for name, command in commands.items():
        macos_binding_check.assert_command_binding(binding, just_binding)
        result = subprocess.run(
            command, cwd=macos_policy.ROOT, env=environment, text=True, capture_output=True, check=True,
        )
        macos_binding_check.assert_command_binding(binding, just_binding)
        value = (result.stdout + result.stderr).strip().splitlines()
        if not value or not value[0].strip():
            raise EvidenceError(f"tool version is empty: {name}")
        found[name] = value[0].strip()
    found.update(cargo_component_versions(environment, binding, just_binding))
    found.update({
        "just_path": str(just_binding.path),
        "just_release": just_binding.release_tag,
        "just_asset": just_binding.asset_name,
        "just_asset_url": just_binding.asset_url,
        "just_asset_sha256": just_binding.asset_sha256,
        "just_binary_sha256": just_binding.binary_sha256,
        "bun_release": bun_binding.release_tag,
        "bun_asset": bun_binding.asset_name,
        "bun_asset_url": bun_binding.asset_url,
        "bun_asset_sha256": bun_binding.asset_sha256,
        "bun_binary_sha256": bun_binding.binary_sha256,
        "command_binding": binding.proof_value(),
    })
    if found["just"] != just_binding.version:
        raise EvidenceError("trusted just version changed during collection")
    if found["architecture"] != "arm64":
        raise EvidenceError("local proof requires Apple Silicon (arm64)")
    if platform.system() != "Darwin":
        raise EvidenceError("local proof requires macOS")
    if not is_supported_macos(found["macos"]):
        raise EvidenceError("local proof requires macOS 26 or 27, matching the hosted macOS runner")
    macos_binding_check.assert_command_binding(binding, just_binding)
    rust_verbose = subprocess.run(
        ("rustc", "-vV"), cwd=macos_policy.ROOT, env=environment,
        text=True, capture_output=True, check=True,
    ).stdout
    macos_binding_check.assert_command_binding(binding, just_binding)
    host_target = re.search(r"(?m)^host: (\S+)$", rust_verbose)
    if host_target is None or host_target.group(1) != SCOPE_PARAMETERS["CARGO_BUILD_TARGET"]:
        raise EvidenceError("local Rust host target is not native Apple Silicon macOS")
    found["rust_host"] = host_target.group(1)
    found["java_home"] = environment["JAVA_HOME"]
    java_properties = subprocess.run(
        (str(Path(environment["JAVA_HOME"]) / "bin/java"), "-XshowSettings:properties", "-version"),
        cwd=macos_policy.ROOT, env=environment, text=True, capture_output=True, check=True,
    )
    macos_binding_check.assert_command_binding(binding, just_binding)
    found["java_vendor"] = java_vendor_from_settings(java_properties.stdout + java_properties.stderr)
    validate_pinned_tools(found)
    return found
