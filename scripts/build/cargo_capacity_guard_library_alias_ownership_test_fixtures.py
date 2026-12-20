from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
import tempfile
import unittest

from cargo_capacity_guard_different_flags_ownership import DifferentFlagsAnchor, DifferentFlagsOwnership
from cargo_capacity_guard_library_alias_ownership import (
    LibraryAliasGroup, LibraryAliasOwnership, library_alias_groups,
)
from cargo_capacity_guard_lock import EvictionReport, ProfileLocks, _fingerprint_files, evict_artifacts
from cargo_capacity_guard_debug_object_ownership_test import _macho as debug_macho


class LibraryAliasTestBase(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.target = self.root / "target"
        self.profile = self.target / "debug"
        self.deps = self.profile / "deps"
        self.deps.mkdir(parents=True)
        (self.profile / ".fingerprint").mkdir()
        self.owner = self.profile / "incremental" / "library-123456789abcd"
        self.session = self.owner / ("s-0000000001-0000001-" + "a" * 25)
        self.session.mkdir(parents=True)
        self.lock = self.owner / "s-0000000001-0000001.lock"
        self.lock.write_bytes(b"")
        self.metadata = self.session / "metadata.rmeta"
        self.metadata.write_bytes(b"optional metadata")
        self.alias = self.deps / "liblibrary-1234567890abcdef.rmeta"
        os.link(self.metadata, self.alias)
        self.object = self.session / "output.o"
        self.object.write_bytes(b"object work product")
        for name in ("dep-graph.bin", "query-cache.bin", "work-products.bin"):
            (self.session / name).write_bytes(b"cache index")
        self.protected = self.profile / "current"
        self.protected.write_bytes(b"current compiled output")
        self.proof = LibraryAliasOwnership(self.root, self.target, frozenset({self.metadata}),
                                           frozenset({self.alias}), lambda: None)

    def census(self) -> list[tuple[Path, os.stat_result]]:
        return _fingerprint_files(self.target, self.target.stat().st_dev)[0]

    def groups(self, proof: LibraryAliasOwnership | None = None) -> int:
        return len(library_alias_groups(proof or self.proof, self.census(), set(), []))

    def base_object_group(self) -> tuple[LibraryAliasOwnership, frozenset[Path]]:
        self.object.write_bytes(debug_macho(1))
        anchor = self.deps / "library-1234567890abcdef.output.abc.rcgu.o"
        os.link(self.object, anchor)
        proof = replace(self.proof,
            cargo_selected=self.proof.cargo_selected | {self.object},
            sweep_selected=self.proof.sweep_selected | {anchor})
        return proof, frozenset({self.object, anchor})

    def old_flags_object_groups(self, count: int) -> tuple[LibraryAliasOwnership, tuple[frozenset[Path], ...]]:
        anchors: dict[Path, DifferentFlagsAnchor] = {}
        incremental_paths: set[Path] = set()
        object_groups: list[frozenset[Path]] = []
        for index in range(count):
            crate = f"oldflags{index}"
            digest = f"{index + 1:016x}"
            anchor = self.deps / f"{crate}-{digest}.0.rcgu.o"
            anchor.write_bytes(debug_macho(1))
            owner = self.profile / "incremental" / f"{crate}-{'a' * 13}"
            session = owner / f"s-0000000001-0000001-{'b' * 25}"
            session.mkdir(parents=True)
            incremental = session / "output.o"
            os.link(anchor, incremental)
            for name in ("dep-graph.bin", "query-cache.bin"):
                (session / name).write_bytes(b"fixture index")
            fingerprint = owner / "lib-oldflags.json"
            record = DifferentFlagsAnchor(fingerprint, crate, "object")
            anchors[anchor] = record
            incremental_paths.add(incremental)
            object_groups.append(frozenset({anchor, incremental}))
        different_flags = DifferentFlagsOwnership(self.target, anchors, frozenset(incremental_paths),
            lambda: None, anchors)
        return replace(self.proof, different_flags=different_flags), tuple(object_groups)

    def different_flags_library_group(self, role: str) -> tuple[LibraryAliasOwnership, Path]:
        crate = "oldflags" + role
        digest = "1" * 16
        anchor = self.deps / f"lib{crate}-{digest}.{role}"
        anchor.write_bytes(b"!<arch>\n" if role == "rlib" else debug_macho(6))
        fingerprint = self.owner / f"lib-{crate}.json"
        flags = DifferentFlagsOwnership(
            self.target, {anchor: DifferentFlagsAnchor(fingerprint, crate, role)}, frozenset(),
            lambda: None,
        )
        return replace(self.proof, different_flags=flags), anchor

    @staticmethod
    def selected_object_paths(groups: tuple[LibraryAliasGroup, ...]) -> set[Path]:
        return {path for group in groups for path, _ in group.files if path.suffix == ".o"}

    def evict(self, dry_run: bool, references: tuple[Path, ...] = ()) -> EvictionReport:
        with ProfileLocks(self.target) as epoch:
            epoch.input_check = self.proof.verify
            _, result = evict_artifacts(
                self.target, 0, 1, dry_run, (self.protected, *references), epoch,
                retained_profiles=(self.profile,), selected_package_profiles=(self.profile,),
                library_alias_ownership=self.proof,
                selected_cache_ownership=self.proof.cache,
            )
            return result
