from __future__ import annotations

from pathlib import Path
import shutil

import macos_bun
import macos_environment
import macos_github
import macos_host
import macos_just
import macos_nextest
import macos_rust_proof
import macos_tool_binding
from macos_model import BunBinding, CommandBinding, JustBinding


def prepare_command_environment(
    token: str, isolated_inputs_dir: Path, cargo_target_dir: Path, cargo_home: Path,
    bun_cache_dir: Path,
) -> tuple[dict[str, str], JustBinding, BunBinding, CommandBinding, dict[str, str]]:
    try:
        bootstrap = macos_environment.command_environment(cargo_target_dir, cargo_home, bun_cache_dir)
        just_binding = macos_just.download_trusted_just(token, isolated_inputs_dir, bootstrap)
        bun_binding = macos_bun.download_trusted_bun(token)
        nextest_path = macos_nextest.download_trusted_nextest(isolated_inputs_dir)
        rust_proof = macos_rust_proof.fetch_official_rust_component_proof()
        host_tool_proof = macos_host.fetch_official_host_tool_proof(
            macos_host.macos_product_version(), java_dir=isolated_inputs_dir / "temurin",
            github_get=lambda path: macos_github.api_request(token, "GET", path),
        )
        binding = macos_tool_binding.command_binding(
            bootstrap, just_binding, bun_binding.binary_sha256, rust_proof, host_tool_proof, nextest_path,
        )
        environment = macos_environment.command_environment(cargo_target_dir, cargo_home, bun_cache_dir, binding, just_binding)
        return bootstrap, just_binding, bun_binding, binding, environment
    except BaseException:
        shutil.rmtree(isolated_inputs_dir, ignore_errors=True)
        raise
