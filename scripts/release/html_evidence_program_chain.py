from __future__ import annotations

import re
import types
import weakref
from functools import lru_cache
from pathlib import Path
from collections.abc import Sequence
from html_evidence_authentication import _v3_authenticate_programs
from html_evidence_bundle import Bundle
from html_evidence_git import _git_output, git
from html_evidence_live_programs import _v3_live_programs
from html_evidence_program_types import _PROGRAM_CACHES, _ProgramCache, _ProgramEndpoints, _ProgramItems
from html_evidence_records import committed_records
from html_evidence_types import GitQuery, JsonObject, SourceRecords
from html_evidence_values import _object, _text, require


def _v3_program_cache(query: types.FunctionType) -> _ProgramCache:
    cached = _PROGRAM_CACHES.get(query)
    if cached is not None:
        return cached
    query_ref = weakref.ref(query)

    @lru_cache(maxsize=4)
    def authenticate(root_path: str, head: str, items: _ProgramItems,
                     endpoints: _ProgramEndpoints, memory_policy_version: str | None) -> _ProgramItems:
        callback = query_ref()
        if callback is None:
            raise ValueError("Git query transaction is unavailable")
        return _v3_authenticate_programs(Path(root_path), head, items, endpoints, git_query=callback,
            **({"memory_policy_version": memory_policy_version}
               if memory_policy_version is not None else {}))

    _PROGRAM_CACHES[query] = authenticate
    return authenticate


def _v3_program_source(root: Path, fixed: JsonObject, endpoints: Sequence[JsonObject], *,
                       git_query: GitQuery | None,
                       memory_policy_version: str | None = None) -> SourceRecords:
    program_source = _object(fixed.get("programSource"), "fixed epoch program source")
    programs = _v3_live_programs(root, program_source)
    head = _text(program_source.get("head"), "program source HEAD")
    items = tuple((name, checksum, size) for name, (checksum, size) in sorted(programs.items()))
    live_items: list[tuple[str, _ProgramItems]] = []
    for endpoint in endpoints:
        checkout = _object(endpoint.get("liveCheckout"), "live checkout")
        live = _v3_live_programs(root, checkout)
        live_head = _text(checkout.get("head"), "live program HEAD")
        live_items.append((live_head, tuple((name, checksum, size)
                                           for name, (checksum, size) in sorted(live.items()))))
    endpoint_items = tuple(live_items)
    if (isinstance(git_query, types.FunctionType) and root.is_absolute() and root.resolve() == root
            and re.fullmatch(r"[0-9a-f]{40}", head) is not None
            and all(re.fullmatch(r"[0-9a-f]{40}", live_head) is not None
                    for live_head, _ in endpoint_items)):
        checked = _v3_program_cache(git_query)(str(root), head, items, endpoint_items, memory_policy_version)
    else:
        checked = _v3_authenticate_programs(root, head, items, endpoint_items, git_query=git_query,
                                            **({"memory_policy_version": memory_policy_version}
                                               if memory_policy_version is not None else {}))
    return {name: (checksum, size) for name, checksum, size in checked}


def _host_load_source_records(bundle: Bundle, root: Path, expected: JsonObject,
                              measured_head: str, *, git_query: GitQuery | None,
                              memory_policy_version: str | None = None) -> SourceRecords:
    pair = _object(expected.get("sourcePair"), "host-load source pair")
    if pair.get("schema") != "krr-html-performance-source-epoch-v3":
        return committed_records(root, measured_head, git_query=git_query)
    fixed = bundle.json(pair["epochContextRef"])
    endpoints = [bundle.json(pair[key]) for key in ("beforeContextRef", "endContextRef")]
    return _v3_program_source(root, fixed, endpoints, git_query=git_query,
                              memory_policy_version=memory_policy_version)


def _require_reviewed_same_binary_program(root: Path, live_head: str, *,
                                          git_query: GitQuery | None) -> None:
    from html_performance_source_reuse import SAME_BINARY_REVIEWED_BASE, reviewed_same_binary_self

    require(git(root, "merge-base", SAME_BINARY_REVIEWED_BASE, live_head,
                git_query=git_query).strip() == SAME_BINARY_REVIEWED_BASE,
            "reviewed same-binary base is not an ancestor")
    source = _git_output(root, ("show", live_head + ":scripts/release/html_performance_source_reuse.py"),
                         git_query=git_query)
    require(isinstance(source, bytes) and reviewed_same_binary_self(source),
            "reviewed same-binary source differs")
