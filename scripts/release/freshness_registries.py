from __future__ import annotations

import re
import subprocess
from pathlib import Path

from freshness_model import (
    Version,
    AlternateRegistryDependency,
)
from freshness_matching import (
    cargo_requirement_package,
)
from freshness_metadata import (
    _load_manifest_payload,
    release_cargo_manifests,
)
from freshness_loader import (
    load_pinned_parent_lock,
    _raw_packages,
)


def verify_retained_harness_baseline(root: Path) -> None:
    lock = root / "scripts/html/performance-harness/Cargo.lock"
    if lock.is_symlink() or not lock.is_file():
        raise ValueError("HTML performance harness Cargo.lock is unavailable")
    identity = ("katana-render-runtime", "0.4.23", "registry+https://github.com/rust-lang/crates.io-index")
    expected = _raw_packages(load_pinned_parent_lock(root)).get(identity)
    actual = _raw_packages(lock.read_bytes()).get(identity)
    if expected is None or actual is None or expected[0] != actual[0]:
        raise ValueError("HTML performance harness baseline package differs from the immutable parent")


def rust_alternate_registry_dependencies(root: Path) -> list[AlternateRegistryDependency]:
    """Return direct requirements resolved through named Cargo registries."""
    dependencies: dict[tuple[str, str, str, int | None, str | None, str | None], AlternateRegistryDependency] = {}
    for manifest in release_cargo_manifests(root):
        payload = _load_manifest_payload(root, manifest)
        sections = ("dependencies", "dev-dependencies", "build-dependencies")
        tables: list[object] = [payload.get(section) for section in sections]
        target = payload.get("target")
        if isinstance(target, dict):
            for target_config in target.values():
                if isinstance(target_config, dict):
                    tables.extend(target_config.get(section) for section in sections)
        workspace = payload.get("workspace")
        if isinstance(workspace, dict):
            tables.append(workspace.get("dependencies"))
        for declarations in tables:
            if not isinstance(declarations, dict):
                continue
            for declared_name, declaration in declarations.items():
                if not isinstance(declared_name, str) or not isinstance(declaration, dict):
                    continue
                registry = declaration.get("registry")
                if registry is None:
                    continue
                if (manifest == root / "scripts/html/performance-harness/Cargo.toml"
                        and declarations is payload.get("dependencies") and declared_name == "baseline"
                        and declaration == {"package": "katana-render-runtime", "version": "=0.4.23",
                                            "registry": "crates-io", "optional": True}):
                    verify_retained_harness_baseline(root)
                    continue
                if not isinstance(registry, str) or not registry:
                    raise ValueError(f"invalid Rust dependency registry in {manifest}: {declared_name}")
                version = declaration.get("version")
                if not isinstance(version, str):
                    continue
                package_name = declaration.get("package", declared_name)
                if not isinstance(package_name, str):
                    raise ValueError(f"invalid Rust dependency package name in {manifest}: {declared_name}")
                try:
                    package = cargo_requirement_package(package_name, version)
                except ValueError as exc:
                    raise ValueError(
                        f"unsupported Cargo version requirement in {manifest}: {declared_name} = {version!r}"
                    ) from exc
                key = (
                    registry, package.name, package.current, package.incompatible_prefix_length,
                    package.requirement_operator, package.cargo_requirement,
                )
                dependencies[key] = AlternateRegistryDependency(package, registry)
    return sorted(dependencies.values(), key=lambda dependency: (dependency.registry, dependency.package.name, Version.parse(dependency.package.current)))


def cargo_registry_latest(root: Path, dependency: AlternateRegistryDependency) -> str:
    """Query a Cargo registry without exposing its response or credentials."""
    registry_option = "--index" if "://" in dependency.registry else "--registry"
    completed = subprocess.run(
        [
            "cargo", "search", registry_option, dependency.registry,
            "--limit", "1", "--color", "never", dependency.package.name,
        ],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if completed.returncode != 0:
        raise ValueError(f"Cargo registry query failed for {dependency.registry}:{dependency.package.name}")
    pattern = rf"(?m)^{re.escape(dependency.package.name)}\s*=\s*\"([^\"]+)\"(?:\s|$)"
    match = re.search(pattern, completed.stdout)
    if match is None:
        raise ValueError(f"Cargo registry query returned no exact package for {dependency.registry}:{dependency.package.name}")
    try:
        Version.parse(match.group(1))
    except ValueError as exc:
        raise ValueError(f"Cargo registry query returned an invalid version for {dependency.registry}:{dependency.package.name}") from exc
    return match.group(1)
