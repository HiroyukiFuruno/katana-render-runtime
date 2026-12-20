from __future__ import annotations

import json
from pathlib import Path


def classifier_paths(raw: str, target: Path, *, sweep: bool) -> frozenset[Path]:
    paths = []
    for line in raw.splitlines():
        if sweep:
            if "Would remove:" not in line:
                continue
            prefix = "[DEBUG] Would remove: "
            if not line.startswith(prefix):
                raise RuntimeError("library alias Sweep output framing differs")
            value: object = json.loads(line[len(prefix):])
            if not isinstance(value, str):
                raise RuntimeError("library alias Sweep path is not a string")
        else:
            value = line
        path = Path(value)
        if (not path.is_absolute() or not path.is_relative_to(target)
                or path.resolve(strict=True) != path or path.is_symlink()):
            raise RuntimeError("library alias classifier path is not canonical")
        paths.append(path)
    if len(paths) != len(set(paths)):
        raise RuntimeError("library alias classifier repeats a path")
    return frozenset(paths)


def checked_sweep_paths(raw: str, target: Path, toolchain: str | None = None) -> frozenset[Path]:
    lines = raw.splitlines()
    operation = "remove_not_built_with" if toolchain is not None else "remove_older_than"
    root = f"[DEBUG] cleaning: {json.dumps(str(target))} with {operation}"
    profile = f"[DEBUG] cleaning: {json.dumps(str(target / 'debug'))} with remove_not_built_with_in_a_profile"
    banner = f"[INFO] Using specified installed toolchains: {json.dumps([toolchain])}"
    if (any("[ERROR]" in line or "[WARN]" in line for line in lines)
            or root not in lines or profile not in lines
            or toolchain is not None and banner not in lines):
        raise RuntimeError("library alias Sweep compiler classification is incomplete")
    return classifier_paths(raw, target, sweep=True)
