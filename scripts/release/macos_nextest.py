from __future__ import annotations

from pathlib import Path
from urllib import error
from urllib import parse
from urllib import request
import io
import tarfile

import macos_policy
from macos_model import EvidenceError, sha256_bytes
from macos_policy import NEXTEST_URL


def materialize_trusted_nextest(archive: bytes, destination: Path) -> Path:
    if len(archive) > 32 * 1024 * 1024 or sha256_bytes(archive) != macos_policy.NEXTEST_ARCHIVE_SHA256:
        raise EvidenceError("official nextest archive digest is invalid")
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as bundle:
            members = bundle.getmembers()
            if (len(members) != 1 or members[0].name != "cargo-nextest"
                    or not members[0].isfile() or not 0 < members[0].size <= 64 * 1024 * 1024):
                raise EvidenceError("official nextest archive entries are invalid")
            stream = bundle.extractfile(members[0])
            if stream is None:
                raise EvidenceError("official nextest binary is missing")
            binary = stream.read(64 * 1024 * 1024 + 1)
            if len(binary) != members[0].size or sha256_bytes(binary) != macos_policy.NEXTEST_BINARY_SHA256:
                raise EvidenceError("official nextest binary digest is invalid")
    except (OSError, tarfile.TarError) as exc:
        raise EvidenceError("official nextest archive is invalid") from exc
    directory = destination / "trusted-nextest"
    directory.mkdir(mode=0o700)
    executable = directory / "cargo-nextest"
    executable.write_bytes(binary)
    executable.chmod(0o700)
    return executable.resolve(strict=True)


def download_trusted_nextest(destination: Path) -> Path:
    try:
        req = request.Request(NEXTEST_URL, headers={"Accept": "application/octet-stream", "User-Agent": "katana-render-runtime-local-macos-evidence"})
        with request.urlopen(req, timeout=60) as response:
            if parse.urlparse(response.geturl()).hostname not in {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}:
                raise EvidenceError("official nextest asset redirected to an untrusted host")
            archive = response.read(32 * 1024 * 1024 + 1)
    except (error.URLError, error.HTTPError, TimeoutError, OSError) as exc:
        raise EvidenceError("official nextest asset download failed") from exc
    return materialize_trusted_nextest(archive, destination)
