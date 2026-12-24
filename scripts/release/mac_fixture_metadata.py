from __future__ import annotations


from mac_fixture_api import EVIDENCE, HostToolProof


REPOSITORY = "owner/repository"
BASE = "a" * 40
HEAD = "b" * 40
NOW = 1_800_000_000
STABLE_RUST = {
    "rustc": "1.99.0 (b940084d7 2026-09-28)",
    "cargo": "0.100.0 (5f94df478 2026-08-27)",
    "cargo_cli": "1.99.0 (5f94df478 2026-08-27)",
    "clippy": "0.1.99",
    "clippy_cli": "0.1.99 (b940084d7e 2026-09-28)",
    "rustfmt": "1.10.0",
    "rustfmt_cli": "1.10.0-stable (b940084d7e 2026-09-28)",
}


RUST_COMPONENT_DIGESTS = {
    name: f"{index:x}" * 64 for index, name in enumerate(EVIDENCE.RUST_COMPONENT_PACKAGES)
}
RUST_EXECUTABLE_DIGESTS = {
    name: f"{index + 1:x}" * 64 for index, name in enumerate(EVIDENCE.RUST_EXECUTABLE_PATHS)
}
RUST_EXECUTABLE_DIGESTS["rustup"] = "f" * 64


def fixture_host_tool_proof() -> HostToolProof:
    dot_path = "/opt/homebrew/Cellar/graphviz/12.0.0/bin/dot"
    proof: object = EVIDENCE.TOOL_PROVENANCE.HostToolProof(
        {
            dot_path: EVIDENCE.TOOL_PROVENANCE.InventoryEntry("file", 0o111, "c" * 64),
        },
        {
            "bin/java": EVIDENCE.TOOL_PROVENANCE.InventoryEntry("file", 0o111, "d" * 64),
        }, {
            "graphviz": [{
                "name": "graphviz", "version": "12.0.0", "bottle_tag": "arm64_golden_gate",
                "url": "https://ghcr.io/v2/homebrew/core/graphviz/blobs/sha256:" + "a" * 64,
                "sha256": "a" * 64,
            }],
            "java": {
                "release": "jdk-25.0.5+7", "asset": "OpenJDK25U-jdk_aarch64_mac_hotspot_25.0.5_7.tar.gz",
                "url": "https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5%2B7/OpenJDK25U-jdk_aarch64_mac_hotspot_25.0.5_7.tar.gz",
                "sha256": "b" * 64,
            },
            "host_tcb": EVIDENCE.TOOL_PROVENANCE.HOST_TCB_POLICY,
        },
        dot_path,
    )
    if not isinstance(proof, HostToolProof):
        raise AssertionError("fixture host tool proof does not match its contract")
    return proof
