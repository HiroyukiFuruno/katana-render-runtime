from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from typing import Protocol
from typing import cast
from collections.abc import Mapping
from collections.abc import Sequence
from html_evidence_values import require


class CargoCapacityGuard(Protocol):
    def validate_build_selection(self, root: Path, environment: Mapping[str, str]) -> None: ...

    def validate_build_executable(self, root: Path, command: list[str],
                                  environment: Mapping[str, str]) -> None: ...

    def cargo_configuration_paths(self, root: Path, environment: Mapping[str, str]) -> list[Path]: ...


def _cargo_capacity_guard() -> CargoCapacityGuard:
    build_directory = str(Path(__file__).resolve().parents[1] / "build")
    if build_directory not in sys.path:
        sys.path.insert(0, build_directory)
    return cast(CargoCapacityGuard, importlib.import_module("cargo_capacity_guard"))


def guarded_build_argv(root: Path, harness: Path, cargo: Path, arm: str, state: Path,
                       state_sha256: str, references: Sequence[str], profiles: Sequence[str], *,
                       guard_python: Path | None = None) -> list[str]:
    argv = [str(guard_python) if guard_python is not None else sys.executable, str(root / "scripts/build/cargo_capacity_guard.py"), "--root", str(root),
            "--target-dir", str(root / "target"), "--state", str(state), "--factor", "2",
            "--expected-state-sha256", state_sha256]
    for reference in references:
        argv.extend(["--protected-ref", reference])
    for profile in profiles:
        argv.extend(["--retain-profile", profile])
    argv.extend(["--", str(cargo), "build", "--release", "--locked", "--manifest-path",
                 str(harness / "Cargo.toml"), "--target-dir", str(root / "target"),
                 "--message-format=json", "--no-default-features", "--features", arm])
    return argv


def validate_guarded_build_argv(argv: Sequence[str], root: Path, harness: Path, cargo: Path, arm: str,
                               state_path: Path, state_sha256: str,
                               expected_references: Sequence[str], *, guard_python: Path | None = None) -> None:
    selected_python = guard_python if guard_python is not None else Path(sys.executable)
    fixed_prefix = [str(selected_python), str(root / "scripts/build/cargo_capacity_guard.py"), "--root", str(root),
                    "--target-dir", str(root / "target"), "--state"]
    require(list(argv[:7]) == fixed_prefix and len(argv) > 12, "build argv guard prefix differs")
    argv_state_path = Path(argv[7])
    require(state_path.is_absolute() and str(state_path) == os.path.normpath(str(state_path))
            and argv_state_path == state_path and argv[7] == str(argv_state_path)
            and argv[11] == state_sha256
            and list(argv[8:11]) == ["--factor", "2", "--expected-state-sha256"],
            "build argv recorded capacity state/factor differs")
    index, references, profiles = 12, [], []
    while index < len(argv) and argv[index] == "--protected-ref":
        require(index + 1 < len(argv), "build argv protected reference is incomplete")
        references.append(argv[index + 1])
        index += 2
    while index < len(argv) and argv[index] == "--retain-profile":
        require(index + 1 < len(argv), "build argv retained profile is incomplete")
        profiles.append(argv[index + 1])
        index += 2
    require(index < len(argv) and argv[index] == "--" and references == list(expected_references)
            and bool(references) and len(set(references)) == len(references),
            "build argv has missing/duplicate/unbound capacity references")
    for value in references:
        path = Path(value)
        require(path.is_absolute() and str(path) == value,
                "build argv contains a noncanonical protected reference")
    for value in profiles:
        path = Path(value)
        require(path.is_absolute() and str(path) == value,
                "build argv contains a noncanonical retained profile")
    expected = guarded_build_argv(root, harness, cargo, arm, state_path, state_sha256, references, profiles,
                                  guard_python=selected_python)
    require(list(argv) == expected, "build argv differs from canonical guarded Cargo command")
