from __future__ import annotations

from types import TracebackType
from typing import Literal
import io
import stat
import zipfile

from mac_fixture_api import EVIDENCE


BUN_BINARY = b"#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 1.4.5; else exit 0; fi\n"


def fixture_bun_archive(binary: bytes = BUN_BINARY) -> bytes:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as output:
        directory = zipfile.ZipInfo("bun-darwin-aarch64/")
        directory.external_attr = (stat.S_IFDIR | 0o755) << 16 | 0x10
        output.writestr(directory, b"")
        executable = zipfile.ZipInfo("bun-darwin-aarch64/bun")
        executable.external_attr = (stat.S_IFREG | 0o755) << 16
        output.writestr(executable, binary)
    return archive.getvalue()


BUN_ARCHIVE = fixture_bun_archive()
BUN_ARCHIVE_SHA256 = EVIDENCE.sha256_bytes(BUN_ARCHIVE)
BUN_BINARY_SHA256 = EVIDENCE.sha256_bytes(BUN_BINARY)
BUN_ASSET_URL = (
    f"https://github.com/{EVIDENCE.BUN_RELEASE_REPOSITORY}/releases/download/"
    f"{EVIDENCE.BUN_RELEASE_TAG}/{EVIDENCE.BUN_ASSET_NAME}"
)
BUN_RELEASE = {
    "tag_name": EVIDENCE.BUN_RELEASE_TAG,
    "draft": False,
    "prerelease": False,
    "assets": [{
        "name": EVIDENCE.BUN_ASSET_NAME,
        "browser_download_url": BUN_ASSET_URL,
        "digest": f"sha256:{BUN_ARCHIVE_SHA256}",
        "size": len(BUN_ARCHIVE),
    }],
}


def fixture_bun_binding() -> object:
    return EVIDENCE.BunBinding(
        EVIDENCE.BUN_RELEASE_TAG, EVIDENCE.BUN_ASSET_NAME, BUN_ASSET_URL,
        BUN_ARCHIVE_SHA256, BUN_BINARY_SHA256,
    )


class FixtureDownloadResponse:
    def __init__(self, archive: bytes = BUN_ARCHIVE, url: str = BUN_ASSET_URL) -> None:
        self.archive = archive
        self.url = url

    def __enter__(self) -> FixtureDownloadResponse:
        return self

    def __exit__(
        self,
        _type: type[BaseException] | None,
        _value: BaseException | None,
        _traceback: TracebackType | None,
    ) -> Literal[False]:
        return False

    def geturl(self) -> str:
        return self.url

    def read(self, _size: int = -1) -> bytes:
        return self.archive if _size < 0 else self.archive[:_size]
