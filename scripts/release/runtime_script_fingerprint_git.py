"""ツール検査に影響するGitの実行ファイル・設定・条件付き参照を照合する。"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

import html_performance_inventory as physical_inventory
from runtime_script_fingerprint_files import _digest


def _quality_git(repo: Path, environment: Mapping[str, str]) -> str:
    executable = shutil.which("git", path=environment.get("PATH", ""))
    if executable is None:
        raise ValueError("quality_git_unavailable")
    git = Path(executable).resolve(strict=True)
    binary = physical_inventory._file_row(git, git.parent)
    result = subprocess.run(
        [str(git), "config", "--includes", "--null", "--list", "--show-origin"],
        cwd=repo, env=dict(environment), capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise ValueError("quality_git_config_unavailable")
    _quality_git_conditions(git, repo, environment)
    files = _quality_git_files(git, repo, environment)
    return _digest({"binary": binary, "configurationSha256": hashlib.sha256(result.stdout).hexdigest(),
                    "files": files})


def _quality_git_conditions(git: Path, repo: Path, environment: Mapping[str, str]) -> None:
    result = subprocess.run(
        [str(git), "config", "--includes", "--null", "--name-only", "--get-regexp", r"^includeif\..*\.path$"],
        cwd=repo, env=dict(environment), capture_output=True, check=False,
    )
    if result.returncode == 1 and not result.stdout:
        return
    if result.returncode != 0 or not result.stdout.endswith(b"\0"):
        raise ValueError("quality_git_config_unavailable")
    roots = _quality_temp_roots(environment)
    for raw in result.stdout[:-1].split(b"\0"):
        _quality_git_condition(os.fsdecode(raw), roots, environment)


def _quality_temp_roots(environment: Mapping[str, str]) -> set[Path]:
    roots = {Path(tempfile.gettempdir())}
    if os.name != "nt":
        roots.update((Path("/tmp"), Path("/var/tmp")))
    for name in ("TMPDIR", "TMP", "TEMP"):
        if environment.get(name):
            roots.add(Path(environment[name]))
    if any(not root.is_absolute() for root in roots):
        raise ValueError("quality_git_conditional_include_not_admitted")
    return roots | {root.resolve(strict=False) for root in roots}


def _quality_git_condition(name: str, roots: set[Path], environment: Mapping[str, str]) -> None:
    lower = name.lower()
    if not lower.startswith("includeif.") or not lower.endswith(".path"):
        raise ValueError("quality_git_conditional_include_not_admitted")
    condition = name[len("includeif."):-len(".path")]
    if condition.lower().startswith("gitdir/i:"):
        pattern = condition[len("gitdir/i:"):]
    elif condition.lower().startswith("gitdir:"):
        pattern = condition[len("gitdir:"):]
    else:
        raise ValueError("quality_git_conditional_include_not_admitted")
    if "\\" in pattern or any(p in (".", "..") for p in pattern.split("/")):
        raise ValueError("quality_git_conditional_include_not_admitted")
    if pattern.startswith("~/"):
        pattern = (Path(environment.get("HOME", "")) / pattern[2:]).as_posix()
    if not Path(pattern).is_absolute():
        raise ValueError("quality_git_conditional_include_not_admitted")
    first_glob = min((pattern.find(char) for char in "*?[" if char in pattern), default=len(pattern))
    literal = pattern[:first_glob]
    prefix = Path(literal if literal.endswith("/") else literal.rpartition("/")[0] + "/")
    prefixes = (prefix, prefix.resolve(strict=False))
    for left in prefixes:
        for right in roots:
            a, b = left.as_posix().casefold().rstrip("/"), right.as_posix().casefold().rstrip("/")
            if not a or not b or a == b or a.startswith(b + "/") or b.startswith(a + "/"):
                raise ValueError("quality_git_conditional_include_not_admitted")


def _quality_git_files(git: Path, repo: Path, environment: Mapping[str, str]) -> list[object]:
    home = Path(environment.get("HOME", ""))
    xdg = Path(environment.get("XDG_CONFIG_HOME") or home / ".config")
    if not home.is_absolute() or not xdg.is_absolute():
        raise ValueError("quality_git_path_not_absolute")
    paths = {xdg / "git" / "ignore", xdg / "git" / "attributes"}
    for key in ("core.excludesFile", "core.attributesFile"):
        result = subprocess.run([str(git), "config", "--includes", "--null", "--path", "--get-all", key],
                                cwd=repo, env=dict(environment), capture_output=True, check=False)
        if result.returncode not in (0, 1) or (result.returncode == 1 and result.stdout):
            raise ValueError("quality_git_config_unavailable")
        if result.returncode == 0:
            if not result.stdout.endswith(b"\0"):
                raise ValueError("quality_git_config_unavailable")
            for value in result.stdout[:-1].split(b"\0"):
                path = Path(os.fsdecode(value))
                if not value or not path.is_absolute():
                    raise ValueError("quality_git_path_not_absolute")
                paths.add(path)
    return [_quality_git_file(path) for path in sorted(paths)]


def _quality_git_file(path: Path) -> object:
    try:
        path.lstat()
    except FileNotFoundError:
        return {"path": str(path), "exists": False}
    resolved = path.resolve(strict=True)
    return {"path": str(path), "resolved": str(resolved),
            "file": physical_inventory._file_row(resolved, resolved.parent)}
