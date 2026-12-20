from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from freshness_loader import (
    tomllib,
)
from freshness_policy import (
    NON_RELEASE_CARGO_MANIFEST_PARTS,
)
from freshness_model import (
    Version,
    Package,
)


def load_bun_lock(path: Path) -> dict[str, object]:
    source = path.read_text(encoding="utf-8")
    result: list[str] = []
    quoted, escaped = False, False
    for index, character in enumerate(source):
        if quoted:
            result.append(character)
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
            continue
        if character == '"':
            quoted = True
        elif character == ",":
            following = source[index + 1 :].lstrip()
            if following.startswith(("}", "]")):
                continue
        result.append(character)
    return _string_keyed_object(json.loads("".join(result)), "bun.lock must be a JSON object")


def _string_keyed_object(value: object, message: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(message)
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise ValueError(message)
        result[key] = item
    return result


def cargo_metadata(root: Path) -> dict[str, object]:
    command = ["cargo", "metadata", "--format-version=1", "--all-features", "--locked", "--manifest-path", str(root / "Cargo.toml")]
    try:
        completed = subprocess.run(command, check=True, capture_output=True)
        payload = json.loads(completed.stdout.decode("utf-8"))
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cargo metadata failed: {exc}") from exc
    return _string_keyed_object(payload, "cargo metadata response must be a JSON object")


def _runtime_metadata(metadata: dict[str, object]) -> tuple[dict[str, object], dict[str, object]]:
    packages = metadata.get("packages")
    workspace_members = metadata.get("workspace_members")
    nodes = metadata.get("resolve")
    if not isinstance(packages, list) or not isinstance(workspace_members, list) or not isinstance(nodes, dict):
        raise ValueError("cargo metadata is missing KRR runtime resolution")
    runtime = [
        package
        for package in packages
        if isinstance(package, dict)
        and package.get("id") in workspace_members
        and package.get("name") == "katana-render-runtime"
    ]
    if len(runtime) != 1:
        raise ValueError("expected one resolved KRR runtime package")
    runtime_id = runtime[0].get("id")
    resolve_nodes = nodes.get("nodes")
    if not isinstance(runtime_id, str) or not isinstance(resolve_nodes, list):
        raise ValueError("cargo metadata is missing KRR runtime resolution nodes")
    runtime_nodes = [node for node in resolve_nodes if isinstance(node, dict) and node.get("id") == runtime_id]
    if len(runtime_nodes) != 1:
        raise ValueError("expected one resolved KRR runtime node")
    return runtime[0], runtime_nodes[0]


def rust_packages(root: Path, metadata: dict[str, object] | None = None) -> list[Package]:
    if metadata is None:
        metadata = cargo_metadata(root)
    packages = metadata.get("packages")
    workspace_members = metadata.get("workspace_members")
    resolve = metadata.get("resolve")
    if not isinstance(packages, list) or not isinstance(workspace_members, list) or not isinstance(resolve, dict):
        raise ValueError("cargo metadata response is missing package resolution data")
    packages_by_id = {
        item.get("id"): item
        for item in packages
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    nodes = resolve.get("nodes")
    if not isinstance(nodes, list):
        raise ValueError("cargo metadata response is missing resolve nodes")
    nodes_by_id = {
        item.get("id"): item
        for item in nodes
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    unresolved = list(workspace_members)
    expanded: set[str] = set()
    resolved_ids: set[str] = set()
    direct_ids: set[str] = set()
    while unresolved:
        package_id = unresolved.pop()
        if package_id in expanded:
            continue
        node = nodes_by_id.get(package_id)
        if node is None:
            if package_id in workspace_members:
                raise ValueError(f"workspace member missing from cargo metadata resolution: {package_id}")
            continue
        expanded.add(package_id)
        dependencies = node.get("deps")
        if not isinstance(dependencies, list):
            raise ValueError(f"resolved Rust package missing dependency data: {package_id}")
        for dependency in dependencies:
            if not isinstance(dependency, dict):
                raise ValueError("invalid cargo metadata dependency edge")
            dependency_id = dependency.get("pkg")
            if not isinstance(dependency_id, str):
                raise ValueError("invalid cargo metadata dependency edge")
            if package_id in workspace_members:
                direct_ids.add(dependency_id)
            resolved_ids.add(dependency_id)
            unresolved.append(dependency_id)
    resolved: dict[str, Package] = {}
    for package_id in resolved_ids:
        package = packages_by_id.get(package_id)
        if package is None:
            kind = "direct" if package_id in direct_ids else "resolved"
            raise ValueError(f"{kind} Rust package missing from cargo metadata: {package_id}")
        if not str(package.get("source", "")).startswith("registry+"):
            continue
        name, version = package.get("name"), package.get("version")
        if not isinstance(name, str) or not isinstance(version, str):
            raise ValueError(f"invalid cargo metadata package: {package_id}")
        Version.parse(version)
        resolved[package_id] = Package("Rust", name, version)
    if not resolved:
        raise ValueError("cargo metadata did not contain resolved registry Rust dependencies")
    return sorted(resolved.values(), key=lambda package: (package.name, Version.parse(package.current)))


def _load_manifest_payload(root: Path, manifest: Path) -> dict[str, object]:
    try:
        payload = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"failed to read Rust manifest {manifest}: {exc}") from exc
    return _string_keyed_object(payload, f"Rust manifest must be a table: {manifest}")


def release_cargo_manifests(root: Path) -> list[Path]:
    """List product manifests while excluding generated and diagnostic trees."""
    return [
        manifest
        for manifest in sorted(_cargo_manifests(root))
        if not any(part in NON_RELEASE_CARGO_MANIFEST_PARTS for part in manifest.relative_to(root).parts)
    ]


def _cargo_manifests(root: Path) -> list[Path]:
    manifests = []
    for parent, directories, files in os.walk(root):
        directories[:] = [name for name in directories if name not in NON_RELEASE_CARGO_MANIFEST_PARTS]
        if "Cargo.toml" in files:
            manifests.append(Path(parent) / "Cargo.toml")
    return manifests
