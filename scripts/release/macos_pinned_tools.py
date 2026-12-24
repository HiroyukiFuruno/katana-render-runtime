from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import local_macos_tool_provenance as TOOL_PROVENANCE
import os
import re

import macos_analysis_tools
import macos_policy
from macos_commands import SCOPE_PARAMETERS
from macos_host import is_supported_macos, macos_bottle_tag
from macos_temurin import JAVA_LTS, matches_java_lts, matches_release
from macos_model import EvidenceError, is_sha256
from macos_policy import (
    BUN_ASSET_NAME,
    BUN_RELEASE_REPOSITORY,
    BUN_RELEASE_TAG,
    BUN_VERSION,
    COMMAND_PATH_POLICY,
    JAVA_VENDOR,
    JUST_RELEASE_REPOSITORY,
    RUST_COMPONENT_PACKAGES,
    SYSTEM_COMMAND_PATH,
)


def validate_pinned_tools(versions: Any) -> None:
    if not isinstance(versions, dict) or set(versions) != {
        "macos", "architecture", "rust_host", "rustc", "cargo", "clippy", "rustfmt",
        "java", "java_home", "java_vendor", "bun", "just", "just_path", "just_release",
        "just_asset", "just_asset_url", "just_asset_sha256", "just_binary_sha256",
        "bun_release", "bun_asset", "bun_asset_url", "bun_asset_sha256", "bun_binary_sha256",
        "command_binding", "graphviz",
    }:
        raise EvidenceError("local proof tool inventory is incomplete or unsupported")
    if (not is_supported_macos(versions.get("macos")) or versions.get("architecture") != "arm64"
            or versions.get("rust_host") != SCOPE_PARAMETERS["CARGO_BUILD_TARGET"]):
        raise EvidenceError("local proof host does not match the Apple Silicon CI platform")
    if not matches_java_lts(versions.get("java")):
        raise EvidenceError(f"local proof requires Java {JAVA_LTS}, matching the macOS CI setup")
    if versions.get("java_vendor") != JAVA_VENDOR:
        raise EvidenceError("local proof requires Temurin (Eclipse Adoptium), matching the macOS CI setup")
    java_home = versions.get("java_home")
    if not isinstance(java_home, str) or not Path(java_home).is_absolute():
        raise EvidenceError("local proof requires a validated absolute Java home")
    if versions.get("bun") != BUN_VERSION:
        raise EvidenceError("local proof requires Bun 1.4.5, matching the macOS CI setup")
    if (
        versions.get("bun_release") != BUN_RELEASE_TAG
        or versions.get("bun_asset") != BUN_ASSET_NAME
        or versions.get("bun_asset_url") != (
            f"https://github.com/{BUN_RELEASE_REPOSITORY}/releases/download/"
            f"{BUN_RELEASE_TAG}/{BUN_ASSET_NAME}"
        )
        or not is_sha256(versions.get("bun_asset_sha256"))
        or not is_sha256(versions.get("bun_binary_sha256"))
    ):
        raise EvidenceError("official Bun release identity or digest is invalid")
    just = versions.get("just")
    version = re.fullmatch(r"just (\d+\.\d+\.\d+)", just) if isinstance(just, str) else None
    if version is None:
        raise EvidenceError("local proof requires an authenticated just release")
    tag = version.group(1)
    asset_name = f"just-{tag}-aarch64-apple-darwin.tar.gz"
    if (versions.get("just_release") != tag or versions.get("just_asset") != asset_name
            or versions.get("just_asset_url") != f"https://github.com/{JUST_RELEASE_REPOSITORY}/releases/download/{tag}/{asset_name}"
            or not is_sha256(versions.get("just_asset_sha256"))
            or not is_sha256(versions.get("just_binary_sha256"))):
        raise EvidenceError("just release digest or asset identity is invalid")
    just_path = versions.get("just_path")
    if (not isinstance(just_path, str) or not Path(just_path).is_absolute()
            or Path(just_path).name != "just" or Path(just_path).parent.name != "trusted-just"
            or not any(part.startswith("krr-local-macos-inputs-") for part in Path(just_path).parts)):
        raise EvidenceError("just executable path is not the isolated authenticated tool")
    raw_binding = versions.get("command_binding")
    try:
        command = json.loads(raw_binding) if isinstance(raw_binding, str) else None
    except json.JSONDecodeError:
        command = None
    analysis = macos_analysis_tools.expected_analysis_tools(Path(just_path).parent.parent)
    required_executables = {
        *analysis,
        "just", "cargo-nextest", *macos_policy.RUST_EXECUTABLE_PATHS, "rustup", "bun", "bunx",
        "node", "magick", "chrome", "dot", "bash", "python3", "java", "git", "source_git", "sw_vers", "uname",
    }
    if (not isinstance(command, dict) or set(command) != {
            "path", "path_policy", "executables", "rust_components", "host_tool_provenance",
    }
            or not isinstance(command.get("path"), str) or not command["path"]
            or command.get("path_policy") != COMMAND_PATH_POLICY
            or not isinstance(command.get("rust_components"), dict)
            or set(command["rust_components"]) != set(RUST_COMPONENT_PACKAGES)
            or any(not is_sha256(value) for value in command["rust_components"].values())
            or not isinstance(command.get("executables"), dict)
            or set(command["executables"]) != required_executables):
        raise EvidenceError("shared command path binding is missing or invalid")
    if (not isinstance(command.get("host_tool_provenance"), dict)
            or command["host_tool_provenance"].get("policy") != TOOL_PROVENANCE.TOOL_PROVENANCE_POLICY):
        raise EvidenceError("shared native tool provenance is missing or unsupported")
    host_tools = command["host_tool_provenance"]
    identities = host_tools.get("identities")
    formulae = identities.get("graphviz") if isinstance(identities, dict) else None
    java_identity = identities.get("java") if isinstance(identities, dict) else None
    expected_tag = macos_bottle_tag(str(versions.get("macos", "")))
    if (set(host_tools) != {
            "policy", "identities", "graphviz_inventory_sha256", "java_inventory_sha256", "dot_path",
    }
            or not isinstance(identities, dict)
            or set(identities) != {"graphviz", "java", "host_tcb"}
            or identities.get("host_tcb") != TOOL_PROVENANCE.HOST_TCB_POLICY
            or not isinstance(formulae, list) or not 1 <= len(formulae) <= 96
            or not isinstance(java_identity, dict)
            or set(java_identity) != {"release", "asset", "url", "sha256"}
            or not is_sha256(host_tools.get("graphviz_inventory_sha256"))
            or not is_sha256(host_tools.get("java_inventory_sha256"))):
        raise EvidenceError("shared native tool provenance metadata is malformed")
    graphviz_identities: dict[str, dict[str, Any]] = {}
    for identity in formulae:
        if (not isinstance(identity, dict)
                or set(identity) != {"name", "version", "bottle_tag", "url", "sha256"}
                or not isinstance(identity.get("name"), str)
                or not re.fullmatch(r"[a-z0-9][a-z0-9+@._-]{0,79}", identity["name"])
                or not isinstance(identity.get("version"), str)
                or not re.fullmatch(r"[0-9][A-Za-z0-9.+_-]{0,79}", identity["version"])
                or identity.get("bottle_tag") != expected_tag
                or not is_sha256(identity.get("sha256"))
                or identity.get("url") != (
                    "https://ghcr.io/v2/homebrew/core/" + identity["name"].replace("@", "/")
                    + "/blobs/sha256:" + identity["sha256"]
                )
                or identity["name"] in graphviz_identities):
            raise EvidenceError("official Graphviz dependency identity is malformed")
        graphviz_identities[identity["name"]] = identity
    graphviz_identity = graphviz_identities.get("graphviz")
    java_release = java_identity.get("release")
    if (graphviz_identity is None or not isinstance(host_tools.get("dot_path"), str)
            or host_tools["dot_path"] != (
                "/opt/homebrew/Cellar/graphviz/" + graphviz_identity["version"] + "/bin/dot"
            )
            or not matches_release(java_release, java_identity.get("asset"), java_identity.get("url"))
            or not is_sha256(java_identity.get("sha256"))):
        raise EvidenceError("official Graphviz or Temurin release identity is malformed")
    java_path = Path(command["executables"]["java"][0])
    staged_dot = str(Path(just_path).parent.parent / "trusted-graphviz/dot")
    if (command["executables"]["dot"][0] not in (host_tools["dot_path"], staged_dot)
            or not java_path.is_relative_to(Path(versions["java_home"]))):
        raise EvidenceError("selected Graphviz or Java path does not identify the authenticated installation")
    graphviz_output = versions.get("graphviz")
    output_version = re.search(
        r"graphviz version\s+(\d+(?:\.\d+)+)", graphviz_output,
    ) if isinstance(graphviz_output, str) else None
    if output_version is None or output_version.group(1) != graphviz_identity["version"].split("_", 1)[0]:
        raise EvidenceError("Graphviz version output does not match the authenticated formula")
    for name, entry in command["executables"].items():
        if (not isinstance(entry, list) or len(entry) != 2 or not isinstance(entry[0], str)
                or not Path(entry[0]).is_absolute() or not is_sha256(entry[1])):
            raise EvidenceError(f"shared command executable identity is invalid: {name}")
    if command["executables"]["chrome"][0] != str(macos_policy.CHROME):
        raise EvidenceError("browser test must use the Google Chrome installation")
    for name, formula in (("node", "node"), ("magick", "imagemagick")):
        binary = Path(command["executables"][name][0])
        if (len(binary.parents) < 3 or binary.parent.name != "bin"
                or binary.parents[2] != macos_policy.HOMEBREW_ROOT / "Cellar" / formula
                or binary.name != name or ".." in binary.parts):
            raise EvidenceError("browser test helper path does not match the selected Homebrew tool")
    if command["executables"]["just"][0] != just_path:
        raise EvidenceError("shared command binding does not identify the authenticated just executable")
    if command["executables"]["cargo-nextest"][1] != macos_policy.NEXTEST_BINARY_SHA256:
        raise EvidenceError("shared command binding does not identify the official nextest binary")
    for name, identity in analysis.items():
        if tuple(command["executables"][name]) != identity:
            raise EvidenceError(f"analysis tool path or digest does not match the release: {name}")
    if command["executables"]["bun"][1] != versions["bun_binary_sha256"]:
        raise EvidenceError("shared command binding does not identify the authenticated Bun binary")
    if command["executables"]["bunx"] != command["executables"]["bun"]:
        raise EvidenceError("bunx must identify the same authenticated executable as bun")
    expected_commands = Path(just_path).parent.parent / "trusted-commands"
    expected_path = os.pathsep.join((str(expected_commands), *SYSTEM_COMMAND_PATH))
    if command["path"] != expected_path:
        raise EvidenceError("shared command PATH does not follow the isolated policy")
