"""Immutable content-manifest helpers for the release target gate."""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path


def release_manifest_sha256(head_ref: str, release_base: str | None = None) -> str | None:
    import release_target_core as policy
    base = release_base or policy.REQUIRED_RELEASE_BASE
    changed_paths = subprocess.run(
        ["git", "diff", "--raw", "--abbrev=40", "-z", "--no-renames", base, head_ref],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    if changed_paths.returncode != 0:
        return None
    records = changed_paths.stdout.split(b"\0")
    if records[-1] or len(records) % 2 != 1:
        return None
    gate_paths = {path.encode("utf-8") for path in policy.RELEASE_GATE_PATHS}
    entries: list[tuple[bytes, bytes]] = []
    for offset, raw_record in enumerate(records[:-1:2]):
        path = records[2 * offset + 1]
        if not raw_record.startswith(b":") or not path:
            return None
        if path not in gate_paths:
            entries.append((path, raw_record))
    if not entries:
        return None
    manifest = hashlib.sha256()
    for path, raw_record in sorted(entries):
        manifest.update(raw_record)
        manifest.update(b"\0")
        manifest.update(path)
        manifest.update(b"\0")
    return manifest.hexdigest()


def release_tree_matches(
    head_ref: str,
    release_base: str | None = None,
    required_manifest_sha256: str | None = None,
) -> bool:
    import release_target_core as policy
    return release_manifest_sha256(head_ref, release_base) == (
        required_manifest_sha256 or policy.REQUIRED_RELEASE_MANIFEST_SHA256
    )


def rewrite_required_release_manifest(source: str, manifest_sha256: str, snapshot: str) -> str:
    import release_target_core as policy
    if not re.fullmatch(r"[0-9a-f]{64}", manifest_sha256):
        raise ValueError("release manifest digest must be 64 lowercase hexadecimal characters")
    updated, replacements = policy.REQUIRED_RELEASE_MANIFEST_PATTERN.subn(
        f'REQUIRED_RELEASE_MANIFEST_SHA256 = "{manifest_sha256}"', source
    )
    if replacements != 1:
        raise ValueError("expected exactly one required release manifest declaration")
    if not re.fullmatch(r"[0-9a-f]{40}", snapshot):
        raise ValueError("release validation snapshot must be a full lowercase commit ID")
    updated, replacements = policy.RELEASE_VALIDATION_SNAPSHOT_PATTERN.subn(
        f'RELEASE_VALIDATION_SNAPSHOT = "{snapshot}"', updated
    )
    if replacements != 1:
        raise ValueError("expected exactly one release validation snapshot declaration")
    return updated


def update_required_release_manifest(snapshot: str) -> str:
    manifest_sha256 = release_manifest_sha256(snapshot)
    if manifest_sha256 is None:
        raise ValueError(f"could not calculate release manifest for {snapshot!r}")
    script = Path(__file__).resolve().with_name("release_target_core.py")
    source = script.read_text(encoding="utf-8")
    updated = rewrite_required_release_manifest(source, manifest_sha256, snapshot)
    if updated != source:
        script.write_text(updated, encoding="utf-8")
    return manifest_sha256
