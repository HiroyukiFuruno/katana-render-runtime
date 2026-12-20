"""物理ファイルとディレクトリの一覧、設定の不在を確認する。"""
from __future__ import annotations

import hashlib
import json
import os
import stat
from collections.abc import Mapping
from pathlib import Path

import html_performance_inventory as physical_inventory

# MOON_COLORはCLI出力の色だけを制御し、task inputを変えない。
ORCHESTRATION_METADATA = frozenset((
    "MOON_CACHE_DIR", "MOON_COLOR", "MOON_PROJECT_ID", "MOON_PROJECT_ROOT", "MOON_PROJECT_SOURCE",
    "MOON_PROJECT_SNAPSHOT", "MOON_TARGET", "MOON_TASK_ID", "MOON_TASK_HASH",
    "MOON_TASK_RETRY_ATTEMPT", "MOON_TASK_RETRY_TOTAL",
    "MOON_WORKSPACE_ROOT", "MOON_WORKING_DIR", "MOON_CACHE",
    "MOON_CACHE_CAS_VERIFY_INTEGRITY", "MOON_EXPERIMENT_CAS_OUTPUTS_CACHE",
    "CARGO_CAPACITY_PROTECTED_REFS", "KRR_RUNTIME_CAS_OPERATION",
    # 検証ランチャーの一時出力先の所有管理に使う実行単位の識別子。
    "WORKSPACE_RUST_CLEANUP_SCOPE",
))
OVERRIDES = ("NODE_OPTIONS", "NODE_PATH", "BUN_OPTIONS", "BUN_ENV", "BASH_ENV", "ENV")


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _config_absence(root: Path, user_home: Path, environment: Mapping[str, str]) -> list[str]:
    candidates = {parent / "bunfig.toml" for parent in (root, *root.parents)}
    xdg = environment.get("XDG_CONFIG_HOME")
    if xdg and not Path(xdg).is_absolute():
        raise ValueError("xdg_config_home_not_absolute")
    candidates.add((Path(xdg) if xdg else user_home) / ".bunfig.toml")
    candidates.update(root / name for name in (
        ".env", ".env.local", ".env.test", ".env.test.local",
        ".env.development", ".env.development.local", ".env.production", ".env.production.local",
    ))
    for path in candidates:
        if os.path.lexists(path):
            raise ValueError("configuration_or_preload_not_admitted")
    return sorted(str(path) for path in candidates)


def _checked_inventory(directory: Path, allowed_root: Path) -> dict[str, object]:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("package_directory_not_regular")
    canonical = directory.resolve(strict=True)
    if not canonical.is_relative_to(allowed_root) or canonical != directory:
        raise ValueError("package_directory_outside_root")
    directories_before = _directory_stamps(directory)
    before = physical_inventory.inventory(directory)
    rows = before.get("files")
    if not isinstance(rows, list) or not rows:
        raise ValueError("package_inventory_empty")
    if any(not isinstance(row, dict) or "link" in row for row in rows):
        raise ValueError("package_symlink_not_admitted")
    if physical_inventory.inventory(directory) != before or _directory_stamps(directory) != directories_before:
        raise ValueError("package_inventory_changed")
    return {"files": before, "directories": directories_before}


def _directory_stamps(root: Path) -> list[tuple[str, tuple[int, int, int, int, int, int]]]:
    records: list[tuple[str, tuple[int, int, int, int, int, int]]] = []
    def reject_walk_error(error: OSError) -> None:
        raise error

    for directory, names, _ in os.walk(root, followlinks=False, onerror=reject_walk_error):
        path = Path(directory)
        if any((path / name).is_symlink() for name in names):
            raise ValueError("package_symlink_not_admitted")
        stamp = physical_inventory._stamp(path)
        if not stat.S_ISDIR(stamp[2]):
            raise ValueError("package_directory_not_regular")
        records.append((str(path.relative_to(root)), stamp))
    return sorted(records)


def _regular_record(root: Path, relative: str) -> dict[str, object]:
    path = root / relative
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or path.resolve(strict=True) != path:
        raise ValueError("source_file_not_regular")
    row = physical_inventory._file_row(path, root)
    return row


def _adapter_inventory(repo: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for relative, pattern in (("scripts/release", "*.py"), ("scripts/mermaid", "*.ts")):
        directory = repo / relative
        names = sorted(path.name for path in directory.glob(pattern))
        if not names:
            raise ValueError("adapter_inventory_empty")
        rows.extend(_regular_record(repo, f"{relative}/{name}") for name in names)
        if names != sorted(path.name for path in directory.glob(pattern)):
            raise ValueError("adapter_inventory_changed")
    return rows
