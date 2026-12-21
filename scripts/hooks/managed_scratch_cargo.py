"""ローカルの使い捨て検査に限り、共通基盤の registry キャッシュを使う。"""
from __future__ import annotations

import os
from pathlib import Path
import runpy
import sys

_OUTPUT_KEYS = ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR", "CARGO_BUILD_BUILD_DIR")
_STANDARD_TASKS = {"check", "test", "clippy", "build"}
_SPECIAL_FLAGS = {"--release", "-r", "--profile", "--target", "--manifest-path",
                  "--no-run", "--artifact-dir", "--out-dir", "-C"}


def _local_check(command: list[str], env: dict[str, str]) -> bool:
    if (os.name != "posix" or "CI" in env or "GITHUB_ACTIONS" in env
            or any(key.startswith("CARGO_LLVM_COV_") for key in env)
            or env.get("LLVM_PROFILE_FILE") or env.get("KRR_BUILD_RECEIPT")):
        return False
    words = command[:]
    for prefix in (["rtk", "proxy"], ["just", "--command"], ["rtk", "proxy"]):
        if words[:len(prefix)] == prefix:
            words = words[len(prefix):]
    if len(words) < 2 or Path(words[0]).name != "cargo" or words[1] not in _STANDARD_TASKS:
        return False
    flags = words[2:words.index("--")] if "--" in words else words[2:]
    return "--locked" in flags and not any(flag.split("=", 1)[0] in _SPECIAL_FLAGS for flag in flags)


def _registry_cache(root: Path, env: dict[str, str]) -> dict[str, str]:
    scripts = root / "node_modules/katana-render-validation/scripts"
    launcher = scripts / "dev-cargo.py"
    if not launcher.is_file() or not os.access(scripts / "rust-registry-wrapper.sh", os.X_OK):
        print("registry cache unavailable; run bun install --frozen-lockfile to enable it", file=sys.stderr)
        return {}
    # 公開済みの共通処理に wrapper の選択と OS・CPU 別の容量設定を一任する。
    settings: object = runpy.run_path(str(launcher))["cache_settings"](root, env)
    if not isinstance(settings, dict) or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in settings.items()
    ):
        raise ValueError("invalid registry cache settings")
    return settings


def scratch_environment(family: str, root: Path, output: Path, command: list[str]) -> dict[str, str]:
    env = os.environ.copy()
    if family != "scratch" or any(key in env for key in _OUTPUT_KEYS) or any(
        arg.split("=", 1)[0] in {"--target-dir", "--build-dir", "--config"} for arg in command
    ):
        raise ValueError("scratch Cargo requires the scratch family and owns the target directory")
    if _local_check(command, env):
        env.update(_registry_cache(root, env))
    env.update(CARGO_TARGET_DIR=str(output), CARGO_BUILD_TARGET_DIR=str(output),
               CARGO_BUILD_BUILD_DIR=str(output / "build"))
    return env
