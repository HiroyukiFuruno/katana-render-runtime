from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from mac_fixture_api import EVIDENCE, HostToolProof
from mac_fixture_bun import BUN_BINARY
from mac_fixture_metadata import fixture_host_tool_proof
from mac_fixture_rust import fixture_installed_rust_proof


def install_rust(root: Path, marker: Path) -> tuple[Path, Path, Path, object]:
    account = root / "account"
    rustup_home = account / ".rustup"
    rust_bin = rustup_home / "toolchains" / f"{EVIDENCE.SUPPORTED_RUST_RELEASE}-{EVIDENCE.RUST_HOST}/bin"
    rust_bin.mkdir(parents=True)
    rustup = account / ".cargo/bin/rustup"
    rustup.parent.mkdir(parents=True)
    rustup.write_text(
        "#!/bin/sh\nfor name do selected=$name; done\nprintf '%s\\n' '" + str(rust_bin) + "/'\"$selected\"\n",
        encoding="utf-8",
    )
    rustup.chmod(0o755)
    for name in ("cargo", "rustc", "cargo-clippy", "clippy-driver", "rustfmt"):
        tool = rust_bin / name
        tool.write_text(
            f"#!/bin/sh\nprintf '%s\\n' 'rust-{name}' >> '{marker}'\n", encoding="utf-8",
        )
        tool.chmod(0o755)
    standard_library = rust_bin.parent / "lib/rustlib/aarch64-apple-darwin/lib/libstd.rlib"
    standard_library.parent.mkdir(parents=True)
    standard_library.write_bytes(b"official-stdlib-fixture")
    rust_proof = fixture_installed_rust_proof(rust_bin.parent)
    return account, rustup_home, standard_library, rust_proof


class InstalledHost(NamedTuple):
    homebrew: Path
    brew_bin: Path
    install_marker: Path
    dot_path: Path
    java_root: Path
    java_home: Path
    java_library: Path
    graphviz_library: Path
    official_dot: bytes
    host_proof: HostToolProof


def install_host(root: Path) -> InstalledHost:
    homebrew = root / "opt-homebrew"
    brew_bin = homebrew / "bin"
    brew_bin.mkdir(parents=True)
    install_marker = root / "brew-install-env"
    dot_path = brew_bin / "dot"
    dot_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    dot_path.chmod(0o755)
    brew_tool = brew_bin / "brew"
    brew_tool.write_text(
        "#!/bin/sh\n"
        f"printf '%s\\n' \"$PATH\" \"$HOMEBREW_NO_AUTO_UPDATE\" \"$*\" > '{install_marker}'\n"
        f"printf '%s\\n' '#!/bin/sh' 'exit 0' > '{dot_path}'\n"
        f"/bin/chmod 755 '{dot_path}'\n",
        encoding="utf-8",
    )
    brew_tool.chmod(0o755)
    for name, formula in (("node", "node"), ("magick", "imagemagick")):
        binary = homebrew / "Cellar" / formula / "1.0/bin" / name
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"browser fixture")
        binary.chmod(0o755)
        (brew_bin / name).symlink_to(binary)
    for name in ("bun",):
        tool = brew_bin / name
        tool.write_bytes(BUN_BINARY)
        tool.chmod(0o755)
    java_root = root / "java-installations"
    java_home = java_root / "temurin-25.jdk/Contents/Home"
    java = java_home / "bin/java"
    java.parent.mkdir(parents=True)
    java_bytes = b"#!/bin/sh\n# authenticated Java fixture\nexit 0\n"
    java.write_bytes(java_bytes)
    java.chmod(0o755)
    java_library = java_home / "lib/server/libjvm.dylib"
    java_library.parent.mkdir(parents=True)
    java_library.write_bytes(b"authenticated-jvm-fixture")
    graphviz_library = root / "opt-homebrew/Cellar/graphviz/12.0.0/lib/libgvc.dylib"
    graphviz_library.parent.mkdir(parents=True)
    graphviz_library.write_bytes(b"authenticated-graphviz-library-fixture")
    official_dot = (
        b"#!/bin/sh\n"
        b"echo 'dot - graphviz version 12.0.0' >&2\n"
        b"exit 0\n"
    )
    host_proof = fixture_host_tool_proof()
    host_proof = EVIDENCE.TOOL_PROVENANCE.HostToolProof(
        {
            str(dot_path): EVIDENCE.TOOL_PROVENANCE.InventoryEntry(
                "file", 0o111, EVIDENCE.sha256_bytes(official_dot),
            ),
            str(graphviz_library): EVIDENCE.TOOL_PROVENANCE.InventoryEntry(
                "file", 0, EVIDENCE.sha256_bytes(graphviz_library.read_bytes()),
            ),
        },
        {
            "bin/java": EVIDENCE.TOOL_PROVENANCE.InventoryEntry(
                "file", 0o111, EVIDENCE.sha256_bytes(java_bytes),
            ),
            "lib/server/libjvm.dylib": EVIDENCE.TOOL_PROVENANCE.InventoryEntry(
                "file", 0, EVIDENCE.sha256_bytes(java_library.read_bytes()),
            ),
        },
        fixture_host_tool_proof().identities,
        str(dot_path),
    )
    return InstalledHost(
        homebrew, brew_bin, install_marker, dot_path, java_root, java_home, java_library,
        graphviz_library, official_dot, host_proof,
    )
