from __future__ import annotations

from dataclasses import dataclass
import io
from pathlib import Path
import tarfile

from macos_model import EvidenceError, sha256_bytes
from macos_release_asset import download_archive


@dataclass(frozen=True)
class AnalysisArchive:
    url: str
    sha256: str
    directory: str
    binaries: tuple[tuple[str, str], ...]


ARCHIVES = (
    AnalysisArchive(
        "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-aarch64-apple-darwin.tar.gz",
        "9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1",
        "uv-aarch64-apple-darwin",
        (
            ("uv", "3442c0f9e86bdf9bbbe8f8d4cabf52162716644c322886ef75235bc216882f6a"),
            ("uvx", "d195582b4b546abbab781e136f5d2f87e739e2827d08e878e832921f82327ddc"),
        ),
    ),
    AnalysisArchive(
        "https://github.com/koalaman/shellcheck/releases/download/v0.12.0/shellcheck-v0.12.0.darwin.aarch64.tar.xz",
        "4ea9ce683eb2a3350fb87940161b0c2c15e5d98dff3f410860401c9c9664c11a",
        "shellcheck-v0.12.0",
        (("shellcheck", "ef0bab89fa35e41211ebbca73777ccfec91031cd117dab0b3749d0bef922d034"),),
    ),
)


def expected_analysis_tools(destination: Path) -> dict[str, tuple[str, str]]:
    return {
        name: (str(destination / "trusted-analysis" / name), digest)
        for spec in ARCHIVES for name, digest in spec.binaries
    }


def checked_binaries(spec: AnalysisArchive, payload: bytes) -> dict[str, bytes]:
    if sha256_bytes(payload) != spec.sha256:
        raise EvidenceError(f"analysis archive digest mismatch: {spec.directory}")
    result = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:*") as archive:
            members = archive.getmembers()
            for name, digest in spec.binaries:
                selected = [m for m in members if m.name == f"{spec.directory}/{name}"]
                if len(selected) != 1 or not selected[0].isfile() or not 0 < selected[0].size <= 64 * 1024 * 1024:
                    raise EvidenceError(f"invalid analysis tool entry: {name}")
                stream = archive.extractfile(selected[0])
                if stream is None:
                    raise EvidenceError(f"missing analysis tool: {name}")
                binary = stream.read()
                if len(binary) != selected[0].size or sha256_bytes(binary) != digest:
                    raise EvidenceError(f"analysis tool digest mismatch: {name}")
                result[name] = binary
    except (OSError, tarfile.TarError, EOFError) as exc:
        raise EvidenceError(f"invalid archive: {spec.directory}") from exc
    return result


def install_analysis_tools(destination: Path) -> dict[str, tuple[str, str]]:
    # uvx は同じディレクトリの uv を起動する。両方とも検証済みの配布物から配置する。
    directory = destination / "trusted-analysis"
    directory.mkdir(mode=0o700)
    for spec in ARCHIVES:
        binaries = checked_binaries(spec, download_archive(spec.url))
        for name, binary in binaries.items():
            executable = directory / name
            with executable.open("xb") as output:
                output.write(binary)
            executable.chmod(0o700)
    return expected_analysis_tools(destination)
