from __future__ import annotations

from pathlib import PurePosixPath
from urllib import error
from urllib import request
import io
import re
import tarfile

from macos_model import EvidenceError, RustComponent, RustComponentProof, canonical, is_sha256, sha256_bytes
from macos_policy import (
    MAX_RUST_COMPONENT_ARCHIVE_BYTES,
    MAX_RUST_COMPONENT_CONTENT_BYTES,
    MAX_RUST_COMPONENT_ENTRIES,
    MAX_RUST_COMPONENT_FILE_BYTES,
    RUST_COMPONENT_ARCHIVE_DIRS,
    RUST_COMPONENT_ARCHIVE_NAMES,
    RUST_COMPONENT_PACKAGES,
    RUST_EXECUTABLE_PATHS,
    RUST_HOST,
)


def download_rust_component(component: RustComponent) -> bytes:
    if not isinstance(component, RustComponent) or component.name not in RUST_COMPONENT_PACKAGES:
        raise EvidenceError("official Rust component identity is invalid")
    filename = re.escape(RUST_COMPONENT_ARCHIVE_NAMES[component.name])
    expected_url = re.fullmatch(
        rf"https://static\.rust-lang\.org/dist/\d{{4}}-\d{{2}}-\d{{2}}/"
        rf"{filename}-\d+\.\d+\.\d+-{re.escape(RUST_HOST)}\.tar\.xz", component.url,
    )
    if expected_url is None or not is_sha256(component.xz_sha256):
        raise EvidenceError("official Rust component identity is invalid")
    req = request.Request(component.url, headers={
        "Accept": "application/x-xz", "User-Agent": "katana-render-runtime-local-macos-evidence",
    })
    try:
        with request.urlopen(req, timeout=30) as response:
            if response.geturl() != component.url:
                raise EvidenceError("official Rust component redirected to an untrusted URL")
            archive = response.read(MAX_RUST_COMPONENT_ARCHIVE_BYTES + 1)
    except (error.URLError, error.HTTPError, TimeoutError, OSError) as exc:
        raise EvidenceError("official Rust component archive is unavailable") from exc
    if (not isinstance(archive, bytes) or not archive or len(archive) > MAX_RUST_COMPONENT_ARCHIVE_BYTES
            or sha256_bytes(archive) != component.xz_sha256):
        raise EvidenceError("official Rust component archive digest is invalid")
    return archive


def derive_rust_component_proof(
    components: tuple[RustComponent, ...], archives: dict[str, bytes],
) -> RustComponentProof:
    """Derive installed Rust file digests only from manifest-authenticated archives."""
    if (len(components) != len(RUST_COMPONENT_PACKAGES)
            or {item.name for item in components} != set(RUST_COMPONENT_PACKAGES)
            or set(archives) != set(RUST_COMPONENT_PACKAGES)):
        raise EvidenceError("official Rust component set is incomplete")
    releases = set()
    for component in components:
        filename = re.escape(RUST_COMPONENT_ARCHIVE_NAMES[component.name])
        match = re.fullmatch(
            rf"https://static\.rust-lang\.org/dist/(\d{{4}}-\d{{2}}-\d{{2}})/"
            rf"{filename}-(\d+\.\d+\.\d+)-{re.escape(RUST_HOST)}\.tar\.xz",
            component.url,
        )
        if match is None or not is_sha256(component.xz_sha256):
            raise EvidenceError("official Rust component identity is invalid")
        releases.add((match.group(1), match.group(2)))
    if len(releases) != 1:
        raise EvidenceError("official Rust component set mixes channel releases")
    all_files: dict[str, tuple[int, str]] = {}
    component_digests: dict[str, str] = {}
    total_content_size = 0
    for component in components:
        archive = archives[component.name]
        if (len(archive) > MAX_RUST_COMPONENT_ARCHIVE_BYTES
                or sha256_bytes(archive) != component.xz_sha256):
            raise EvidenceError("official Rust component archive digest is invalid")
        try:
            with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as bundle:
                members: list[tarfile.TarInfo] = []
                for member in bundle:
                    if len(members) >= MAX_RUST_COMPONENT_ENTRIES:
                        raise EvidenceError("official Rust component entry count is invalid")
                    members.append(member)
                if not members:
                    raise EvidenceError("official Rust component entry count is invalid")
                seen: set[str] = set()
                payload: dict[str, tuple[int, str]] = {}
                manifest_member = None
                total_size = 0
                top = members[0].name.rstrip("/")
                if not top or "/" in top:
                    raise EvidenceError("official Rust component archive root is invalid")
                package = RUST_COMPONENT_ARCHIVE_DIRS[component.name]
                package_root = f"{top}/{package}"
                for member in members:
                    member_path = PurePosixPath(member.name)
                    if (not member.name or member_path.is_absolute() or ".." in member_path.parts
                            or member_path.as_posix() != member.name.rstrip("/")
                            or member_path.parts[0] != top
                            or member.name.rstrip("/") in seen
                            or not (member.isfile() or member.isdir())):
                        raise EvidenceError("official Rust component archive contains an unsafe member")
                    name = member.name.rstrip("/")
                    seen.add(name)
                    if member.isfile():
                        if member.size < 0 or member.size > MAX_RUST_COMPONENT_FILE_BYTES:
                            raise EvidenceError("official Rust component file size is invalid")
                        total_size += member.size
                        total_content_size += member.size
                        if (total_size > MAX_RUST_COMPONENT_CONTENT_BYTES
                                or total_content_size > MAX_RUST_COMPONENT_CONTENT_BYTES):
                            raise EvidenceError("official Rust component expanded size is too large")
                        if name == f"{package_root}/manifest.in":
                            manifest_member = member
                        elif name.startswith(package_root + "/"):
                            relative = name[len(package_root) + 1:]
                            stream = bundle.extractfile(member)
                            if stream is None:
                                raise EvidenceError("official Rust component file cannot be read")
                            content = stream.read(MAX_RUST_COMPONENT_FILE_BYTES + 1)
                            if len(content) != member.size:
                                raise EvidenceError("official Rust component file is truncated")
                            payload[relative] = (member.mode & 0o111, sha256_bytes(content))
                if manifest_member is None:
                    raise EvidenceError("official Rust component installer manifest is missing")
                stream = bundle.extractfile(manifest_member)
                if stream is None:
                    raise EvidenceError("official Rust component installer manifest cannot be read")
                installer_manifest = stream.read(4 * 1024 * 1024 + 1)
                if len(installer_manifest) != manifest_member.size or len(installer_manifest) > 4 * 1024 * 1024:
                    raise EvidenceError("official Rust component installer manifest is invalid")
        except (OSError, tarfile.TarError) as exc:
            raise EvidenceError("official Rust component archive is invalid") from exc
        try:
            listed = set()
            for line in installer_manifest.decode("utf-8").splitlines():
                if line.startswith("file:"):
                    path = line[5:]
                    safe = PurePosixPath(path)
                    if not path or safe.is_absolute() or ".." in safe.parts or safe.as_posix() != path:
                        raise EvidenceError("official Rust component inventory path is unsafe")
                    if path in listed:
                        raise EvidenceError("official Rust component inventory repeats a file")
                    listed.add(path)
            if not listed or listed != set(payload):
                raise EvidenceError("official Rust component inventory does not match its archive")
        except UnicodeDecodeError as exc:
            raise EvidenceError("official Rust component installer manifest is not UTF-8") from exc
        for path, identity in payload.items():
            previous = all_files.get(path)
            if previous is not None and previous != identity:
                raise EvidenceError("official Rust components disagree about an installed file")
            all_files[path] = identity
        component_digests[component.name] = sha256_bytes(canonical({
            path: list(identity) for path, identity in sorted(payload.items())
        }))
    executable_hashes = {}
    for name, path in RUST_EXECUTABLE_PATHS.items():
        executable_identity = all_files.get(path)
        if executable_identity is None or executable_identity[0] == 0:
            raise EvidenceError(f"official Rust archives are missing executable {name}")
        executable_hashes[name] = executable_identity[1]
    return RustComponentProof(all_files, component_digests, executable_hashes)
