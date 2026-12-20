from __future__ import annotations

import hashlib
import os
import re
import types
import weakref
from pathlib import Path
from collections import OrderedDict
from collections.abc import Callable
import html_performance_reference as reference_domain
from html_performance_harness_dependency_closure import verify_harness_closure
from html_evidence_git import _git_output, git, records_map
from html_evidence_policy import HARNESS_ROOT
from html_evidence_types import GitQuery, JsonObject, SourceRecords
from html_evidence_values import _array, _text, require


def _committed_blob_records(payload: bytes, oids: tuple[str, ...]) -> tuple[tuple[str, int], ...]:
    result: list[tuple[str, int]] = []
    offset = 0
    for oid in oids:
        header_end = payload.index(b"\n", offset)
        actual_oid, kind, size = payload[offset:header_end].decode().split()
        require(actual_oid == oid and kind == "blob", "committed blob query differs")
        start, length = header_end + 1, int(size)
        data = payload[start:start + length]
        require(len(data) == length and payload[start + length:start + length + 1] == b"\n", "truncated committed blob")
        result.append((hashlib.sha256(data).hexdigest(), length))
        offset = start + length + 1
    require(offset == len(payload), "extra committed blob data")
    return tuple(result)


_ParsedBatch = Callable[[str, tuple[str, ...]], tuple[tuple[str, int], ...]]
_PARSED_BATCHES: weakref.WeakKeyDictionary[types.FunctionType, _ParsedBatch] = weakref.WeakKeyDictionary()
_PARSED_BATCH_FACT_LIMIT = 32768


def _parsed_batch_cache(query: types.FunctionType) -> _ParsedBatch:
    cached = _PARSED_BATCHES.get(query)
    if cached is not None:
        return cached
    query_ref = weakref.ref(query)
    facts: OrderedDict[tuple[str, str], tuple[str, int]] = OrderedDict()

    def parsed(root_path: str, oids: tuple[str, ...]) -> tuple[tuple[str, int], ...]:
        callback = query_ref()
        if callback is None:
            raise ValueError("Git query transaction is unavailable")
        resolved: dict[str, tuple[str, int]] = {}
        missing: list[str] = []
        for oid in oids:
            key = (root_path, oid)
            if key in facts:
                resolved[oid] = facts[key]
            elif oid not in resolved:
                missing.append(oid)
                resolved[oid] = ("", 0)
        if missing:
            selected = tuple(missing)
            payload = _git_output(Path(root_path), ("cat-file", "--batch"), git_query=callback,
                                  input_bytes="".join(oid + "\n" for oid in selected).encode())
            if not isinstance(payload, bytes):
                raise ValueError("Git blob query returned text output")
            checked = _committed_blob_records(payload, selected)
            resolved.update(zip(selected, checked, strict=True))
        for oid in oids:
            key = (root_path, oid)
            facts[key] = resolved[oid]
            facts.move_to_end(key)
            if len(facts) > _PARSED_BATCH_FACT_LIMIT:
                facts.popitem(last=False)
        return tuple(resolved[oid] for oid in oids)

    _PARSED_BATCHES[query] = parsed
    return parsed


def committed_records(root: Path, ref: str = "HEAD", *, git_query: GitQuery | None = None) -> SourceRecords:
    tree = _git_output(root, ("ls-tree", "-r", "-z", ref), git_query=git_query)
    if not isinstance(tree, bytes):
        raise ValueError("Git tree query returned text output")
    rows = []
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, kind, oid = metadata.decode().split()
        require(kind == "blob" and mode in ("100644", "100755"), "unsupported committed source type")
        rows.append((os.fsdecode(raw_path), oid))
    oids = tuple(oid for _, oid in rows)
    if (isinstance(git_query, types.FunctionType) and root.is_absolute() and root.resolve() == root and oids
            and all(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", oid) for oid in oids)):
        records = _parsed_batch_cache(git_query)(str(root), oids)
    else:
        payload = _git_output(root, ("cat-file", "--batch"), git_query=git_query,
                              input_bytes="".join(oid + "\n" for oid in oids).encode())
        if not isinstance(payload, bytes):
            raise ValueError("Git blob query returned text output")
        records = _committed_blob_records(payload, oids)
    return {name: record for (name, _), record in zip(rows, records, strict=True)}


def _historical_reference_source(root: Path, before: JsonObject, selection: object, *,
                                 git_query: GitQuery | None) -> SourceRecords:
    if not isinstance(selection, reference_domain.ActiveReference):
        raise ValueError("unapproved historical reference")
    head = selection.source_head
    require(before.get("schema") == "krr-native-build-source-inventory-v1"
            and before.get("sourceManifestSchema") == "krr-native-build-source-manifest-v1"
            and before.get("head") == head, "reference source identity differs")
    require(git(root, "rev-parse", "--verify", head + "^{commit}", git_query=git_query).strip() == head,
            "reference source commit is unavailable")
    origin = Path(_text(before.get("root"), "reference source root"))
    require(origin.is_absolute(), "absolute reference source root required")
    tracked = [str(Path(_text(name, "reference tracked path")).relative_to(origin))
               for name in _array(before.get("trackedPaths"), "reference tracked paths")]
    saved = {str(Path(name).relative_to(origin)): value
             for name, value in records_map(before.get("files")).items()}
    committed = committed_records(root, head, git_query=git_query)
    require(len(tracked) == len(set(tracked)) and set(tracked) == set(committed)
            and before.get("untrackedPaths") == [] and before.get("missingTrackedPaths") == []
            and saved == committed, "reference committed source differs")
    current = committed_records(root, git_query=git_query)
    lock_path = HARNESS_ROOT + "Cargo.lock"
    from html_performance_harness_equivalence import verify_harness_sources
    def read_harness_blob(revision: str, path: str) -> bytes:
        value = _git_output(root, ("show", revision + ":" + path), git_query=git_query)
        if not isinstance(value, bytes):
            raise ValueError("harness Git blob is not binary")
        return value
    verify_harness_sources(committed, current, head, read_harness_blob)
    old_lock = git(root, "show", head + ":" + lock_path, git_query=git_query).encode("utf8")
    verify_harness_closure(old_lock, (root / lock_path).read_bytes(),
                           selection.build_pins["lockSha256"])
    return saved
