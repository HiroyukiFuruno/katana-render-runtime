from __future__ import annotations

from pathlib import Path
import local_macos_tool_provenance as TOOL_PROVENANCE
import os
import subprocess
import sys

import macos_analysis_tools
import macos_binding_check
import macos_host
import macos_policy
from macos_temurin import JAVA_LTS
from macos_bun import assert_official_bun_binary
from macos_graphviz_launcher import expected_command
from macos_host import assert_private_command_directory
from macos_model import CommandBinding, EvidenceError, JustBinding, RustComponentProof, sha256_bytes
from macos_policy import RUST_EXECUTABLE_PATHS, RUST_HOST, SUPPORTED_RUST_RELEASE, SYSTEM_COMMAND_PATH
from macos_rust_proof import verify_installed_rust_components


def rustup_binding(
    home: Path, environment: dict[str, str], drivers: dict[str, Path], proof: RustComponentProof,
) -> tuple[str, str]:
    # 容量検査が問い合わせる3つの実体も、隔離環境に公開した実体と一致させる。
    directory = home / ".cargo/bin"
    rustup = macos_host.trusted_executable(directory / "rustup", (directory,))
    digest = sha256_bytes(rustup.read_bytes())
    if digest != proof.executables.get("rustup"):
        raise EvidenceError("installed Rustup differs from the official stable release")
    for name in ("rustc", "clippy-driver", "cargo-clippy"):
        result = subprocess.run(
            (str(rustup), "which", name), cwd=macos_policy.ROOT, env=environment,
            text=True, capture_output=True, check=True,
        )
        if result.stdout.strip() != str(drivers[name]):
            raise EvidenceError(f"Rustup selects a different executable: {name}")
    return str(rustup), digest


def bun_commands(binary: Path, digest: str) -> dict[str, tuple[str, str]]:
    # bunx は実行名で動作が変わるため、検証済みの Bun 本体だけに両方の名前を付ける。
    assert_official_bun_binary(binary, digest)
    return {name: (str(binary), digest) for name in ("bun", "bunx")}


def command_binding(
    environment: dict[str, str], just_binding: JustBinding,
    bun_binary_sha256: str, rust_proof: RustComponentProof,
    host_tool_proof: TOOL_PROVENANCE.HostToolProof, nextest_path: Path,
) -> CommandBinding:
    home = macos_host.account_home()
    brew_root = macos_policy.HOMEBREW_ROOT.resolve(strict=True)
    system_roots = (Path("/usr/bin"), Path("/bin"), Path("/usr/sbin"), Path("/sbin"))
    commands_dir = just_binding.path.parent.parent / "trusted-commands"
    try:
        commands_dir.mkdir(mode=0o700)
    except OSError as exc:
        raise EvidenceError("isolated trusted command directory could not be created") from exc
    assert_private_command_directory(commands_dir, set())
    # WHY: このPythonはcollector自身のTCBなので、子commandにも同じ実体だけを公開する。
    python_dir = Path(sys.executable).resolve(strict=True).parent
    rustup_home = (home / ".rustup").resolve(strict=True)
    bootstrap_env = dict(environment)
    bootstrap_env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
    bootstrap_env["RUSTUP_HOME"] = str(rustup_home)
    rust_root = (rustup_home / "toolchains" / f"{SUPPORTED_RUST_RELEASE}-{RUST_HOST}").resolve(strict=True)
    verify_installed_rust_components(rust_root, rust_proof)
    rust_paths = {}
    for name, relative_path in RUST_EXECUTABLE_PATHS.items():
        rust_paths[name] = macos_host.trusted_executable(rust_root / relative_path, (rust_root,))
        expected_sha256 = rust_proof.files.get(relative_path)
        if expected_sha256 is None or sha256_bytes(rust_paths[name].read_bytes()) != expected_sha256[1]:
            raise EvidenceError(f"selected Rust executable is not an official component file: {name}")
    rust_bin = rust_paths["rustc"].parent
    if any(path.parent != rust_bin for path in rust_paths.values()):
        raise EvidenceError("stable Rust components do not share one toolchain directory")

    bun_bin = macos_host.trusted_executable(brew_root / "bin/bun", (brew_root,))
    bun_aliases = bun_commands(bun_bin, bun_binary_sha256)
    bash_bin = macos_host.trusted_executable(Path("/bin/bash"), system_roots)
    python_bin = macos_host.trusted_executable(Path(sys.executable), (python_dir,))
    assert_private_command_directory(commands_dir, set())
    isolated = just_binding.path.parent.parent / "temurin"
    if os.path.lexists(isolated):
        java_root = isolated
        release = host_tool_proof.identities["java"]["release"]
        java_home = java_root / release / "Contents/Home"
        if java_home.resolve(strict=True) != java_home:
            raise EvidenceError("authenticated Java home cannot be redirected")
    else:
        result = subprocess.run(
            ("/usr/libexec/java_home", "-v", str(JAVA_LTS)), cwd=macos_policy.ROOT, env=bootstrap_env,
            text=True, capture_output=True, check=True,
        )
        java_home = Path(result.stdout.strip()).resolve(strict=True)
        java_root = macos_policy.JAVA_INSTALL_ROOT.resolve(strict=True)
    assert_private_command_directory(commands_dir, set())
    if java_root not in java_home.parents:
        raise EvidenceError("selected Java installation is outside the trusted root")
    macos_host.verify_installed_host_tools(host_tool_proof, java_home)
    dot_path, dot_digest = expected_command(host_tool_proof, just_binding.path)
    dot_root = just_binding.path.parent.parent / "trusted-graphviz" if host_tool_proof.relocatable else brew_root
    dot_bin = macos_host.trusted_executable(Path(dot_path), (dot_root,))
    if sha256_bytes(dot_bin.read_bytes()) != dot_digest:
        raise EvidenceError("selected Graphviz command differs from the verified installation")
    java_bin = macos_host.trusted_executable(java_home / "bin/java", (java_root,))

    # WHY: PATHへbin directoryを追加すると、grepなどの子commandを無関係な実行ファイルがshadowできる。
    node = macos_host.trusted_executable(brew_root / "bin/node", (brew_root / "Cellar/node",))
    magick = macos_host.trusted_executable(brew_root / "bin/magick", (brew_root / "Cellar/imagemagick",))
    chrome = macos_host.trusted_executable(macos_policy.CHROME, (macos_policy.CHROME.parent,))
    git_bin = macos_host.trusted_executable(Path("/usr/bin/git"), system_roots)
    source_git = macos_host.trusted_executable(Path("/usr/bin/git"), system_roots)
    sw_vers_bin = macos_host.trusted_executable(Path("/usr/bin/sw_vers"), system_roots)
    uname_bin = macos_host.trusted_executable(Path("/usr/bin/uname"), system_roots)
    executables = {
        "just": (str(just_binding.path.resolve(strict=True)), just_binding.binary_sha256),
        **{name: (str(path), sha256_bytes(path.read_bytes())) for name, path in rust_paths.items()},
        "rustup": rustup_binding(home, bootstrap_env, rust_paths, rust_proof),
        "cargo-nextest": (str(nextest_path), macos_policy.NEXTEST_BINARY_SHA256),
        **macos_analysis_tools.install_analysis_tools(just_binding.path.parent.parent),
        **bun_aliases,
        "dot": (str(dot_bin), sha256_bytes(dot_bin.read_bytes())),
        "bash": (str(bash_bin), sha256_bytes(bash_bin.read_bytes())),
        "python3": (str(python_bin), sha256_bytes(python_bin.read_bytes())),
        "java": (str(java_bin), sha256_bytes(java_bin.read_bytes())),
        "git": (str(git_bin), sha256_bytes(git_bin.read_bytes())),
        "node": (str(node), sha256_bytes(node.read_bytes())),
        "magick": (str(magick), sha256_bytes(magick.read_bytes())),
        "chrome": (str(chrome), sha256_bytes(chrome.read_bytes())),
        "source_git": (str(source_git), sha256_bytes(source_git.read_bytes())),
        "sw_vers": (str(sw_vers_bin), sha256_bytes(sw_vers_bin.read_bytes())),
        "uname": (str(uname_bin), sha256_bytes(uname_bin.read_bytes())),
    }
    try:
        for name, (target, _digest) in executables.items():
            if name != "source_git":
                (commands_dir / name).symlink_to(target)
    except OSError as exc:
        raise EvidenceError("isolated trusted command aliases could not be created") from exc
    command_path = os.pathsep.join((str(commands_dir), *SYSTEM_COMMAND_PATH))
    binding = CommandBinding(
        command_path, executables, rust_proof.files, rust_proof.components, host_tool_proof,
    )
    macos_binding_check.assert_command_binding(binding, just_binding)
    return binding
