from __future__ import annotations

from pathlib import Path
import io
import stat
import tarfile

from mac_fixture_api import EVIDENCE, RustComponent
from mac_fixture_metadata import RUST_COMPONENT_DIGESTS, RUST_EXECUTABLE_DIGESTS


def fixture_rust_proof() -> object:
    return EVIDENCE.RustComponentProof({}, RUST_COMPONENT_DIGESTS, RUST_EXECUTABLE_DIGESTS)


def fixture_installed_rust_proof(rust_root: Path) -> object:
    files = {}
    executables = {}
    for name, relative in EVIDENCE.RUST_EXECUTABLE_PATHS.items():
        path = rust_root / relative
        identity = (stat.S_IMODE(path.stat().st_mode) & 0o111, EVIDENCE.sha256_bytes(path.read_bytes()))
        files[relative] = identity
        executables[name] = identity[1]
    rustup = rust_root.parents[2] / ".cargo/bin/rustup"
    executables["rustup"] = EVIDENCE.sha256_bytes(rustup.read_bytes())
    standard_library = rust_root / "lib/rustlib/aarch64-apple-darwin/lib/libstd.rlib"
    files[standard_library.relative_to(rust_root).as_posix()] = (
        stat.S_IMODE(standard_library.stat().st_mode) & 0o111,
        EVIDENCE.sha256_bytes(standard_library.read_bytes()),
    )
    return EVIDENCE.RustComponentProof(files, RUST_COMPONENT_DIGESTS, executables)


def fixture_rust_files() -> dict[str, dict[str, bytes]]:
    return {
        "rustc": {"bin/rustc": b"official-rustc"},
        "cargo": {"bin/cargo": b"official-cargo"},
        "clippy": {"bin/cargo-clippy": b"official-cargo-clippy", "bin/clippy-driver": b"official-clippy-driver"},
        "rustfmt": {"bin/rustfmt": b"official-rustfmt", "bin/cargo-fmt": b"official-cargo-fmt"},
        "rust-std": {"lib/rustlib/aarch64-apple-darwin/lib/libstd.rlib": b"official-std"},
    }


def fixture_rust_archives() -> tuple[tuple[RustComponent, ...], dict[str, bytes]]:
    components: list[RustComponent] = []
    archives: dict[str, bytes] = {}
    tool_files = fixture_rust_files()
    for name, package_dir in EVIDENCE.RUST_COMPONENT_ARCHIVE_DIRS.items():
        top = f"{package_dir}-1.99.0-{EVIDENCE.RUST_HOST}"
        files = tool_files[name]
        manifest = "".join(f"file:{path}\n" for path in files)
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w:xz") as bundle:
            for directory in (top, f"{top}/{package_dir}"):
                member = tarfile.TarInfo(directory)
                member.type = tarfile.DIRTYPE
                bundle.addfile(member)
            metadata = tarfile.TarInfo(f"{top}/{package_dir}/manifest.in")
            metadata.size = len(manifest.encode())
            bundle.addfile(metadata, io.BytesIO(manifest.encode()))
            for path, data in files.items():
                member = tarfile.TarInfo(f"{top}/{package_dir}/{path}")
                member.mode = 0o755
                member.size = len(data)
                bundle.addfile(member, io.BytesIO(data))
        archive = output.getvalue()
        digest = EVIDENCE.sha256_bytes(archive)
        components.append(EVIDENCE.RustComponent(
            name, f"https://static.rust-lang.org/dist/2026-10-01/"
                 f"{EVIDENCE.RUST_COMPONENT_ARCHIVE_NAMES[name]}-1.99.0-{EVIDENCE.RUST_HOST}.tar.xz",
            digest,
        ))
        archives[name] = archive
    return tuple(components), archives
