from __future__ import annotations

import base64
import hashlib
import marshal
import os
import re
from pathlib import Path
from threading import Lock
from collections import OrderedDict
from html_evidence_git import records_map
from html_evidence_types import JsonObject, SourceRecords
from html_evidence_values import _object, _objects, _text, digest, require


_V3_LIVE_CACHE: OrderedDict[tuple[str, bytes], tuple[tuple[str, tuple[str, int]], ...]] = OrderedDict()
_V3_LIVE_CACHE_LOCK = Lock()
_V3_LIVE_CACHE_BYTES = 32 * 1024 * 1024


def _v3_live_key(root: Path, checkout: JsonObject) -> tuple[str, bytes] | None:
    if type(root) is not type(Path()) or type(checkout) is not dict:
        return None
    pending: list[object] = [checkout]
    seen: set[int] = set()
    while pending:
        value = pending.pop()
        if type(value) is dict:
            if id(value) in seen or any(type(key) is not str for key in value):
                return None
            seen.add(id(value))
            pending.extend(value.values())
        elif type(value) is list:
            if id(value) in seen:
                return None
            seen.add(id(value))
            pending.extend(value)
        elif type(value) not in (str, int, float, bool, type(None)):
            return None
    try:
        raw = marshal.dumps(checkout, 2)
    except (TypeError, ValueError, OverflowError, RecursionError):
        return None
    return (str(root), raw) if len(raw) <= _V3_LIVE_CACHE_BYTES else None


def _v3_live_programs(root: Path, checkout: JsonObject) -> SourceRecords:
    key = _v3_live_key(root, checkout)
    if key is None:
        return _v3_live_programs_uncached(root, checkout)
    with _V3_LIVE_CACHE_LOCK:
        cached = _V3_LIVE_CACHE.get(key)
        if cached is not None:
            _V3_LIVE_CACHE.move_to_end(key)
    if cached is not None:
        if _v3_live_key(root, checkout) == key:
            return dict(cached)
        return _v3_live_programs_uncached(root, checkout)
    result = _v3_live_programs_uncached(root, checkout)
    if _v3_live_key(root, checkout) != key:
        return result
    with _V3_LIVE_CACHE_LOCK:
        _V3_LIVE_CACHE[key] = tuple(result.items())
        _V3_LIVE_CACHE.move_to_end(key)
        while (len(_V3_LIVE_CACHE) > 8
               or sum(len(item[1]) for item in _V3_LIVE_CACHE) > _V3_LIVE_CACHE_BYTES):
            _V3_LIVE_CACHE.popitem(last=False)
    return dict(result)


def _v3_live_programs_uncached(root: Path, checkout: JsonObject) -> SourceRecords:
    require(set(checkout) == {"schema", "root", "head", "indexSha256", "statusBase64", "manifest"}
            and checkout.get("schema") == "krr-html-performance-live-source-observation-v1"
            and checkout.get("root") == str(root), "live checkout identity differs")
    require(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", _text(checkout.get("head"), "live HEAD"))
            is not None, "live checkout HEAD differs")
    digest(checkout.get("indexSha256"))
    status = checkout.get("statusBase64")
    require(isinstance(status, str), "live status must be a string")
    if not isinstance(status, str):
        raise ValueError("live status must be a string")
    try:
        status_bytes = base64.b64decode(status, validate=True)
        require(base64.b64encode(status_bytes).decode("ascii") == status,
                "live status encoding differs")
    except ValueError as error:
        raise ValueError("live status encoding differs") from error
    entries = status_bytes.split(b"\0")
    require(entries[-1] == b"", "live status terminator differs")
    index = 0
    while index < len(entries) - 1:
        entry = entries[index]
        require(len(entry) >= 4 and entry[2:3] == b" ", "live status entry differs")
        names = [entry[3:].decode("utf8")]
        if b"R" in entry[:2] or b"C" in entry[:2]:
            index += 1
            require(index < len(entries) - 1, "live status rename differs")
            names.append(entries[index].decode("utf8"))
        require(all(name != "Justfile" and not name.startswith("scripts/") for name in names),
                "live measurement program has uncommitted changes")
        index += 1
    manifest = _object(checkout.get("manifest"), "live source manifest")
    require(set(manifest) == {"schema", "digest", "files"}
            and manifest.get("schema") == "krr-native-build-source-manifest-v1",
            "live source manifest schema differs")
    rows = _objects(manifest.get("files"), "live source records")
    require(all(set(row) == {"path", "sha256", "size"} for row in rows),
            "live source record fields differ")
    records = records_map(rows)
    paths = list(records)
    require(paths == sorted(paths, key=lambda value: value.encode("utf8")),
            "live source record order differs")
    material = "".join(f"{path}\0{records[path][0]}\0{records[path][1]}\n" for path in paths)
    require(hashlib.sha256(material.encode("utf8")).hexdigest() == manifest.get("digest"),
            "live source manifest digest differs")
    live: SourceRecords = {}
    for name, item in records.items():
        path = Path(name)
        require(path.is_absolute() and os.path.normpath(name) == name and path.is_relative_to(root)
                and path != root, "live source record path differs")
        relative = path.relative_to(root).as_posix()
        if relative.startswith("scripts/") or relative == "Justfile":
            live[relative] = item
    require(bool(live), "live measurement program is empty")
    return live
