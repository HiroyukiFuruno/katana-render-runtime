from __future__ import annotations

from pathlib import Path
from pathlib import PurePosixPath
from typing import Any
from urllib import error
from urllib import parse
from urllib import request
import io
import re
import subprocess
import tarfile

import macos_github
from macos_model import EvidenceError, JustBinding, sha256_bytes
from macos_policy import (
    JUST_RELEASE_REPOSITORY,
    MAX_JUST_ARCHIVE_CONTENT_BYTES,
    MAX_JUST_ARCHIVE_ENTRIES,
    MAX_JUST_ASSET_BYTES,
    MAX_JUST_BINARY_BYTES,
)


def materialize_trusted_just(
    release: Any, archive: bytes, destination: Path, environment: dict[str, str],
) -> JustBinding:
    if not isinstance(release, dict):
        raise EvidenceError("official just release metadata is invalid")
    tag = release.get("tag_name")
    if (not isinstance(tag, str) or re.fullmatch(r"\d+\.\d+\.\d+", tag) is None
            or release.get("draft") is not False or release.get("prerelease") is not False):
        raise EvidenceError("official just release identity is invalid")
    asset_name = f"just-{tag}-aarch64-apple-darwin.tar.gz"
    asset_url = f"https://github.com/{JUST_RELEASE_REPOSITORY}/releases/download/{tag}/{asset_name}"
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise EvidenceError("official just release assets are missing")
    matches = [asset for asset in assets if isinstance(asset, dict) and asset.get("name") == asset_name]
    if len(matches) != 1:
        raise EvidenceError("official release asset is missing or ambiguous")
    asset = matches[0]
    digest = asset.get("digest")
    size = asset.get("size")
    if (asset.get("browser_download_url") != asset_url
            or not isinstance(digest, str) or re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None
            or type(size) is not int or size < 1 or size > MAX_JUST_ASSET_BYTES
            or len(archive) != size):
        raise EvidenceError("official release asset metadata is invalid")
    asset_sha256 = sha256_bytes(archive)
    if digest != f"sha256:{asset_sha256}":
        raise EvidenceError("official just asset digest does not match the downloaded bytes")
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as bundle:
            members = bundle.getmembers()
            if not members or len(members) > MAX_JUST_ARCHIVE_ENTRIES:
                raise EvidenceError("official just archive entry count is invalid")
            total_size = 0
            just_members = []
            names = set()
            for item in members:
                member_path = PurePosixPath(item.name)
                if (not item.name or member_path.is_absolute() or ".." in member_path.parts
                        or member_path.as_posix() != item.name
                        or item.name in names or not (item.isfile() or item.isdir())):
                    raise EvidenceError("official just archive contains an unsafe member")
                names.add(item.name)
                if item.isfile():
                    if item.size < 0 or item.size > MAX_JUST_BINARY_BYTES:
                        raise EvidenceError("official just archive member size is invalid")
                    total_size += item.size
                    if item.name == "just":
                        just_members.append(item)
            if total_size > MAX_JUST_ARCHIVE_CONTENT_BYTES or len(just_members) != 1:
                raise EvidenceError("official just archive does not contain one regular just binary")
            member = just_members[0]
            if member.size < 1 or member.size > MAX_JUST_BINARY_BYTES:
                raise EvidenceError("official just binary size is invalid")
            stream = bundle.extractfile(member)
            if stream is None:
                raise EvidenceError("official just binary cannot be read")
            binary = stream.read(MAX_JUST_BINARY_BYTES + 1)
    except (OSError, tarfile.TarError) as exc:
        raise EvidenceError("official just archive is invalid") from exc
    if len(binary) != member.size:
        raise EvidenceError("official just binary is truncated")

    tool_directory = destination / "trusted-just"
    destination.mkdir(parents=True, exist_ok=True)
    tool_directory.mkdir(mode=0o700)
    executable = tool_directory / "just"
    executable.write_bytes(binary)
    executable.chmod(0o700)
    result = subprocess.run(
        [str(executable), "--version"], env=environment,
        text=True, capture_output=True, check=True,
    )
    versions = (result.stdout + result.stderr).strip().splitlines()
    expected_version = f"just {tag}"
    if versions != [expected_version]:
        raise EvidenceError("official just binary version does not match its release tag")
    return JustBinding(
        path=executable.resolve(), version=expected_version, release_tag=tag,
        asset_name=asset_name, asset_url=asset_url, asset_sha256=asset_sha256,
        binary_sha256=sha256_bytes(binary),
    )


def download_trusted_just(
    token: str, destination: Path, environment: dict[str, str],
) -> JustBinding:
    release = macos_github.api_request(token, "GET", f"repos/{JUST_RELEASE_REPOSITORY}/releases/latest")
    if not isinstance(release, dict) or not isinstance(release.get("assets"), list):
        raise EvidenceError("official just release metadata is invalid")
    tag = release.get("tag_name")
    if not isinstance(tag, str) or re.fullmatch(r"\d+\.\d+\.\d+", tag) is None:
        raise EvidenceError("official just release tag is invalid")
    asset_name = f"just-{tag}-aarch64-apple-darwin.tar.gz"
    matches = [asset for asset in release["assets"] if isinstance(asset, dict) and asset.get("name") == asset_name]
    if len(matches) != 1:
        raise EvidenceError("official just Apple Silicon release asset is missing or ambiguous")
    asset = matches[0]
    asset_url = f"https://github.com/{JUST_RELEASE_REPOSITORY}/releases/download/{tag}/{asset_name}"
    if asset.get("browser_download_url") != asset_url:
        raise EvidenceError("official just asset URL is invalid")
    try:
        req = request.Request(asset_url, headers={"Accept": "application/octet-stream", "User-Agent": "katana-render-runtime-local-macos-evidence"})
        with request.urlopen(req, timeout=60) as response:
            final_url = response.geturl()
            final_host = parse.urlparse(final_url).hostname
            if final_host not in {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}:
                raise EvidenceError("official just asset redirected to an untrusted host")
            archive = response.read(MAX_JUST_ASSET_BYTES + 1)
    except EvidenceError:
        raise
    except (error.URLError, error.HTTPError, TimeoutError, OSError) as exc:
        raise EvidenceError("official just asset download failed") from exc
    if len(archive) > MAX_JUST_ASSET_BYTES:
        raise EvidenceError("official just asset exceeds its size limit")
    return materialize_trusted_just(release, archive, destination, environment)


def validate_just_release_metadata(value: Any) -> dict[str, str]:
    if (not isinstance(value, dict) or not isinstance(value.get("tag_name"), str)
            or re.fullmatch(r"\d+\.\d+\.\d+", value["tag_name"]) is None
            or value.get("draft") is not False or value.get("prerelease") is not False
            or not isinstance(value.get("assets"), list)):
        raise EvidenceError("official just latest release metadata is invalid")
    tag = value["tag_name"]
    asset_name = f"just-{tag}-aarch64-apple-darwin.tar.gz"
    assets = [asset for asset in value["assets"] if isinstance(asset, dict) and asset.get("name") == asset_name]
    if len(assets) != 1:
        raise EvidenceError("official just latest Apple Silicon asset is missing or ambiguous")
    asset = assets[0]
    digest = asset.get("digest")
    size = asset.get("size")
    asset_url = f"https://github.com/{JUST_RELEASE_REPOSITORY}/releases/download/{tag}/{asset_name}"
    if (asset.get("browser_download_url") != asset_url
            or not isinstance(digest, str) or re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None
            or type(size) is not int or size < 1 or size > MAX_JUST_ASSET_BYTES):
        raise EvidenceError("official just latest asset identity is invalid")
    return {"tag": tag, "asset": asset_name, "url": asset_url, "sha256": digest.removeprefix("sha256:")}
