from __future__ import annotations

from pathlib import Path
import os
import shutil
import stat

import macos_host
from macos_host import assert_private_command_directory
from macos_model import CommandBinding, EvidenceError, JustBinding, RustComponentProof, sha256_bytes
from macos_policy import SYSTEM_COMMAND_PATH
from macos_rust_proof import verify_installed_rust_components


def assert_trusted_just(binding: JustBinding) -> None:
    try:
        path = binding.path
        metadata = path.lstat()
        if (path.is_symlink() or not stat.S_ISREG(metadata.st_mode)
                or path.resolve(strict=True) != path
                or sha256_bytes(path.read_bytes()) != binding.binary_sha256):
            raise EvidenceError("trusted just executable changed after authentication")
    except OSError as error:
        raise EvidenceError("trusted just executable path is unavailable") from error


def assert_command_binding(binding: CommandBinding, just_binding: JustBinding) -> None:
    assert_trusted_just(just_binding)
    rust_root = Path(binding.executables["rustc"][0]).parent.parent
    verify_installed_rust_components(rust_root, RustComponentProof(
        binding.rust_files, binding.rust_components, {},
    ))
    macos_host.verify_installed_host_tools(
        binding.host_tool_proof, Path(binding.executables["java"][0]).parent.parent,
    )
    if os.path.lexists(rust_root / "bin/cargo-nextest"):
        raise EvidenceError("Rust toolchain contains a shadowing cargo-nextest")
    expected_directory = just_binding.path.parent.parent / "trusted-commands"
    expected_path = os.pathsep.join((str(expected_directory), *SYSTEM_COMMAND_PATH))
    if binding.path != expected_path:
        raise EvidenceError("trusted command PATH policy changed")
    assert_private_command_directory(expected_directory, set(binding.executables) - {"source_git"})
    for name, (raw_path, expected_hash) in binding.executables.items():
        path = Path(raw_path)
        effective: str | None
        try:
            if name == "source_git":
                effective = str(path)
            else:
                alias = expected_directory / name
                alias_info = alias.lstat()
                effective = shutil.which(name, path=binding.path)
                if (not stat.S_ISLNK(alias_info.st_mode)
                        or alias.resolve(strict=True) != path):
                    raise EvidenceError(f"trusted command alias changed: {name}")
            if (path.resolve(strict=True) != path or not stat.S_ISREG(path.stat().st_mode)
                    or sha256_bytes(path.read_bytes()) != expected_hash
                    or effective is None
                    or (name != "source_git" and Path(effective) != expected_directory / name)
                    or Path(effective).resolve(strict=True) != path):
                raise EvidenceError(f"trusted command executable changed: {name}")
        except OSError as exc:
            raise EvidenceError(f"trusted command executable is unavailable: {name}") from exc


def bind_command(argv: tuple[str, ...], binding: JustBinding) -> list[str]:
    if argv[0] != "just":
        return list(argv)
    assert_trusted_just(binding)
    return [str(binding.path), *argv[1:]]
