from __future__ import annotations

import subprocess
from pathlib import Path
from html_evidence_git import _git_output
from html_evidence_program_types import _ProgramEndpoints, _ProgramItems, _matches_ancestor
from html_evidence_records import committed_records
from html_evidence_types import GitQuery
from html_evidence_values import require


def _v3_authenticate_programs(root: Path, head: str, items: _ProgramItems,
                              endpoints: _ProgramEndpoints, *, git_query: GitQuery | None,
                              memory_policy_version: str | None = None) -> _ProgramItems:
    from html_performance_memory_policy import (
        NO_SCROLL_TIMING_POLICY_VERSIONS, POLICY_VERSION, PREVIOUS_POLICY_VERSION,
    )
    from html_performance_source_reuse import (
        RELEASE_ONLY_PROGRAMS, VALIDATION_COHORT_ADDITIONS, VALIDATION_COHORT_CHANGES,
        _modes, cache_only_collector_change,
        equivalent_program_records, known_auth_program_change, validation_cohort_change,
        v3_reassessment_program_change, v4_reassessment_program_change,
    )

    v4_or_later = (POLICY_VERSION, *NO_SCROLL_TIMING_POLICY_VERSIONS)
    v3_or_later = (PREVIOUS_POLICY_VERSION, *v4_or_later)
    programs = {name: (checksum, size) for name, checksum, size in items}
    committed = committed_records(root, head, git_query=git_query)
    selected = {path: value for path, value in committed.items()
                if path.startswith("scripts/") or path == "Justfile"}
    require(programs == selected, "fixed epoch program source differs from Git")
    tree = _git_output(root, ("ls-tree", "-r", "-z", head), git_query=git_query)
    if not isinstance(tree, bytes):
        raise ValueError("fixed epoch program tree differs")
    modes = _modes(tree)
    # WHY: 固定 epoch から既存認証を維持し、今回の移行だけ別に固定する。
    from html_performance_source_reuse import (
        SAME_BINARY_REVIEWED_ADDITIONS, SAME_BINARY_REVIEWED_BASE,
        ZERO_SCROLL_MEASURED_HEAD, is_zero_scroll_transition_program, _zero_scroll_policy_changes,
        reviewed_same_binary_migration, reviewed_same_binary_self,
    )
    pending = []
    self_path = "scripts/release/html_performance_source_reuse.py"
    for live_head, live_items in endpoints:
        if live_head == head or self_path not in {name for name, _, _ in live_items}:
            pending.append((live_head, live_items))
            continue
        live_data = _git_output(root, ("show", live_head + ":" + self_path), git_query=git_query)
        if (isinstance(live_data, bytes) and is_zero_scroll_transition_program(live_data)
                and _matches_ancestor(root, ZERO_SCROLL_MEASURED_HEAD, live_head, git_query=git_query)):
            old_records = committed_records(root, ZERO_SCROLL_MEASURED_HEAD, git_query=git_query)
            live_records = committed_records(root, live_head, git_query=git_query)
            old_tree = _git_output(root, ("ls-tree", "-r", "-z", ZERO_SCROLL_MEASURED_HEAD), git_query=git_query)
            new_tree = _git_output(root, ("ls-tree", "-r", "-z", live_head), git_query=git_query)
            if (isinstance(old_tree, bytes) and isinstance(new_tree, bytes)
                    and _zero_scroll_policy_changes(ZERO_SCROLL_MEASURED_HEAD, live_records, old_records,
                                                    _modes(old_tree), _modes(new_tree))):
                require(live_items == tuple((name, *value) for name, value in sorted(live_records.items())
                                            if name.startswith("scripts/") or name == "Justfile"),
                        "reassessment program evidence differs from Git")
                prior_items = tuple((name, *value) for name, value in sorted(old_records.items())
                                    if name.startswith("scripts/") or name == "Justfile")
                _v3_authenticate_programs(root, head, items, ((ZERO_SCROLL_MEASURED_HEAD, prior_items),),
                                          git_query=git_query, memory_policy_version=memory_policy_version)
                continue
        try:
            base_data = _git_output(root, ("show", SAME_BINARY_REVIEWED_BASE + ":" + self_path),
                                    git_query=git_query)
        except subprocess.CalledProcessError:
            base_data = None
        if (base_data is None or base_data == live_data
                or not _matches_ancestor(root, SAME_BINARY_REVIEWED_BASE, live_head, git_query=git_query)):
            pending.append((live_head, live_items))
            continue
        require(isinstance(base_data, bytes) and isinstance(live_data, bytes)
                and reviewed_same_binary_self(live_data, allow_historical=True)
                and reviewed_same_binary_migration(self_path, base_data, live_data,
                                                    old_mode="100644", new_mode="100644"),
                "reviewed source migration differs")
        base_records = committed_records(root, SAME_BINARY_REVIEWED_BASE, git_query=git_query)
        base_programs = {path: value for path, value in base_records.items()
                         if path.startswith("scripts/") or path == "Justfile"}
        live_programs = {name: (checksum, size) for name, checksum, size in live_items}
        actual_live = committed_records(root, live_head, git_query=git_query)
        additions = set(live_programs) - set(base_programs)
        require(live_programs == {path: value for path, value in actual_live.items()
                                  if path.startswith("scripts/") or path == "Justfile"}
                and not (set(base_programs) - set(live_programs))
                and (not additions or additions == set(SAME_BINARY_REVIEWED_ADDITIONS)),
                "reviewed program membership differs")
        base_tree = _git_output(root, ("ls-tree", "-r", "-z", SAME_BINARY_REVIEWED_BASE),
                                git_query=git_query)
        live_tree = _git_output(root, ("ls-tree", "-r", "-z", live_head), git_query=git_query)
        require(isinstance(base_tree, bytes) and isinstance(live_tree, bytes),
                "reviewed program tree differs")
        if not isinstance(base_tree, bytes) or not isinstance(live_tree, bytes):
            raise ValueError("reviewed program tree differs")
        base_modes, live_modes = _modes(base_tree), _modes(live_tree)
        require(all(live_programs[path] == SAME_BINARY_REVIEWED_ADDITIONS[path]
                    and live_modes.get(path) == "100644" for path in additions),
                "reviewed program addition differs")
        for path in base_programs:
            require(base_modes.get(path) == live_modes.get(path), "reviewed program mode differs")
            if base_programs[path] == live_programs[path]:
                continue
            old_blob = _git_output(root, ("show", SAME_BINARY_REVIEWED_BASE + ":" + path),
                                   git_query=git_query)
            new_blob = _git_output(root, ("show", live_head + ":" + path), git_query=git_query)
            require(isinstance(old_blob, bytes) and isinstance(new_blob, bytes)
                    and reviewed_same_binary_migration(path, old_blob, new_blob,
                                                       old_mode=base_modes.get(path),
                                                       new_mode=live_modes.get(path)),
                    "unreviewed program migration")
        base_items = tuple((name, checksum, size) for name, (checksum, size) in sorted(base_programs.items()))
        _v3_authenticate_programs(root, head, items, ((SAME_BINARY_REVIEWED_BASE, base_items),),
                                  git_query=git_query, memory_policy_version=memory_policy_version)
    for live_head, live_items in pending:
        live_programs = {name: (checksum, size) for name, checksum, size in live_items}
        live_committed = committed_records(root, live_head, git_query=git_query)
        live_selected = {path: value for path, value in live_committed.items()
                         if path.startswith("scripts/") or path == "Justfile"}
        require(live_programs == live_selected, "live program source differs from Git")
        live_tree = _git_output(root, ("ls-tree", "-r", "-z", live_head), git_query=git_query)
        if not isinstance(live_tree, bytes):
            raise ValueError("live program tree differs")
        live_modes = _modes(live_tree)
        additions = set(live_programs) - set(programs)
        require(not (set(programs) - set(live_programs))
                and (not additions or additions == set(VALIDATION_COHORT_ADDITIONS))
                and all(validation_cohort_change(path, None, live_programs[path], None,
                                                 live_modes.get(path)) for path in additions),
                "live measurement program membership differs")
        if additions:
            cohort = set(VALIDATION_COHORT_CHANGES) | {
                "scripts/release/html_performance_source_reuse.py",
            }
            require(all(path in programs and path in live_programs
                        and validation_cohort_change(path, programs[path], live_programs[path],
                                                     modes.get(path), live_modes.get(path))
                        for path in cohort), "live validation cohort differs")
        comparable = {path: live_programs[path] for path in programs}
        for path in programs:
            if path in RELEASE_ONLY_PROGRAMS or programs[path] == live_programs[path]:
                continue
            if validation_cohort_change(path, programs[path], live_programs[path],
                                        modes.get(path), live_modes.get(path)):
                comparable[path] = programs[path]
                continue
            old_blob = _git_output(root, ("show", head + ":" + path), git_query=git_query)
            new_blob = _git_output(root, ("show", live_head + ":" + path), git_query=git_query)
            require(isinstance(old_blob, bytes) and isinstance(new_blob, bytes)
                    and (path == "scripts/release/produce_html_performance_evidence.py"
                         and cache_only_collector_change(old_blob, new_blob)
                         or (memory_policy_version not in v3_or_later
                             and known_auth_program_change(path, old_blob, new_blob))
                         or memory_policy_version in v3_or_later
                         and (v3_reassessment_program_change(
                             path, old_blob, new_blob, old_mode=modes.get(path),
                             new_mode=live_modes.get(path))
                              or memory_policy_version in v4_or_later
                              and v4_reassessment_program_change(
                                  path, old_blob, new_blob, old_mode=modes.get(path),
                                  new_mode=live_modes.get(path)))),
                    "live measurement program differs from fixed epoch")
            comparable[path] = programs[path]
        require(equivalent_program_records(comparable, programs),
                "live measurement program differs from fixed epoch")
        require(all(modes.get(path) == live_modes.get(path) for path in programs),
                "live measurement program mode differs")
    return tuple((name, checksum, size) for name, (checksum, size) in sorted(programs.items()))
