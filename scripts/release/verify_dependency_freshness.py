#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib import request as request

_directory = str(Path(__file__).resolve().parent)
sys.path.insert(0, _directory)
try:
    from freshness_loader import (
        load_toml_parser,
        verify_utf8_iter_retention as verify_utf8_iter_retention,
        load_pinned_parent_lock as load_pinned_parent_lock,
    )
    tomllib = load_toml_parser()
    from module_asset_provenance import direct_assets
    from freshness_policy import (
        TIMEOUT_SECONDS as TIMEOUT_SECONDS,
        RUNTIME_CATALOG as RUNTIME_CATALOG,
        RUNTIME_CATALOG_CLI as RUNTIME_CATALOG_CLI,
        V0425_FROZEN_RUST_CURRENT as V0425_FROZEN_RUST_CURRENT,
        V0425_FROZEN_BUN_CURRENT as V0425_FROZEN_BUN_CURRENT,
        V0426_FROZEN_BUN_CURRENT as V0426_FROZEN_BUN_CURRENT,
        V0426_FROZEN_RUST_CURRENT as V0426_FROZEN_RUST_CURRENT,
        V0426_FROZEN_RUNTIME_CURRENT as V0426_FROZEN_RUNTIME_CURRENT,
        V0424_FROZEN_BUN_CURRENT as V0424_FROZEN_BUN_CURRENT,
        V0424_FROZEN_RUST_CURRENT as V0424_FROZEN_RUST_CURRENT,
        V0424_FROZEN_RUNTIME_CURRENT as V0424_FROZEN_RUNTIME_CURRENT,
        MERMAID_SANKEY_PATCH_INPUTS as MERMAID_SANKEY_PATCH_INPUTS,
    )
    from freshness_model import (
        Version as Version,
        Package as Package,
        AlternateRegistryDependency as AlternateRegistryDependency,
    )
    from freshness_matching import (
        cargo_requirement_matches as cargo_requirement_matches,
        cargo_requirement_package as cargo_requirement_package,
    )
    from freshness_metadata import (
        cargo_metadata as cargo_metadata,
        rust_packages as rust_packages,
    )
    from freshness_svg import (
        verified_krr_usvg_skrifa_manifest as verified_krr_usvg_skrifa_manifest,
    )
    from freshness_declared import (
        rust_manifest_dependencies as rust_manifest_dependencies,
    )
    from freshness_registries import (
        rust_alternate_registry_dependencies as rust_alternate_registry_dependencies,
        cargo_registry_latest as cargo_registry_latest,
    )
    from freshness_locks import (
        rust_lock_is_latest_compatible as rust_lock_is_latest_compatible,
    )
    from freshness_history import (
        _has_exact_frozen_inputs as _has_exact_frozen_inputs,
        _is_verified_frozen_rust_resolution as _is_verified_frozen_rust_resolution,
        _is_verified_frozen_runtime_assets as _is_verified_frozen_runtime_assets,
        _is_verified_frozen_js_resolution as _is_verified_frozen_js_resolution,
        _is_verified_v0425_bun_freeze as _is_verified_v0425_bun_freeze,
        _is_verified_v0426_bun_freeze as _is_verified_v0426_bun_freeze,
    )
    from freshness_js import (
        js_packages as js_packages,
        js_lock_is_latest_compatible as js_lock_is_latest_compatible,
        verify_moon_version_pins as verify_moon_version_pins,
        runtime_assets as catalog_assets,
    )
    from freshness_network import (
        _StripAuthorizationRedirectHandler as _StripAuthorizationRedirectHandler,
        fetch as fetch,
        latest as network_latest,
        display_name as display_name,
        is_stale as is_stale,
    )
    from freshness_holds import (
        verify_current_utf8_iter_retention as verify_current_utf8_iter_retention,
    )
finally:
    sys.path.remove(_directory)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    return parser.parse_args()


def rust_alternate_registries_are_fresh(root: Path, dependencies: list[AlternateRegistryDependency]) -> bool:
    """Apply ``cargo upgrade --incompatible allow`` semantics per named registry."""
    return all(not is_stale(dependency.package, cargo_registry_latest(root, dependency)) for dependency in dependencies)


def runtime_assets(root: Path) -> list[Package]:
    return catalog_assets(root, MERMAID_SANKEY_PATCH_INPUTS)


def latest(package: Package) -> str:
    return network_latest(package, fetch)


def main(argv: list[str] | None = None) -> int:
    args = parse_args() if argv is None else argparse.Namespace(root=Path(argv[0]))
    try:
        verify_current_utf8_iter_retention(args.root)
        metadata = cargo_metadata(args.root)
        rust = rust_packages(args.root, metadata)
        coupled_skrifa_manifest = verified_krr_usvg_skrifa_manifest(args.root, metadata)
        if not rust_lock_is_latest_compatible(args.root):
            print("Dependency freshness check rejected this release:", file=sys.stderr)
            print("Rust Cargo.lock is not at the latest compatible resolution.", file=sys.stderr)
            print("Run `just depends-update-all`, review its generated changes, then rerun `just release-check`.", file=sys.stderr)
            return 1
        if not rust_alternate_registries_are_fresh(args.root, rust_alternate_registry_dependencies(args.root)):
            print("Dependency freshness check rejected this release:", file=sys.stderr)
            print("A Cargo alternate-registry dependency has an incompatible update available.", file=sys.stderr)
            print("Run `just depends-update-all`, review its generated changes, then rerun `just release-check`.", file=sys.stderr)
            return 1
        rust_manifest = rust_manifest_dependencies(args.root, coupled_skrifa_manifest, metadata)
        javascript = js_packages(args.root)
        if not js_lock_is_latest_compatible(args.root):
            print("Dependency freshness check rejected this release:", file=sys.stderr)
            print("JavaScript bun.lock is not at the latest compatible resolution.", file=sys.stderr)
            print("Run `just depends-update-all`, review its generated changes, then rerun `just release-check`.", file=sys.stderr)
            return 1
        packages = runtime_assets(args.root)
        freshness_packages = []
        if not _is_verified_frozen_rust_resolution(args.root):
            freshness_packages.extend(rust_manifest)
        if _is_verified_frozen_runtime_assets(args.root):
            print("Verified runtime asset inputs retained for the frozen release candidate.")
        else:
            freshness_packages.extend(direct_assets(args.root, metadata, packages))
        with ThreadPoolExecutor(max_workers=8) as executor:
            latest_versions = executor.map(
                latest,
                freshness_packages,
                timeout=TIMEOUT_SECONDS * len(freshness_packages),
            )
            resolved = [
                (freshness_packages[index], next(latest_versions))
                for index in range(len(freshness_packages))
            ]
    except (ValueError, OSError, TimeoutError, subprocess.TimeoutExpired, json.JSONDecodeError, UnicodeDecodeError) as exc:
        print(f"Dependency freshness check failed closed: {exc}", file=sys.stderr)
        return 1
    stale = [f"{package.ecosystem} {display_name(package)}: {package.current} -> {resolved_version}" for package, resolved_version in resolved if is_stale(package, resolved_version)]
    if stale:
        print("Dependency freshness check rejected this release:", file=sys.stderr)
        print("\n".join(stale), file=sys.stderr)
        print("Run `just depends-update-all`, review its generated changes, then rerun `just release-check`.", file=sys.stderr)
        return 1
    print(
        f"Dependency freshness check passed ({len(rust) + len(javascript) + len(packages)} "
        "resolved dependencies and pinned runtime assets; utf8_iter 1.0.4 is retained to "
        "preserve the immutable HTML performance parent closure)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
