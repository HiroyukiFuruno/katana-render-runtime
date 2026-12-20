"""Cargoが選ぶ再生成cacheの、物理aliasへ限定した所有根拠。"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
import os
import re
from pathlib import Path

from cargo_capacity_guard_different_flags_ownership import DifferentFlagsOwnership, different_flags_groups
from cargo_capacity_guard_debug_object_ownership import DebugObjectOwnership
from cargo_capacity_guard_selected_cache_ownership import SelectedCacheOwnership
import cargo_capacity_guard_library_alias_classifier as _classifier
import cargo_capacity_guard_library_alias_compact as _compact
import cargo_capacity_guard_library_alias_ownership_factory as _factory


@dataclass(frozen=True)
class LibraryAliasOwnership:
    root: Path
    target: Path
    cargo_selected: frozenset[Path]
    sweep_selected: frozenset[Path]
    verify: Callable[[], None]
    cache: SelectedCacheOwnership | None = None
    different_flags: DifferentFlagsOwnership | None = None
    debug_objects: DebugObjectOwnership | None = None
    metadata_only: bool = False
    archives_only: bool = False


@dataclass(frozen=True)
class LibraryAliasGroup:
    files: tuple[tuple[Path, os.stat_result], ...]
    sessions: tuple[Path, ...]


def _combined_verification(cache: SelectedCacheOwnership, alias_verify: Callable[[], None]) -> Callable[[], None]:
    original_cache_check = cache.verify
    def combined() -> None:
        original_cache_check()
        alias_verify()
    return combined


classifier_paths = _classifier.classifier_paths
checked_sweep_paths = _classifier.checked_sweep_paths
_checked_sweep_paths = checked_sweep_paths
_macho_noso_file_rows = _compact._macho_noso_file_rows
_macho_noso_input_row = _compact._macho_noso_input_row
_macho_noso_names = _compact._macho_noso_names
_macho_noso_records = _compact._macho_noso_records
bind_compact_noso_verification = _compact.bind_compact_noso_verification
make_compact_noso_query = _compact.make_compact_noso_query
_bind_compact_noso_verification = bind_compact_noso_verification
_make_compact_noso_query = make_compact_noso_query
create_library_alias_ownership = _factory.create_library_alias_ownership


def library_alias_groups(
    proof: LibraryAliasOwnership, files: Sequence[tuple[Path, os.stat_result]],
    protected: set[tuple[int, int]], references: Sequence[Path],
    *, needed_bytes: int = 0,
) -> tuple[LibraryAliasGroup, ...]:
    from cargo_capacity_guard_lock import _rust_session_parts

    proof.verify()
    aliases: defaultdict[tuple[int, int], list[tuple[Path, os.stat_result]]] = defaultdict(list)
    for path, value in files:
        aliases[value.st_dev, value.st_ino].append((path, value))
    groups = []
    profile = proof.target / "debug"
    for key, rows in aliases.items():
        if (key in protected or len(rows) != rows[0][1].st_nlink
                or not any(path in proof.cargo_selected for path, _ in rows)):
            continue
        sessions: set[Path] = set()
        roles: set[str] = set()
        anchors: set[Path] = set()
        valid = True
        for path, value in rows:
            parts = path.relative_to(proof.target).parts
            if (getattr(value, "st_flags", 0) != 0
                    or any(path == ref or path.is_relative_to(ref) for ref in references)):
                valid = False
                break
            if len(parts) == 5 and parts[:2] == ("debug", "incremental"):
                if (path not in proof.cargo_selected or _rust_session_parts(parts[3]) is None
                        or parts[3].endswith("-working")):
                    valid = False
                    break
                if path.name == "metadata.rmeta":
                    roles.add("metadata")
                elif path.suffix == ".o":
                    roles.add("object")
                else:
                    valid = False
                    break
                sessions.add(path.parent)
            elif len(parts) == 3 and path.parent == profile / "deps" and path in proof.sweep_selected:
                anchors.add(path)
                if re.fullmatch(r"lib[A-Za-z0-9_]+-[a-f0-9]{16}\.rmeta", path.name):
                    roles.add("metadata")
                elif re.fullmatch(r"[A-Za-z0-9_]+-[a-f0-9]{16}\.[A-Za-z0-9_.]+\.rcgu\.o", path.name):
                    roles.add("object")
                else:
                    valid = False
                    break
            else:
                valid = False
                break
        if valid and sessions and anchors and len(roles) == 1:
            groups.append(LibraryAliasGroup(tuple(rows), tuple(sorted(sessions))))
    proof.verify()
    if proof.different_flags is not None:
        owned_inodes = {(row[1].st_dev, row[1].st_ino) for group in groups for row in group.files}
        for flag_rows, flag_sessions in different_flags_groups(proof.different_flags, files, protected, references):
            if (flag_rows[0][1].st_dev, flag_rows[0][1].st_ino) not in owned_inodes:
                groups.append(LibraryAliasGroup(flag_rows, flag_sessions))
    if proof.metadata_only:
        return tuple(group for group in groups if all(path.suffix == ".rmeta" for path, _ in group.files))
    if proof.archives_only:
        if proof.debug_objects is None or proof.different_flags is None:
            return ()
        archive_groups = tuple(
            group for group in groups
            if group.files
            and all(
                path.suffix == ".rlib"
                and proof.different_flags.anchors.get(path) is not None
                and proof.different_flags.anchors[path].role == "rlib"
                for path, _ in group.files
            )
        )
        if not archive_groups:
            return ()
        archive_consumer_groups = tuple(frozenset(path for path, _ in group.files) for group in archive_groups)
        eligible = proof.debug_objects.capture_archives(files, references, archive_consumer_groups, needed_bytes)
        return tuple(group for group in archive_groups
                     if all(path in eligible for path, _ in group.files))
    if proof.debug_objects is not None:
        object_groups = [group for group in groups if any(path.suffix == ".o" for path, _ in group.files)]
        if proof.different_flags is not None:
            object_proof = replace(proof.different_flags, anchors=proof.different_flags.standalone_objects)
            known_inodes = {(group.files[0][1].st_dev, group.files[0][1].st_ino) for group in object_groups}
            object_groups.extend(LibraryAliasGroup(rows, sessions)
                for rows, sessions in different_flags_groups(object_proof, files, protected, references)
                if (rows[0][1].st_dev, rows[0][1].st_ino) not in known_inodes)
        candidates = frozenset(path for group in object_groups for path, _ in group.files)
        index_names = {"dep-graph.bin", "query-cache.bin"}
        indexes_by_session: defaultdict[Path, set[Path]] = defaultdict(set)
        for path, _ in files:
            if path.name in index_names:
                indexes_by_session[path.parent].add(path)
        consumer_groups = tuple((frozenset(path for path, _ in group.files),
            frozenset(path for session in group.sessions for path in indexes_by_session[session]))
            for group in object_groups)
        eligible = proof.debug_objects.capture(files, references, candidates, needed_bytes, consumer_groups)
        if eligible:
            return tuple(group for group in object_groups if all(path in eligible for path, _ in group.files))
    return tuple(group for group in groups
                 if not any(path.suffix == ".o" for path, _ in group.files))
