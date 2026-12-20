from __future__ import annotations

from datetime import datetime
from macos_toml import tomllib
from urllib import error
from urllib import request
import re

from macos_model import EvidenceError, RustComponent, is_sha256
from macos_policy import (
    MAX_RUST_STABLE_MANIFEST_BYTES,
    RUST_COMPONENT_ARCHIVE_NAMES,
    RUST_COMPONENT_PACKAGES,
    RUST_HOST,
    RUST_RELEASE_MANIFEST_URL,
    SUPPORTED_RUST_RELEASE,
)


def parse_stable_manifest_versions(manifest: str) -> dict[str, str]:
    """Derive stable CLI versions from the official channel manifest."""
    result: dict[str, str] = {}
    for package in ("rustc", "cargo", "clippy-preview", "rustfmt-preview"):
        section = re.search(
            rf"(?ms)^\[pkg\.{package}\]\s*$\n(?P<body>.*?)(?=^\[|\Z)", manifest
        )
        version = re.search(r'^version\s*=\s*"([^"]+)"\s*$', section["body"], re.MULTILINE) if section else None
        if version is None:
            raise EvidenceError(f"official Rust stable manifest is missing {package} version")
        result[package.removesuffix("-preview")] = version.group(1)
    # Cargo内部版は0.xのため、Rustと同期するCLI版とCargo自身のrevisionを組み合わせる。
    rust_release = re.match(r"^(\d+\.\d+\.\d+)(?: \([^)]*\))?$", result["rustc"])
    cargo_commit = re.fullmatch(r"0\.\d+\.\d+ \(([0-9a-f]{9,40}) (\d{4}-\d{2}-\d{2})\)", result["cargo"])
    if rust_release is None or cargo_commit is None:
        raise EvidenceError("official Rust stable manifest has unsupported tool version metadata")
    result["cargo_cli"] = f"{rust_release.group(1)} ({cargo_commit.group(1)[:9]} {cargo_commit.group(2)})"
    rustc_revision = re.fullmatch(r"\d+\.\d+\.\d+ \(([0-9a-f]{9,40}) (\d{4}-\d{2}-\d{2})\)", result["rustc"])
    rustc_section = re.search(r"(?ms)^\[pkg\.rustc\]\s*$\n(?P<body>.*?)(?=^\[|\Z)", manifest)
    rustc_commit = re.search(r'^git_commit_hash\s*=\s*"([0-9a-f]{40})"\s*$', rustc_section["body"], re.MULTILINE) if rustc_section else None
    component_commits = []
    for package in ("clippy-preview", "rustfmt-preview"):
        section = re.search(rf"(?ms)^\[pkg\.{package}\]\s*$\n(?P<body>.*?)(?=^\[|\Z)", manifest)
        commit = re.search(r'^git_commit_hash\s*=\s*"([0-9a-f]{40})"\s*$', section["body"], re.MULTILINE) if section else None
        component_commits.append(commit.group(1) if commit else None)
    clippy_version = re.fullmatch(r"\d+\.\d+\.\d+", result["clippy"])
    rustfmt_version = re.fullmatch(r"\d+\.\d+\.\d+", result["rustfmt"])
    if (rustc_revision is None or rustc_commit is None or clippy_version is None or rustfmt_version is None
            or rustc_revision.group(1) != rustc_commit.group(1)[:9]
            or component_commits != [rustc_commit.group(1), rustc_commit.group(1)]):
        raise EvidenceError("official Rust stable manifest has unsupported component version metadata")
    revision = f"{rustc_commit.group(1)[:10]} {rustc_revision.group(2)}"
    result["clippy_cli"] = f"{result['clippy']} ({revision})"
    result["rustfmt_cli"] = f"{result['rustfmt']}-stable ({revision})"
    return result


def read_release_manifest() -> tuple[str, dict[str, str]]:
    req = request.Request(
        RUST_RELEASE_MANIFEST_URL,
        headers={"Accept": "text/plain", "User-Agent": "katana-render-runtime-local-macos-evidence"},
    )
    try:
        with request.urlopen(req, timeout=15) as response:
            if response.geturl() != RUST_RELEASE_MANIFEST_URL:
                raise EvidenceError("official Rust manifest redirected to an untrusted URL")
            body = response.read(MAX_RUST_STABLE_MANIFEST_BYTES + 1)
        if not body or len(body) > MAX_RUST_STABLE_MANIFEST_BYTES:
            raise EvidenceError("official Rust stable manifest is empty or too large")
        manifest = body.decode("utf-8")
    except (error.URLError, error.HTTPError, TimeoutError, OSError, UnicodeDecodeError) as exc:
        raise EvidenceError("official Rust stable manifest is unavailable") from exc
    versions = parse_stable_manifest_versions(manifest)
    if versions["rustc"].split(" ", 1)[0] != SUPPORTED_RUST_RELEASE:
        raise EvidenceError("official Rust manifest does not match the CI toolchain")
    return manifest, versions


def fetch_stable_manifest_versions() -> dict[str, str]:
    _, versions = read_release_manifest()
    return versions


def parse_stable_rust_components(manifest: str) -> tuple[RustComponent, ...]:
    if tomllib is None:
        raise EvidenceError("Python TOML support is unavailable")
    try:
        document = tomllib.loads(manifest)
        date = document["date"]
        datetime.strptime(date, "%Y-%m-%d")
        packages = document["pkg"]
        release = packages["rustc"]["version"].split(" ", 1)[0]
        if re.fullmatch(r"\d+\.\d+\.\d+", release) is None:
            raise EvidenceError("official Rust release version is invalid")
        components = []
        for name, package in RUST_COMPONENT_PACKAGES.items():
            target = packages[package]["target"][RUST_HOST]
            url = target["xz_url"]
            digest = target["xz_hash"]
            filename = f"{RUST_COMPONENT_ARCHIVE_NAMES[name]}-{release}-{RUST_HOST}.tar.xz"
            expected_url = f"https://static.rust-lang.org/dist/{date}/{filename}"
            if url != expected_url or not is_sha256(digest):
                raise EvidenceError("official Rust component package identity is invalid")
            components.append(RustComponent(name, url, digest))
        if len({component.url for component in components}) != len(components):
            raise EvidenceError("official Rust component package URLs are ambiguous")
        return tuple(components)
    except (KeyError, TypeError, ValueError) as exc:
        raise EvidenceError("official Rust stable manifest component data is invalid") from exc
