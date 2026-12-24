from __future__ import annotations

from pathlib import Path
from typing import Any
import json
import local_macos_tool_provenance as TOOL_PROVENANCE

from macos_commands import COMMANDS, SCOPE_PARAMETERS, scope_digest
from macos_github import iso_timestamp
from macos_graphviz_launcher import expected_command
from macos_host import is_supported_macos
from macos_temurin import matches_java_lts
from macos_model import BunBinding, EvidenceError, RustComponentProof, is_sha256
from macos_pinned_tools import validate_pinned_tools
from macos_policy import BUN_VERSION, FRESHNESS_SECONDS, JAVA_VENDOR, SCHEMA
from macos_rust_proof import validate_stable_rust_tools


def valid_payload(
    comment: dict[str, Any], payload: dict[str, Any], repository: str, number: int,
    base_sha: str, head_sha: str, expected_workflow_digest: str, now: int, owner_login: str,
    stable_versions: dict[str, str], just_release_metadata: dict[str, str],
    bun_binding: BunBinding, rust_proof: RustComponentProof,
    host_tool_proof: TOOL_PROVENANCE.HostToolProof,
) -> bool:
    user, association = comment.get("user"), comment.get("author_association")
    if not isinstance(user, dict) or user.get("login", "").lower() != owner_login.lower() or association != "OWNER":
        return False
    required = {
        "schema", "repository", "pull_request", "base_sha", "head_sha", "workflow_sha256",
        "scope_sha256", "completed_at", "platform", "tools", "environment", "commands", "logs_sha256",
    }
    if set(payload) != required:
        return False
    if (
        type(payload.get("schema")) is not int or payload.get("schema") != SCHEMA
        or payload.get("repository", "").lower() != repository.lower()
        or type(payload.get("pull_request")) is not int or payload.get("pull_request") != number
        or payload.get("base_sha") != base_sha
        or payload.get("head_sha") != head_sha
        or payload.get("workflow_sha256") != expected_workflow_digest
        or payload.get("scope_sha256") != scope_digest(expected_workflow_digest)
        or payload.get("platform") != "macos-arm64"
    ):
        return False
    completed = iso_timestamp(payload.get("completed_at"))
    created = iso_timestamp(comment.get("created_at"))
    updated = iso_timestamp(comment.get("updated_at"))
    if created != updated or abs(completed - created) > 300 or now - completed < 0 or now - completed > FRESHNESS_SECONDS:
        return False
    tools = payload.get("tools")
    if not isinstance(tools, dict) or set(tools) != {
        "macos", "architecture", "rust_host", "rustc", "cargo", "clippy", "rustfmt",
        "java", "java_home", "java_vendor", "bun", "just", "just_path", "just_release",
        "just_asset", "just_asset_url", "just_asset_sha256", "just_binary_sha256",
        "bun_release", "bun_asset", "bun_asset_url", "bun_asset_sha256", "bun_binary_sha256",
        "command_binding", "graphviz"
    } or any(not isinstance(value, str) or not value.strip() for value in tools.values()):
        return False
    if not Path(tools["java_home"]).is_absolute():
        return False
    if (tools.get("architecture") != "arm64" or not is_supported_macos(tools.get("macos"))
            or tools.get("rust_host") != SCOPE_PARAMETERS["CARGO_BUILD_TARGET"]):
        return False
    if (not matches_java_lts(tools.get("java")) or tools.get("java_vendor") != JAVA_VENDOR
            or tools.get("bun") != BUN_VERSION):
        return False
    try:
        validate_stable_rust_tools(tools, stable_versions)
        validate_pinned_tools(tools)
    except EvidenceError:
        return False
    if (tools.get("just_release") != just_release_metadata.get("tag")
            or tools.get("just_asset") != just_release_metadata.get("asset")
            or tools.get("just_asset_url") != just_release_metadata.get("url")
            or tools.get("just_asset_sha256") != just_release_metadata.get("sha256")):
        return False
    if (
        tools.get("bun_release") != bun_binding.release_tag
        or tools.get("bun_asset") != bun_binding.asset_name
        or tools.get("bun_asset_url") != bun_binding.asset_url
        or tools.get("bun_asset_sha256") != bun_binding.asset_sha256
        or tools.get("bun_binary_sha256") != bun_binding.binary_sha256
    ):
        return False
    try:
        command_binding = json.loads(tools["command_binding"])
        if command_binding["host_tool_provenance"] != TOOL_PROVENANCE.serialized_host_tool_proof(host_tool_proof):
            return False
        dot_identity = host_tool_proof.graphviz_files.get(host_tool_proof.dot_path)
        java_binary_path = TOOL_PROVENANCE.resolve_inventory_path(host_tool_proof.java_files, "bin/java")
        java_identity = host_tool_proof.java_files.get(java_binary_path)
        if (dot_identity is None or dot_identity.kind != "file"
                or java_identity is None or java_identity.kind != "file"
                or command_binding["executables"]["java"][0] != str(Path(tools["java_home"]) / java_binary_path)
                or tuple(command_binding["executables"]["dot"]) != expected_command(host_tool_proof, Path(tools["just_path"]))
                or command_binding["executables"]["java"][1] != java_identity.value):
            return False
        if command_binding["executables"]["bun"][1] != bun_binding.binary_sha256:
            return False
        if command_binding["rust_components"] != rust_proof.components:
            return False
        if any(command_binding["executables"][name][1] != digest
               for name, digest in rust_proof.executables.items()):
            return False
    except (KeyError, IndexError, TypeError, json.JSONDecodeError, TOOL_PROVENANCE.ProvenanceError):
        return False
    if payload.get("environment") != SCOPE_PARAMETERS:
        return False
    commands = payload.get("commands")
    if not isinstance(commands, list) or len(commands) != len(COMMANDS):
        return False
    for actual, (command_id, argv) in zip(commands, COMMANDS, strict=True):
        if (
            not isinstance(actual, dict) or set(actual) != {"id", "argv", "exit_code", "duration_ms", "log_sha256"}
            or actual.get("id") != command_id or actual.get("argv") != list(argv)
            or type(actual.get("exit_code")) is not int or actual.get("exit_code") != 0
            or type(actual.get("duration_ms")) is not int
            or actual["duration_ms"] < 0 or not is_sha256(actual.get("log_sha256"))
        ):
            return False
    return is_sha256(payload.get("logs_sha256"))
