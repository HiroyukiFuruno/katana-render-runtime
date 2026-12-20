from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from cargo_capacity_guard_build_script_ownership import SourcePin, file_stamp, source_pin
from cargo_capacity_guard_different_flags_ownership import create_different_flags_ownership
from cargo_capacity_guard_debug_object_ownership import DebugObjectOwnership, create_debug_object_ownership
from cargo_capacity_guard_selected_cache_ownership import SelectedCacheOwnership, create_selected_cache_ownership

if TYPE_CHECKING:
    from cargo_capacity_guard_library_alias_ownership import LibraryAliasOwnership


def create_library_alias_ownership(root: Path, target: Path, metadata: dict[str, object], cargo: str, logs: Path,
                                   *, metadata_only: bool = False, archives_only: bool = False,
                                   legacy_llvm_diagnostic: bool = False) -> LibraryAliasOwnership:
    from cargo_capacity_guard_library_alias_ownership import _combined_verification
    from cargo_capacity_guard_library_alias_ownership import (
        _bind_compact_noso_verification,
        _checked_sweep_paths,
        _make_compact_noso_query,
        classifier_paths,
    )
    from cargo_capacity_guard_library_alias_ownership import LibraryAliasOwnership
    from cargo_capacity_guard import _array, _object, _selected_input_check, _text, selected_namespace_supported

    if root.resolve() != root or target != root / "target" or target.resolve() != target:
        raise RuntimeError("library alias owner requires the canonical host target")
    if metadata.get("target_directory") != str(target) or metadata.get("build_directory", metadata.get("target_directory")) != str(target):
        raise RuntimeError("library alias metadata target differs")
    if not selected_namespace_supported(root):
        raise RuntimeError("library alias compiler overrides are unsupported")
    check = _selected_input_check(root, metadata)
    environment = dict(os.environ)
    cargo_path = Path(cargo).resolve(strict=True)
    rustc_path = cargo_path.parent / "rustc"
    if cargo_path.name != "cargo" or cargo_path.parent.name != "bin" or cargo_path.parent.parent.parent.name != "toolchains":
        raise RuntimeError("library alias requires a canonical Rustup Cargo toolchain")
    if Path(shutil.which("cargo") or "").resolve() != cargo_path or Path(shutil.which("rustc") or "").resolve() != rustc_path:
        raise RuntimeError("library alias child PATH differs from the selected toolchain")
    toolchain = cargo_path.parent.parent.name
    tools = [cargo_path, rustc_path]
    for name in ("cargo-sweep", "rustc", "rustup"):
        resolved = shutil.which(name)
        if resolved is None:
            raise RuntimeError("library alias classifier tool is unavailable")
        tools.append(Path(resolved).resolve(strict=True))
    sweep_path = tools[2]
    pins = tuple(source_pin(path) for path in tools)
    packages: list[str] = []
    members = _array(metadata.get("workspace_members"), "library alias workspace")
    sources: list[SourcePin] = []
    for item in _array(metadata.get("packages"), "library alias packages"):
        package = _object(item, "library alias package")
        package_name = _text(package.get("name"), "library alias package name")
        if package_name not in ("kdr-linter", "katana-render-runtime") or package.get("id") not in members:
            continue
        manifest = Path(_text(package.get("manifest_path"), "library alias manifest"))
        if manifest != root / "crates" / package_name / "Cargo.toml":
            raise RuntimeError("library alias package manifest differs")
        sources.append(source_pin(manifest))
        for target_info in _array(package.get("targets"), "library alias targets"):
            info = _object(target_info, "library alias target")
            path = Path(_text(info.get("src_path"), "library alias source"))
            if not path.is_relative_to(manifest.parent):
                raise RuntimeError("library alias source escapes its package")
            sources.append(source_pin(path))
        packages.append(package_name)
    if sorted(packages) != ["katana-render-runtime", "kdr-linter"]:
        raise RuntimeError("library alias package metadata is incomplete")
    parser_root = Path(__file__).resolve().parents[1] / "release"
    sys.path.insert(0, str(parser_root))
    try:
        from produce_html_performance_evidence import command
    finally:
        sys.path.remove(str(parser_root))
    if Path(command.__code__.co_filename).resolve() != parser_root / "produce_html_performance_evidence.py":
        raise RuntimeError("library alias process owner has a foreign origin")

    compact_query = None
    compact_inputs: tuple[SourcePin, ...] = ()
    if sys.platform == "darwin" and not metadata_only and not legacy_llvm_diagnostic:
        compact_query, compact_inputs = _make_compact_noso_query(root, logs, environment)
    cache: SelectedCacheOwnership | None = None

    def verify() -> None:
        check()
        if (dict(os.environ) != environment
                or any(file_stamp(pin.path.lstat()) != pin.stamp or pin.path.resolve() != pin.path for pin in pins + tuple(sources) + compact_inputs)
                or cache is not None and any(file_stamp(pin.path.lstat()) != pin.stamp for item in cache.owners for pin in (item.manifest, item.source))):
            raise RuntimeError("library alias classifier inputs changed")

    def query(argv: list[str]) -> str:
        verify()
        query_environment = environment if not argv or argv[0] != str(sweep_path) else {**environment, "CARGO": str(cargo_path)}
        result = command(argv, role="metadata", cwd=root, env=query_environment, log_directory=logs, text=True)
        verify()
        return result

    if compact_query is not None:
        compact_query = _bind_compact_noso_verification(compact_query, verify)
    if query([str(sweep_path), "--version"]).strip() != "cargo-sweep 0.8.0":
        raise RuntimeError("library alias Sweep version differs")
    selected: set[Path] = set()
    for name in sorted(packages):
        selected.update(classifier_paths(query([str(cargo_path), "clean", "--dry-run", "-p", name, "-vv", "--manifest-path", str(root / "Cargo.toml")]), target, sweep=False))
    obsolete = _checked_sweep_paths(
        query([str(sweep_path), "sweep", "--dry-run", "--toolchains", toolchain, "-vv"]), target, toolchain
    )
    full = _object(json.loads(query([str(cargo_path), "metadata", "--offline", "--locked", "--all-features", "--format-version", "1", "--manifest-path", str(root / "Cargo.toml")])), "library Host graph")
    if full.get("workspace_members") != metadata.get("workspace_members"):
        raise RuntimeError("library alias Host graph workspace differs")
    cache = create_selected_cache_ownership(root, target, full, verify, str(cargo_path), library_alias=True)
    verify()
    combined = _combined_verification(cache, verify)
    package_names = sorted({_text(_object(item, "different flags package").get("name"), "package name") for item in _array(full.get("packages"), "different flags packages")})
    clean_command = [str(cargo_path), "clean", "--dry-run", "-vv", "--manifest-path", str(root / "Cargo.toml")]
    for name in package_names:
        clean_command.extend(["-p", name])
    different_selected = classifier_paths(query(clean_command), target, sweep=False)
    all_sweep = _checked_sweep_paths(query([str(sweep_path), "sweep", "--dry-run", "--time", "0", "-vv"]), target)
    different = create_different_flags_ownership(root, target, full, different_selected, all_sweep, verify, obsolete, include_standard_metadata=metadata_only)
    different.verify()
    confirmed_obsolete = _checked_sweep_paths(
        query([str(sweep_path), "sweep", "--dry-run", "--toolchains", toolchain, "-vv"]), target, toolchain
    )
    different.verify()
    if confirmed_obsolete != obsolete:
        raise RuntimeError("library alias Sweep compiler classification changed")
    debug_objects: DebugObjectOwnership | None = (
        None
        if metadata_only
        else create_debug_object_ownership(
            target, query, verify, archives=archives_only, compact_query=compact_query
        )
    )

    def complete() -> None:
        combined()
        different.verify()
        if debug_objects is not None:
            debug_objects.verify()
    assert cache is not None
    cache = replace(cache, verify=complete)
    return LibraryAliasOwnership(root, target, frozenset(selected), obsolete, complete, cache, different, debug_objects, metadata_only, archives_only)
