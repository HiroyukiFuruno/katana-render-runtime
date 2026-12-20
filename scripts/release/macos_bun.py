from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib import error
from urllib import parse
from urllib import request
import io
import re
import stat
import zipfile

import macos_github
from macos_model import BunBinding, EvidenceError, sha256_bytes
from macos_policy import (
    BUN_ASSET_NAME,
    BUN_RELEASE_REPOSITORY,
    BUN_RELEASE_TAG,
    MAX_BUN_ASSET_BYTES,
    MAX_BUN_BINARY_BYTES,
)


def validate_bun_release_metadata(value: Any) -> dict[str, str]:
    if (
        not isinstance(value, dict)
        or value.get("tag_name") != BUN_RELEASE_TAG
        or value.get("draft") is not False
        or value.get("prerelease") is not False
        or not isinstance(value.get("assets"), list)
    ):
        raise EvidenceError("official Bun release metadata is invalid")
    asset_name = BUN_ASSET_NAME
    asset_url = (
        f"https://github.com/{BUN_RELEASE_REPOSITORY}/releases/download/"
        f"{BUN_RELEASE_TAG}/{asset_name}"
    )
    matches = [
        asset for asset in value["assets"]
        if isinstance(asset, dict) and asset.get("name") == asset_name
    ]
    if len(matches) != 1:
        raise EvidenceError("official Bun Apple Silicon asset is missing or ambiguous")
    asset = matches[0]
    digest, size = asset.get("digest"), asset.get("size")
    if (
        asset.get("browser_download_url") != asset_url
        or not isinstance(digest, str)
        or re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None
        or type(size) is not int
        or size < 1
        or size > MAX_BUN_ASSET_BYTES
    ):
        raise EvidenceError("official Bun asset metadata is invalid")
    return {
        "tag": BUN_RELEASE_TAG,
        "asset": asset_name,
        "url": asset_url,
        "sha256": digest.removeprefix("sha256:"),
        "size": str(size),
    }


def materialize_trusted_bun(release: Any, archive: bytes) -> BunBinding:
    metadata = validate_bun_release_metadata(release)
    if (
        len(archive) != int(metadata["size"])
        or sha256_bytes(archive) != metadata["sha256"]
    ):
        raise EvidenceError("official Bun asset digest does not match downloaded bytes")

    binary_path = "bun-darwin-aarch64/bun"
    directory_path = "bun-darwin-aarch64/"
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            members = bundle.infolist()
            if len(members) != 2 or {member.filename for member in members} != {
                directory_path, binary_path,
            }:
                raise EvidenceError("official Bun archive entries are invalid")
            binary_member = next(member for member in members if member.filename == binary_path)
            directory_member = next(member for member in members if member.filename == directory_path)
            binary_mode = binary_member.external_attr >> 16
            directory_mode = directory_member.external_attr >> 16
            if (
                not stat.S_ISREG(binary_mode)
                or not directory_member.is_dir()
                or not stat.S_ISDIR(directory_mode)
                or binary_member.flag_bits & 1
                or binary_member.file_size < 1
                or binary_member.file_size > MAX_BUN_BINARY_BYTES
                or binary_member.compress_size > MAX_BUN_ASSET_BYTES
                or binary_member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
            ):
                raise EvidenceError("official Bun archive binary metadata is invalid")
            with bundle.open(binary_member) as stream:
                binary = stream.read(MAX_BUN_BINARY_BYTES + 1)
    except EvidenceError:
        raise
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError) as exc:
        raise EvidenceError("official Bun archive is invalid") from exc
    if len(binary) != binary_member.file_size:
        raise EvidenceError("official Bun archive binary is truncated")
    return BunBinding(
        release_tag=metadata["tag"],
        asset_name=metadata["asset"],
        asset_url=metadata["url"],
        asset_sha256=metadata["sha256"],
        binary_sha256=sha256_bytes(binary),
    )


def download_bun_asset(metadata: dict[str, str]) -> bytes:
    try:
        req = request.Request(
            metadata["url"],
            headers={"Accept": "application/octet-stream", "User-Agent": "katana-render-runtime-local-macos-evidence"},
        )
        with request.urlopen(req, timeout=60) as response:
            final_host = parse.urlparse(response.geturl()).hostname
            if final_host not in {
                "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
            }:
                raise EvidenceError("official Bun asset redirected to an untrusted host")
            archive = response.read(MAX_BUN_ASSET_BYTES + 1)
    except EvidenceError:
        raise
    except (error.URLError, error.HTTPError, TimeoutError, OSError) as exc:
        raise EvidenceError("official Bun asset download failed") from exc
    if not isinstance(archive, bytes) or len(archive) > MAX_BUN_ASSET_BYTES:
        raise EvidenceError("official Bun asset exceeds its size limit")
    return archive


def download_trusted_bun(token: str) -> BunBinding:
    release = macos_github.api_request(
        token, "GET", f"repos/{BUN_RELEASE_REPOSITORY}/releases/tags/{BUN_RELEASE_TAG}"
    )
    metadata = validate_bun_release_metadata(release)
    return materialize_trusted_bun(release, download_bun_asset(metadata))


def assert_official_bun_binary(path: Path, expected_sha256: str) -> None:
    try:
        if sha256_bytes(path.read_bytes()) != expected_sha256:
            raise EvidenceError("Homebrew Bun binary does not match the official Bun release")
    except OSError as exc:
        raise EvidenceError("Homebrew Bun binary is unavailable") from exc
