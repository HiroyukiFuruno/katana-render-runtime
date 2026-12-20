from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
from types import SimpleNamespace
from typing import cast

from cargo_capacity_guard_debug_object_ownership import DebugObjectOwnership
from cargo_capacity_guard_different_flags_ownership import DifferentFlagsAnchor, DifferentFlagsOwnership
from cargo_capacity_guard_library_alias_ownership import (
    library_alias_groups,
)
from cargo_capacity_guard_build_script_ownership import file_stamp, source_pin
from cargo_capacity_guard_selected_cache_ownership import SelectedCacheOwner, SelectedCacheOwnership
from cargo_capacity_guard_library_alias_ownership_test_archive_fixtures import ArchiveBase


class LibraryAliasTests(ArchiveBase):
    def test_archives_only_requires_llvm_and_authoritative_rlib_role(self) -> None:
        proof, anchors = self.archive_flag_fixture((
            ("rlib", "rlib", "archive-good"), ("a", "rlib", "archive-a"),
            ("dylib", "dylib", "archive-dylib"), ("o", "object", "archive-object"),
            ("rmeta", "rmeta", "archive-metadata"),
        ))
        all_paths = set(anchors)
        unproved = library_alias_groups(proof, self.census(), set(), [])
        self.assertFalse(unproved)

        capture_calls: list[tuple[frozenset[Path], ...]] = []

        def capture(_files: object, _references: object, groups: tuple[frozenset[Path], ...], _needed: int) -> frozenset[Path]:
            capture_calls.append(groups)
            return frozenset(all_paths)

        proof = replace(proof, debug_objects=cast(DebugObjectOwnership,
            SimpleNamespace(snapshot=None, capture_archives=capture)))
        groups = library_alias_groups(proof, self.census(), set(), [])
        good = next(path for path in anchors if path.suffix == ".rlib")
        self.assertEqual(capture_calls, [(frozenset({good}),)])
        self.assertEqual({path for group in groups for path, _ in group.files}, {good})

    def test_archives_only_requires_complete_authoritative_alias_group(self) -> None:
        archive = self.deps / "libarchive-1111111111111111.rlib"
        archive.write_bytes(b"!<arch>\narchive")
        alias = self.deps / "libarchive-alias-1111111111111111.rlib"
        os.link(archive, alias)
        fingerprint = self.owner / "lib-archive.json"
        one_anchor = DifferentFlagsOwnership(
            self.target, {archive: DifferentFlagsAnchor(fingerprint, "archive", "rlib")},
            frozenset(), lambda: None,
        )
        capture_calls: list[tuple[frozenset[Path], ...]] = []

        def capture(_files: object, _references: object, groups: tuple[frozenset[Path], ...], _needed: int) -> frozenset[Path]:
            capture_calls.append(groups)
            return frozenset({archive, alias})

        proof = replace(self.proof, different_flags=one_anchor, archives_only=True,
                        debug_objects=cast(DebugObjectOwnership,
                            SimpleNamespace(snapshot=None, capture_archives=capture)))
        self.assertFalse(library_alias_groups(proof, self.census(), set(), []))
        self.assertFalse(capture_calls)

        both_anchors = DifferentFlagsOwnership(
            self.target,
            {path: DifferentFlagsAnchor(fingerprint, "archive", "rlib") for path in (archive, alias)},
            frozenset(), lambda: None,
        )
        partial_proof = replace(proof, different_flags=both_anchors)
        partial = SimpleNamespace(snapshot=None, capture_archives=lambda *_args: frozenset({archive}))
        self.assertFalse(library_alias_groups(replace(partial_proof, debug_objects=cast(DebugObjectOwnership, partial)),
                                              self.census(), set(), []))

        complete = SimpleNamespace(snapshot=None, capture_archives=lambda *_args: frozenset({archive, alias}))
        admitted = library_alias_groups(replace(partial_proof, debug_objects=cast(DebugObjectOwnership, complete)),
                                        self.census(), set(), [])
        self.assertEqual({path for group in admitted for path, _ in group.files}, {archive, alias})

    def test_archives_only_uses_snapshot_union_and_suppresses_generic_cache(self) -> None:
        archive = self.deps / "libarchive-2222222222222222.rlib"
        archive.write_bytes(b"!<arch>\narchive")
        alias = self.deps / "libarchive-alias-2222222222222222.rlib"
        os.link(archive, alias)
        fingerprint = self.owner / "lib-archive.json"
        flags = DifferentFlagsOwnership(
            self.target,
            {path: DifferentFlagsAnchor(fingerprint, "archive", "rlib") for path in (archive, alias)},
            frozenset(), lambda: None,
        )

        class SnapshotCapture:
            snapshot: SimpleNamespace | None = None

            def capture_archives(self, _files: object, _references: object,
                                 groups: tuple[frozenset[Path], ...], _needed: int) -> frozenset[Path]:
                paths = frozenset(path for group in groups for path in group)
                self.snapshot = SimpleNamespace(
                    objects=(), indexes=(),
                    archives=tuple((path, file_stamp(path.lstat())) for path in sorted(paths)),
                    archive_groups=groups,
                )
                return paths

            def validate_selection(self, paths: frozenset[Path]) -> None:
                if paths != frozenset({archive, alias}):
                    raise RuntimeError("archive group is incomplete")

        consumer = SnapshotCapture()
        source = self.root / "src.rs"
        source.write_text("archive consumer fixture")
        pin = source_pin(source)
        verification = self.proof.verify
        cache = SelectedCacheOwnership(
            self.root, self.target, self.profile,
            (SelectedCacheOwner("library-", "library", "unit-package", pin, pin),), verification,
        )
        self.proof = replace(
            self.proof, different_flags=flags, archives_only=True,
            debug_objects=cast(DebugObjectOwnership, consumer), cache=cache,
        )
        self.assertIs(self.proof.verify, cache.verify)
        self.assertIs(self.proof.cache, cache)
        result = self.evict(True)
        self.assertNotIn("error", result)
        selected = {self.target / path for path in result["candidate_paths"]}
        self.assertEqual(selected, {archive, alias})
        self.assertNotIn(self.metadata, selected)
        self.assertNotIn(self.session / "dep-graph.bin", selected)
        self.assertIsNotNone(consumer.snapshot)
        assert consumer.snapshot is not None
        self.assertEqual(consumer.snapshot.objects, ())
        self.assertEqual({path for path, _ in consumer.snapshot.archives}, {archive, alias})

    def test_metadata_only_keeps_paired_different_flags_rmeta(self) -> None:
        crate = "oldflagsmetadata"
        digest = "2" * 16
        anchor = self.deps / f"lib{crate}-{digest}.rmeta"
        anchor.write_bytes(b"metadata output")
        session_owner = self.profile / "incremental" / f"{crate}-{'a' * 13}"
        session = session_owner / ("s-0000000002-0000002-" + "c" * 25)
        session.mkdir(parents=True)
        metadata = session / "metadata.rmeta"
        os.link(anchor, metadata)
        fingerprint = session_owner / f"lib-{crate}.json"
        flags = DifferentFlagsOwnership(
            self.target, {anchor: DifferentFlagsAnchor(fingerprint, crate, "rmeta")}, frozenset({metadata}),
            lambda: None,
        )
        proof = replace(
            self.proof, cargo_selected=self.proof.cargo_selected | {metadata},
            sweep_selected=self.proof.sweep_selected | {anchor}, different_flags=flags, metadata_only=True,
        )
        groups = library_alias_groups(proof, self.census(), set(), [])
        self.assertTrue(any({anchor, metadata}.issubset({path for path, _ in group.files}) for group in groups))
        self.assertTrue(all(path.suffix == ".rmeta" for group in groups for path, _ in group.files))
