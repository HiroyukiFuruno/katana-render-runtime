from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

from cargo_capacity_guard_debug_object_ownership import DebugObjectOwnership
from cargo_capacity_guard_different_flags_ownership import DifferentFlagsAnchor, DifferentFlagsOwnership
from cargo_capacity_guard_library_alias_ownership import (
    LibraryAliasGroup, LibraryAliasOwnership, create_library_alias_ownership,
)
from cargo_capacity_guard_build_script_ownership import source_pin
from cargo_capacity_guard_selected_cache_ownership import SelectedCacheOwnership
from cargo_capacity_guard_debug_object_ownership_test import _macho as debug_macho, _symtab as debug_symtab
import shutil
from cargo_capacity_guard_library_alias_ownership_test_fixtures import LibraryAliasTestBase


class ArchiveBase(LibraryAliasTestBase):
    def archive_flag_fixture(
        self, records: tuple[tuple[str, str, str], ...],
    ) -> tuple[LibraryAliasOwnership, dict[Path, DifferentFlagsAnchor]]:
        anchors: dict[Path, DifferentFlagsAnchor] = {}
        for index, (suffix, role, crate) in enumerate(records):
            path = self.deps / f"lib{crate}-{index + 1:016x}.{suffix}"
            path.write_bytes(b"!<arch>\narchive" if suffix in {"rlib", "a"} else b"candidate")
            anchors[path] = DifferentFlagsAnchor(self.owner / f"lib-{crate}.json", crate, role)
        different = DifferentFlagsOwnership(self.target, anchors, frozenset(), lambda: None)
        return replace(self.proof, different_flags=different, archives_only=True), anchors

    def fake_archive_consumer(self, eligible: set[Path]) -> SimpleNamespace:
        return SimpleNamespace(
            snapshot=None,
            capture_archives=lambda _files, _references, groups, _needed: frozenset(eligible),
        )

    def with_debug_capture(self, proof: LibraryAliasOwnership,
                           consumed: tuple[Path, ...] = ()) -> tuple[LibraryAliasOwnership, DebugObjectOwnership]:
        tool = self.root / "dsymutil"
        tool.write_bytes(b"fixture tool")
        endpoint = self.deps / "libconsumer.dylib"
        endpoint.write_bytes(debug_macho(2))

        def query(_argv: list[str]) -> str:
            return debug_symtab(*(str(path) for path in consumed))

        capture = DebugObjectOwnership(self.target, source_pin(tool), query, proof.verify)
        return replace(proof, debug_objects=capture), capture

    @staticmethod
    def allocated_object_bytes(group: frozenset[Path]) -> int:
        path = next(iter(group))
        return path.stat().st_blocks * 512

    def metadata_groups(self, groups: tuple[LibraryAliasGroup, ...]) -> bool:
        return any({self.metadata, self.alias}.issubset({path for path, _ in group.files}) for group in groups)

    def factory_metadata_opt_in(self, *, metadata_only: bool, archives_only: bool) -> bool:
        from types import ModuleType
        from unittest.mock import Mock

        root = self.root / f"factory-{metadata_only}-{archives_only}"
        root.mkdir()
        target = root / "target"
        toolchain = root / ".rustup/toolchains/test/bin"
        toolchain.mkdir(parents=True)
        cargo = toolchain / "cargo"
        rustc = toolchain / "rustc"
        sweep = root / "cargo-sweep"
        for path in (cargo, rustc, sweep):
            path.write_text("tool")
        packages: list[dict[str, object]] = []
        for name in ("kdr-linter", "katana-render-runtime"):
            package_root = root / "crates" / name
            package_root.mkdir(parents=True)
            manifest = package_root / "Cargo.toml"
            source = package_root / "lib.rs"
            manifest.write_text("[package]")
            source.write_text("// fixture")
            package_id = f"path+file:///{name}#0.1.0"
            packages.append({
                "id": package_id, "name": name, "manifest_path": str(manifest),
                "targets": [{"src_path": str(source)}],
            })
        workspace: dict[str, object] = {
            "target_directory": str(target), "build_directory": str(target),
            "workspace_members": [package["id"] for package in packages], "packages": packages,
        }
        logs = root / "logs"
        logs.mkdir()
        parser_path = Path(__file__).resolve().parents[1] / "release/produce_html_performance_evidence.py"
        parser_module = ModuleType("produce_html_performance_evidence")
        flags_factory = Mock(return_value=DifferentFlagsOwnership(target, {}, frozenset(), lambda: None))

        def command(argv: list[str], **_kwargs: object) -> str:
            if argv[0] == str(sweep) and argv[1:] == ["--version"]:
                return "cargo-sweep 0.8.0\n"
            if argv[0] == str(sweep):
                return "\n".join((
                    f"[DEBUG] cleaning: {json.dumps(str(target))} with "
                    + ("remove_not_built_with" if "--toolchains" in argv else "remove_older_than"),
                    f"[DEBUG] cleaning: {json.dumps(str(target / 'debug'))} with remove_not_built_with_in_a_profile",
                    *([f"[INFO] Using specified installed toolchains: {json.dumps(['test'])}"]
                      if "--toolchains" in argv else []),
                ))
            if "metadata" in argv:
                return json.dumps(workspace)
            return ""

        parser_module.__dict__["_dispatch"] = lambda argv, _kwargs: command(argv)
        exec(compile("def command(argv, **kwargs):\n    return _dispatch(argv, kwargs)",
                     str(parser_path), "exec"), parser_module.__dict__)
        with (
            patch.dict(os.environ, {"RUSTFLAGS": "-D warnings"}, clear=False),
            patch("cargo_capacity_guard.selected_namespace_supported", return_value=True),
            patch("cargo_capacity_guard._selected_input_check", return_value=lambda: None),
            patch.object(shutil, "which",
                  side_effect=lambda name: str(cargo if name == "cargo" else rustc if name == "rustc" else sweep)),
            patch.dict("sys.modules", {"produce_html_performance_evidence": parser_module}),
            patch("cargo_capacity_guard_library_alias_ownership_factory.create_selected_cache_ownership",
                  return_value=SelectedCacheOwnership(root, target, target / "debug", (), lambda: None)),
            patch("cargo_capacity_guard_library_alias_ownership_factory.create_different_flags_ownership", flags_factory),
            patch("cargo_capacity_guard_library_alias_ownership_factory.create_debug_object_ownership"),
            patch("cargo_capacity_guard_library_alias_ownership._make_compact_noso_query",
                  return_value=(lambda _paths: {}, ())) as compact_factory,
        ):
            create_library_alias_ownership(
                root, target, workspace, str(cargo), logs,
                metadata_only=metadata_only, archives_only=archives_only,
            )
        self.assertEqual(compact_factory.call_count, int(sys.platform == "darwin" and not metadata_only))
        value = flags_factory.call_args.kwargs["include_standard_metadata"]
        if not isinstance(value, bool):
            raise AssertionError("standard metadata opt-in was not boolean")
        return value
