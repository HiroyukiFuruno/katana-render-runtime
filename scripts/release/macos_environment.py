from __future__ import annotations

from pathlib import Path
from macos_toml import tomllib
import os
import subprocess

import macos_binding_check
import macos_host
import macos_policy
from macos_commands import SCOPE_PARAMETERS
from macos_host import java_home_from_settings
from macos_model import CommandBinding, EvidenceError, JustBinding
from macos_policy import HOST_ENVIRONMENT_KEYS


def command_environment(
    cargo_target_dir: Path, isolated_cargo_home: Path, bun_cache_dir: Path,
    binding: CommandBinding | None = None, just_binding: JustBinding | None = None,
) -> dict[str, str]:
    parent = os.environ
    unsupported = {
        name for name in parent
        if name in {"RUSTC", "RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER"}
        or name.startswith("CARGO_BUILD_RUSTC")
        or (name.startswith("CARGO_TARGET_") and name != "CARGO_TARGET_DIR")
    }
    if unsupported:
        raise EvidenceError("custom Rust compiler or target linker environment is unsupported")
    configs: set[Path] = set()
    for directory in (macos_policy.ROOT, *macos_policy.ROOT.parents):
        configs.update((directory / ".cargo/config", directory / ".cargo/config.toml"))
    parent_cargo_home = Path(parent.get("CARGO_HOME", str(Path(parent.get("HOME", "~")) / ".cargo"))).expanduser()
    if not parent_cargo_home.is_absolute():
        parent_cargo_home = macos_policy.ROOT / parent_cargo_home
    parent_cargo_home = parent_cargo_home.resolve()
    configs.update((parent_cargo_home / "config", parent_cargo_home / "config.toml"))
    for config in sorted(configs):
        if not config.is_file():
            continue
        if tomllib is None:
            raise EvidenceError("cannot validate Cargo config without TOML support")
        try:
            parsed = tomllib.loads(config.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise EvidenceError("Cargo config cannot be validated") from exc
        if "env" in parsed:
            raise EvidenceError("Cargo config [env] injection is unsupported")
        if "source" in parsed:
            raise EvidenceError("Cargo config source replacement is unsupported")
        if parsed.get("paths"):
            raise EvidenceError("Cargo config paths overrides are unsupported")
        if "include" in parsed:
            raise EvidenceError("Cargo config includes are unsupported")
        aliases = parsed.get("alias")
        if isinstance(aliases, dict) and any(name in aliases for name in ("clippy", "fmt")):
            raise EvidenceError("Cargo config aliases for clippy/fmt are unsupported")
        if "profile" in parsed:
            raise EvidenceError("Cargo config profile overrides are unsupported")
        build_config = parsed.get("build")
        if isinstance(build_config, dict) and "warnings" in build_config:
            raise EvidenceError("Cargo config build.warnings override is unsupported")
        resolver_config = parsed.get("resolver")
        if isinstance(resolver_config, dict) and "lockfile-path" in resolver_config:
            raise EvidenceError("Cargo config resolver.lockfile-path is unsupported")
        target_config = parsed.get("target")
        if isinstance(target_config, dict) and any(
            isinstance(target, dict) and (
                "linker" in target or any(isinstance(value, dict) for value in target.values())
            )
            for target in target_config.values()
        ):
            # WHY: cfg式やlinks設定がnative targetの実行内容を変える経路を見落とさない。
            raise EvidenceError("Cargo config target linker or links override is unsupported")
    home = macos_host.account_home()
    environment = {name: parent[name] for name in HOST_ENVIRONMENT_KEYS if name in parent
                   and name in {"TMPDIR", "LANG", "LC_ALL", "LC_CTYPE", "LC_MESSAGES", "LC_COLLATE", "LC_NUMERIC", "LC_TIME", "TERM"}}
    environment["HOME"] = str(home)
    environment["RUSTUP_HOME"] = str(home / ".rustup")
    environment.update(SCOPE_PARAMETERS)
    environment["CARGO_HOME"] = str(isolated_cargo_home)
    environment["CARGO_TARGET_DIR"] = str(cargo_target_dir)
    environment["BUN_INSTALL_CACHE_DIR"] = str(bun_cache_dir)
    if binding is None:
        environment["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
    else:
        if just_binding is None:
            raise EvidenceError("trusted just binding is required for the child command environment")
        macos_binding_check.assert_command_binding(binding, just_binding)
        environment["PATH"] = binding.path
        environment["GRAPHVIZ_DOT"] = binding.executables["dot"][0]
        environment["JAVA_HOME"] = str(Path(binding.executables["java"][0]).parent.parent)
        java_version = subprocess.run(
            (binding.executables["java"][0], "-XshowSettings:properties", "-version"),
            cwd=macos_policy.ROOT, env=environment, text=True, capture_output=True, check=True,
        )
        macos_binding_check.assert_command_binding(binding, just_binding)
        java_home = java_home_from_settings(java_version.stdout + java_version.stderr)
        if java_home != environment["JAVA_HOME"]:
            raise EvidenceError("JAVA_HOME does not identify the selected runtime")
    return environment
