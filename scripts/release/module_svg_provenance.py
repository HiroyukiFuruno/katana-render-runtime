"""Validate the published SVG engine dependency boundary."""
from __future__ import annotations

import json
from pathlib import Path
from typing import cast

REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
RUNTIME = "katana-render-runtime"
ENGINE = "katana-svg-engine"
ENGINE_VERSION = "0.4.51"


def _object(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError(f"{label} must be an object")
    return cast(dict[str, object], value)


def _list(value: object, label: str) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list")
    return [_object(item, label) for item in value]


def _package(packages: list[dict[str, object]], name: str, version: str | None = None) -> dict[str, object]:
    matches = [item for item in packages if item.get("name") == name and (version is None or item.get("version") == version)]
    if len(matches) != 1:
        raise ValueError(f"expected one package: {name} {version or ''}".strip())
    return matches[0]


def _normal_dependency(dependencies: object, name: str, rename: str | None = None) -> dict[str, object]:
    matches = [item for item in _list(dependencies, "package dependencies") if item.get("name") == name and item.get("kind") is None and item.get("rename") == rename]
    if len(matches) != 1:
        raise ValueError(f"expected one normal dependency: {name}")
    return matches[0]


def verify_registry_requirement(dependency: dict[str, object], version: str) -> None:
    requirement = f"^{version}"
    if dependency.get("source") != REGISTRY or dependency.get("req") != requirement:
        raise ValueError(f"{dependency.get('name')} must use the approved registry requirement {requirement}")


def _manifest_dependency(dependencies: list[dict[str, object]], name: str, version: str, package: str | None = None) -> None:
    matches = [item for item in dependencies if item.get("name") == name]
    if len(matches) != 1 or matches[0].get("version") != version or matches[0].get("registry") not in (None, "crates-io"):
        raise ValueError(f"SVG engine manifest dependency is not approved: {name}")
    if package is not None and matches[0].get("package") != package:
        raise ValueError(f"SVG engine manifest package alias is not approved: {name}")


def _lock_entry(root: Path, name: str, version: str) -> dict[str, object]:
    import tomllib

    lock = tomllib.loads((root / "Cargo.lock").read_text(encoding="utf-8"))
    packages = _list(lock.get("package"), "Cargo.lock packages")
    matches = [item for item in packages if item.get("name") == name and item.get("version") == version]
    if len(matches) != 1:
        raise ValueError(f"Cargo.lock does not contain one package: {name} {version}")
    entry = matches[0]
    if entry.get("source") != REGISTRY or not isinstance(entry.get("checksum"), str):
        raise ValueError(f"Cargo.lock package is not a registry package with checksum: {name}")
    return entry


def _source_history(engine: dict[str, object]) -> str:
    manifest_path = engine.get("manifest_path")
    if not isinstance(manifest_path, str):
        raise ValueError("SVG engine manifest path is missing")
    manifest = Path(manifest_path)
    if not manifest.is_file():
        raise ValueError("published SVG engine Cargo.toml is unavailable")
    vcs_path = manifest.parent / ".cargo_vcs_info.json"
    if not vcs_path.is_file():
        raise ValueError("published SVG engine source history is unavailable")
    vcs = _object(json.loads(vcs_path.read_text(encoding="utf-8")), ".cargo_vcs_info.json")
    git = _object(vcs.get("git"), ".cargo_vcs_info.json git")
    if not isinstance(git.get("sha1"), str) or len(cast(str, git["sha1"])) != 40 or git.get("dirty", False) is not False:
        raise ValueError("published SVG engine source history is dirty or incomplete")
    return cast(str, git["sha1"])


def _engine_manifest(engine: dict[str, object]) -> dict[str, object]:
    path = Path(cast(str, engine["manifest_path"]))
    import tomllib

    return _object(tomllib.loads(path.read_text(encoding="utf-8")), "SVG engine Cargo.toml")


def _resolved_dependency(node: dict[str, object], name: str, version: str, package_name: str | None = None) -> dict[str, object]:
    names = {name, name.replace("-", "_")}
    resolved_name = package_name or name
    matches = [item for item in _list(node.get("deps"), "resolve dependencies") if item.get("name") in names and str(item.get("pkg", "")).endswith(f"#{resolved_name}@{version}")]
    if len(matches) != 1:
        raise ValueError(f"expected one resolved SVG engine dependency: {name} {version}")
    return matches[0]


def verify_split_svg(root: Path, metadata: dict[str, object]) -> None:
    """Verify KRR's sole normal SVG-engine edge and the published engine closure."""
    packages = _list(metadata.get("packages"), "cargo metadata packages")
    resolve = _object(metadata.get("resolve"), "cargo metadata resolve")
    runtime = _package(packages, RUNTIME)
    if runtime.get("source") is not None:
        raise ValueError("KRR runtime must be the workspace package")
    runtime_deps = _list(runtime.get("dependencies"), "KRR dependencies")
    engine_dep = _normal_dependency(runtime_deps, ENGINE)
    verify_registry_requirement(engine_dep, ENGINE_VERSION)
    runtime_id = runtime.get("id")
    nodes = _list(resolve.get("nodes"), "cargo metadata resolve nodes")
    runtime_node = next((item for item in nodes if item.get("id") == runtime_id), None)
    if runtime_node is None:
        raise ValueError("KRR runtime resolve node is missing")
    edge = _resolved_dependency(runtime_node, ENGINE, ENGINE_VERSION)
    engine_id = edge.get("pkg")
    engine = next((item for item in packages if item.get("id") == engine_id), None)
    if engine is None or engine.get("name") != ENGINE or engine.get("version") != ENGINE_VERSION or engine.get("source") != REGISTRY:
        raise ValueError("resolved SVG engine is not the approved registry package")
    engine_lock = _lock_entry(root, ENGINE, ENGINE_VERSION)
    source_sha = _source_history(engine)
    proof_path = root / "docs/release/module-proofs.json"
    proof = _object(json.loads(proof_path.read_text(encoding="utf-8")), "module proofs")
    proof_crates = _object(proof.get("crates"), "module proof crates")
    engine_proof = _object(proof_crates.get(ENGINE), "SVG engine module proof")
    if engine_proof.get("source_sha") != source_sha or engine_proof.get("checksum") != engine_lock.get("checksum"):
        raise ValueError("SVG engine source SHA or checksum differs from module proof")
    manifest = _engine_manifest(engine)
    dependencies = _object(manifest.get("dependencies"), "SVG engine dependencies")
    manifest_dependencies: list[dict[str, object]] = []
    for name, value in dependencies.items():
        declaration = _object(value, f"SVG engine dependency: {name}")
        declaration["name"] = name
        manifest_dependencies.append(declaration)
    _manifest_dependency(manifest_dependencies, "svg_harfrust", "0.12.0", "harfrust")
    _manifest_dependency(manifest_dependencies, "harfrust", "0.16.2")
    _manifest_dependency(manifest_dependencies, "skrifa", "^0.50")
    engine_node = next((item for item in nodes if item.get("id") == engine_id), None)
    if engine_node is None:
        raise ValueError("SVG engine resolve node is missing")
    for name, version, package_name in (("svg_harfrust", "0.12.0", "harfrust"), ("harfrust", "0.16.2", None), ("skrifa", "0.50.0", None)):
        edge = _resolved_dependency(engine_node, name, version, package_name)
        resolved = next((item for item in packages if item.get("id") == edge.get("pkg")), None)
        if resolved is None or resolved.get("source") != REGISTRY or resolved.get("name") != (package_name or name):
            raise ValueError(f"resolved SVG font dependency is not registry-backed: {name}")
        _lock_entry(root, cast(str, resolved["name"]), version)
