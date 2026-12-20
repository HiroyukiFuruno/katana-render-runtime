"""品質検査に使用するPython、Ruff、Git、外部パッケージの入力を照合する。"""
from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Mapping
from pathlib import Path

import html_performance_inventory as physical_inventory
from runtime_script_fingerprint_files import (
    ORCHESTRATION_METADATA, OVERRIDES, _checked_inventory, _config_absence, _digest,
)
from runtime_script_fingerprint_git import _quality_git


def _quality_ruff_absence(repo: Path, home: Path, environment: Mapping[str, str]) -> list[str]:
    temporary = {Path(tempfile.gettempdir()).resolve(strict=True)}
    for name in ("TMPDIR", "TMP", "TEMP"):
        value = environment.get(name)
        if value:
            if not Path(value).is_absolute():
                raise ValueError("quality_temp_path_not_absolute")
            temporary.add(Path(value).resolve(strict=True))
    directories = {repo.parent, *repo.parents}
    for parent in temporary:
        directories.update((parent, *parent.parents))
    xdg = environment.get("XDG_CONFIG_HOME")
    if xdg and not Path(xdg).is_absolute():
        raise ValueError("quality_xdg_path_not_absolute")
    directories.add((Path(xdg) if xdg else home / ".config") / "ruff")
    candidates = sorted(str(directory / name) for directory in directories
                        for name in ("ruff.toml", ".ruff.toml", "pyproject.toml"))
    if any(os.path.lexists(path) for path in candidates):
        raise ValueError("quality_external_ruff_config_not_admitted")
    return candidates


def _quality_python(environment: Mapping[str, str]) -> str:
    executable = shutil.which("python3", path=environment.get("PATH", ""))
    if executable is None:
        raise ValueError("quality_python_unavailable")
    python = Path(executable).resolve(strict=True)
    return _digest(physical_inventory._file_row(python, python.parent))


def _quality_packages(repo: Path) -> str:
    modules = (repo / "node_modules").resolve(strict=True)
    if modules != repo / "node_modules" or not modules.is_dir():
        raise ValueError("quality_modules_not_canonical")
    packages = [modules / "@swc/core", modules / "@swc/types", modules / "@swc/counter",
                modules / "typescript", modules / "zod"]
    for parent, prefix in ((modules / "@swc", "core-"), (modules / "@typescript", "typescript-")):
        found = sorted(path for path in parent.iterdir() if path.name.startswith(prefix))
        if not found:
            raise ValueError("quality_native_package_missing")
        packages.extend(found)
    return _digest([_checked_inventory(package, modules) for package in packages])


def collect_quality_inputs(repo: Path, environment: Mapping[str, str]) -> str:
    """2件の品質契約に必要な外部入力を固定digestとして取得する。"""
    home = Path(environment.get("HOME", ""))
    if not home.is_absolute() or home.resolve(strict=True) != home:
        raise ValueError("quality_home_not_canonical")
    if any(environment.get(name) for name in OVERRIDES):
        raise ValueError("quality_unsupported_override")
    if any(value and (name.startswith("LD_") or name.startswith("DYLD_"))
           for name, value in environment.items()):
        raise ValueError("quality_unsupported_loader")
    absence = _config_absence(repo, home, environment)
    ruff_absence = _quality_ruff_absence(repo, home, environment)
    git = _quality_git(repo, environment)
    python = _quality_python(environment)
    packages = _quality_packages(repo)
    if (absence != _config_absence(repo, home, environment)
            or ruff_absence != _quality_ruff_absence(repo, home, environment)
            or git != _quality_git(repo, environment)
            or python != _quality_python(environment)
            or packages != _quality_packages(repo)):
        raise ValueError("quality_inputs_changed")
    # Codexのツール呼び出しIDは実行ごとに変わり、検査の入力には使われない。
    orchestration_metadata = ORCHESTRATION_METADATA | {"CODEX_TOOL_CALL_ID"}
    selected = {name: value for name, value in environment.items()
                if name not in orchestration_metadata or name == "CARGO_CAPACITY_PROTECTED_REFS"}
    return _digest({"git": git, "python": python, "packages": packages, "absence": absence,
                    "ruffAbsence": ruff_absence,
                    "environmentSha256": _digest(selected)})
