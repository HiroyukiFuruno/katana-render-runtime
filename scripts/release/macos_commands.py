from __future__ import annotations


import macos_policy
import macos_workflow_identity
from macos_model import EvidenceError, canonical, sha256_bytes
from macos_policy import SCHEMA


# 品質対象は test-and-build.yml の mac-arm64 実行内容と一致させる。
COMMANDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("bun-install", ("bun", "install", "--frozen-lockfile")),
    ("graphviz-install", ("brew", "install", "graphviz")),
    ("plantuml-install", ("just", "plantuml-install")),
    ("macos-browser", ("just", "macos-browser-contract-test")),
    ("rebuild-v8", ("cargo", "clean", "-p", "katana-js-runtime")),
    ("rust-check", ("cargo", "check", "--workspace", "--locked")),
    ("format", ("just", "fmt-check")),
    ("lint", ("just", "lint")),
    ("ast-lint", ("just", "ast-lint")),
    ("build-cli", ("cargo", "build", "-p", "katana-render-runtime-cli", "--locked")),
    ("runtime-bundle", ("just", "runtime-bundle-check")),
    ("unit-tests", ("just", "unit-test")),
    (
        "plantuml-render",
        (
            "cargo", "run", "-p", "katana-render-runtime-cli", "--", "plantuml", "render",
            "--input", "tests/fixtures/plantuml/representative/01-sequence.puml",
            "--output", "{plantuml_output}",
        ),
    ),
    ("dependency-boundary", ("just", "dependency-leak")),
    ("typescript-lint", ("just", "biome")),
    ("typescript-types", ("just", "typecheck")),
    ("runtime-asset-checksums", ("just", "runtime-asset-check")),
)
SCOPE_PARAMETERS = {
    "__CARGO_TEMPORARY_BUILD_DIR_NEW_LAYOUT_OPT_OUT": "1",
    "CARGO": "cargo",
    "CARGO_BUILD_TARGET": "aarch64-apple-darwin",
    "CARGO_BUILD_RUSTFLAGS": "-D warnings",
    "CARGO_BUILD_RUSTC": "rustc",
    "CARGO_BUILD_RUSTC_WRAPPER": "",
    "CARGO_BUILD_RUSTC_WORKSPACE_WRAPPER": "",
    "CARGO_HOME": "<fresh-empty-directory-per-collection>",
    "CARGO_ENCODED_RUSTFLAGS": "-D\x1fwarnings",
    "CARGO_INCREMENTAL": "0",
    "CARGO_TARGET_DIR": "<fresh-empty-directory-per-collection>",
    "CARGO_TERM_COLOR": "always",
    "CARGO_TARGET_AARCH64_APPLE_DARWIN_RUNNER": "/usr/bin/env",
    "RTK": "",
    "RUSTFLAGS": "-D warnings",
    "RUSTC": "rustc",
    "RUSTC_WRAPPER": "",
    "RUSTC_WORKSPACE_WRAPPER": "",
    "BUN_INSTALL_CACHE_DIR": "<fresh-empty-directory-per-collection>",
    "TEST_THREADS": "1",
}
# Biome も検査前に Rust の解析ツールを作るため、両方とも容量検査対象の target を使う。
ROOT_LINT_COMMANDS = ("lint", "typescript-lint")
LINT_CHILD_ENVIRONMENT_POLICY = {
    "unset": (
        "CARGO_BUILD_TARGET", "CARGO_BUILD_RUSTFLAGS", "CARGO_BUILD_RUSTC",
        "CARGO_BUILD_RUSTC_WRAPPER", "CARGO_BUILD_RUSTC_WORKSPACE_WRAPPER",
        "CARGO_ENCODED_RUSTFLAGS", "CARGO_TARGET_AARCH64_APPLE_DARWIN_RUNNER",
        "RUSTC", "RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER",
    ),
    "CARGO_TARGET_DIR": "<repository>/target",
    "RUSTFLAGS": "-D warnings",
}


# macOS対象stepを列挙し、workflow全体の固定hashと合わせて未知の変更を拒否する。
MAC_WORKFLOW_STEP_COMMANDS: dict[str, tuple[str, ...]] = {
    "Verify optional local macOS evidence": (),
    "Report reused local macOS evidence": (),
    "Install Java runtime": (),
    "Install Rust toolchain": (),
    "Cache Rust build outputs": (),
    "Install Bun": (),
    "Install JavaScript dependencies": ("bun-install",),
    "Install Python analysis tools": (),
    "Install cargo-nextest": (),
    "Install just": (),
    "Install ShellCheck 0.12.0 on macOS": (),
    "Install Chrome for the macOS official producer browser test": (),
    "Install ImageMagick for the macOS browser test": (),
    "Run macOS official producer browser test": ("macos-browser",),
    "Reset V8 build state on macOS and Windows": ("rebuild-v8",),
    "Rebuild V8 static archive on macOS arm64": ("build-cli",),
    "Check Rust types": ("rust-check",),
    "Check formatting": ("format",),
    "Run linter": ("lint",),
    "Run AST linter": ("ast-lint",),
    "Check runtime bundle sync": ("runtime-bundle",),
    "Install Graphviz for PlantUML on macOS": ("graphviz-install",),
    "Install PlantUML runtime": ("plantuml-install",),
    "Run tests": ("unit-tests",),
    "Run PlantUML smoke check": ("plantuml-render",),
    "Check dependency boundary": ("dependency-boundary",),
    "Check TypeScript formatting and lint": ("typescript-lint",),
    "Check TypeScript types": ("typescript-types",),
    "Check runtime asset checksums": ("runtime-asset-checksums",),
}


def scope_digest(workflow_sha: str | None = None) -> str:
    body = {
        "schema": SCHEMA, "commands": COMMANDS, "environment": SCOPE_PARAMETERS,
        "command_environment_policy": {key: LINT_CHILD_ENVIRONMENT_POLICY for key in ROOT_LINT_COMMANDS},
        "workflow_sha256": workflow_sha or macos_workflow_identity.workflow_digest(),
    }
    return sha256_bytes(canonical(body))


def command_environment_for(command_id: str, base: dict[str, str]) -> dict[str, str]:
    known_commands = {name for name, _argv in COMMANDS}
    if command_id not in known_commands:
        raise EvidenceError(f"unknown local evidence command: {command_id}")
    environment = dict(base)
    if command_id in ROOT_LINT_COMMANDS:
        for name in LINT_CHILD_ENVIRONMENT_POLICY["unset"]:
            environment.pop(name, None)
        environment["CARGO_TARGET_DIR"] = str(macos_policy.ROOT / "target")
        environment["RUSTFLAGS"] = "-D warnings"
    return environment
