from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path

from integrated_harness import HARNESS, has_html_owner

from freshness_policy import (
    UTF8_ITER_RETENTION_CHANGES,
    SINGLE_PACKAGE_RETENTION_CHANGES,
    LOCK_CHANGE_RE,
    LOCKING_RE,
)
from freshness_history import (
    _is_verified_frozen_rust_resolution,
)


def rust_lock_is_latest_compatible(root: Path) -> bool:
    """Use Cargo's resolver, with exact immutable-parent retentions.

    Registry ``newest_version`` can be a prerelease or a major version outside
    the workspace's semver requirements.  Cargo is the authority for the
    highest compatible resolution, including transitive dependencies. The
    Pinned harness dependency transitions are accepted only as known diffs.
    """
    if _is_verified_frozen_rust_resolution(root):
        print("Verified Rust dependencies retained for the frozen release candidate.")
        return True
    changes = _pending_updates(root / "Cargo.toml")
    if changes is None:
        return False
    try:
        integrated = has_html_owner(root)
    except tomllib.TOMLDecodeError:
        return False
    if integrated:
        return not changes and _pending_updates(root / HARNESS) == set()
    return _legacy_resolution(root, changes)


def _pending_updates(manifest: Path) -> set[tuple[str, str, str, str | None]] | None:
    completed = subprocess.run(
        # リリース workflow は CARGO_TERM_COLOR=always を設定するため、Locking 件数を
        # 安定して判定できるよう Cargo 出力を明示的に無色化する。
        ["cargo", "update", "--dry-run", "--color=never", "--manifest-path", str(manifest)],
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if completed.returncode != 0:
        raise ValueError(f"cargo update dry-run failed: {completed.stderr.strip()}")
    output = f"{completed.stdout}\n{completed.stderr}"
    # WHY: Cargoの要約文言変更に依存せず、件数と実際の変更packageを照合する。
    return _cargo_lock_changes(output)


def _legacy_resolution(root: Path, changes: set[tuple[str, str, str, str | None]] | None) -> bool:
    # 比較元の固定版を実際に使っている場合に限り、公開済みの次版との差を認める。
    held = ("Updating", "smallvec", "1.16.4", "1.16.7")
    if changes and held in changes:
        from freshness_holds import verify_current_utf8_iter_retention

        try:
            verify_current_utf8_iter_retention(root)
        except (OSError, ValueError):
            return False
        changes.remove(held)
    return changes is not None and changes - SINGLE_PACKAGE_RETENTION_CHANGES in (
        set(), UTF8_ITER_RETENTION_CHANGES,
    )


def _cargo_lock_changes(output: str) -> set[tuple[str, str, str, str | None]] | None:
    match = LOCKING_RE.search(output)
    changes: set[tuple[str, str, str, str | None]] = set()
    for line in output.splitlines():
        if line.strip() == "Updating crates.io index":
            continue
        change = LOCK_CHANGE_RE.match(line)
        if change is not None:
            action, package, current, target = change.groups()
            changes.add((action, package, current, target))
        elif re.match(r"^\s+(Adding|Updating|Removing|Downgrading)\b", line):
            return None
    if match is None:
        return changes if not changes else None
    if int(match.group(1)) != len(changes):
        return None
    return changes
