from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
import local_macos_tool_provenance as TOOL_PROVENANCE
import os
import re
import stat
import subprocess

import macos_policy
from macos_official_sources import fetch_official_json
from macos_temurin import JAVA_LTS, JAVA_RELEASE_API, matches_java_lts
from macos_model import EvidenceError
from macos_policy import JAVA_VENDOR


def fetch_official_host_tool_proof(
    macos_version: str, *, github_get: Callable[[str], Any], java_dir: Path | None = None,
) -> TOOL_PROVENANCE.HostToolProof:
    def metadata(url: str) -> Any:
        # 認証済みAPIは固定のTemurin参照だけに使う。外部の配布サーバーへ資格情報を渡さない。
        if url == JAVA_RELEASE_API:
            return github_get(JAVA_RELEASE_API.removeprefix("https://api.github.com/"))
        return fetch_official_json(url)

    try:
        return TOOL_PROVENANCE.fetch_official_host_tool_proof(
            macos_version, fetch_json=metadata, java_dir=java_dir,
        )
    except TOOL_PROVENANCE.ProvenanceError as exc:
        raise EvidenceError("official native tool provenance is unavailable") from exc


def verify_installed_host_tools(
    proof: TOOL_PROVENANCE.HostToolProof, java_home: Path,
) -> None:
    try:
        TOOL_PROVENANCE.verify_installed_host_tools(proof, java_home)
    except TOOL_PROVENANCE.ProvenanceError as exc:
        raise EvidenceError("installed Graphviz or Temurin files do not match official artifacts") from exc


def macos_product_version() -> str:
    result = subprocess.run(
        ["/usr/bin/sw_vers", "-productVersion"], cwd=macos_policy.ROOT, check=True, text=True, capture_output=True,
    )
    version = result.stdout.strip()
    if not version:
        raise EvidenceError("macOS product version is unavailable")
    return version


def is_supported_macos(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"(?:26|27)\.\d+(?:\.\d+)?", value.strip()) is not None


def macos_major(value: object) -> int | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"([0-9]+)\.[0-9]+(?:\.[0-9]+)?", value.strip())
    return int(match.group(1)) if match is not None else None


def macos_proof_matches_host(proof_version: object, host_version: object) -> bool:
    proof_major, host_major = macos_major(proof_version), macos_major(host_version)
    return proof_major is not None and host_major is not None and proof_major in {host_major, host_major + 1}


def macos_bottle_tag(value: str) -> str:
    tags = {"26": "arm64_tahoe", "27": "arm64_golden_gate"}
    try:
        return tags[str(macos_major(value))]
    except KeyError as exc:
        raise EvidenceError("local proof requires macOS 26 or 27") from exc


def java_home_from_settings(output: str) -> str:
    if not matches_java_lts(output):
        raise EvidenceError(f"local proof requires Java {JAVA_LTS}, matching the macOS CI setup")
    java_vendor_from_settings(output)
    match = re.search(r"(?m)^\s*java\.home\s*=\s*(\S.*?)\s*$", output)
    if match is None:
        raise EvidenceError("Java runtime did not report java.home")
    home = Path(match.group(1)).expanduser()
    if not home.is_absolute() or not home.is_dir():
        raise EvidenceError("Java runtime reported an invalid java.home")
    return str(home.resolve())


def java_vendor_from_settings(output: str) -> str:
    vendors: list[str] = re.findall(r"(?m)^\s*java\.vendor\s*=\s*(.*?)\s*$", output)
    if vendors != [JAVA_VENDOR]:
        raise EvidenceError("local proof requires Temurin (Eclipse Adoptium), matching the macOS CI setup")
    return vendors[0]


def detect_java_home(environment: dict[str, str]) -> str:
    result = subprocess.run(
        ("java", "-XshowSettings:properties", "-version"), cwd=macos_policy.ROOT,
        env=environment, text=True, capture_output=True, check=True,
    )
    output = result.stdout + result.stderr
    home = java_home_from_settings(output)
    java = Path(home) / "bin/java"
    if not java.is_file():
        raise EvidenceError("validated Java home has no java executable")
    libjvm = (
        Path(home) / "lib/server/libjvm.dylib",
        Path(home) / "jre/lib/server/libjvm.dylib",
        Path(home) / "bin/server/libjvm.dylib",
    )
    if not any(candidate.is_file() for candidate in libjvm):
        raise EvidenceError("validated Java home has no PlantUML JVM library")
    explicit = subprocess.run(
        (str(java), "-XshowSettings:properties", "-version"), cwd=macos_policy.ROOT, env=environment,
        text=True, capture_output=True, check=True,
    )
    explicit_output = explicit.stdout + explicit.stderr
    if not matches_java_lts(explicit_output):
        raise EvidenceError(f"JAVA_HOME does not identify Java {JAVA_LTS}")
    if java_home_from_settings(explicit_output) != home:
        raise EvidenceError("JAVA_HOME does not identify the selected Java runtime")
    return home


def account_home() -> Path:
    try:
        import pwd

        home = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve(strict=True)
    except (KeyError, OSError) as exc:
        raise EvidenceError("OS account home is unavailable") from exc
    if not home.is_dir():
        raise EvidenceError("OS account home is invalid")
    return home


def trusted_executable(path: Path, roots: tuple[Path, ...]) -> Path:
    try:
        resolved = path.resolve(strict=True)
        metadata = resolved.stat()
    except OSError as exc:
        raise EvidenceError(f"trusted tool is unavailable: {path.name}") from exc
    if (not stat.S_ISREG(metadata.st_mode) or not os.access(resolved, os.X_OK)
            or not any(resolved == root or root in resolved.parents for root in roots)
            or macos_policy.ROOT == resolved or macos_policy.ROOT in resolved.parents):
        raise EvidenceError(f"tool is outside the trusted installation roots: {path.name}")
    return resolved


def assert_private_command_directory(directory: Path, expected_aliases: set[str]) -> None:
    try:
        metadata = directory.lstat()
        actual_aliases = {entry.name for entry in directory.iterdir()}
        if (directory.is_symlink() or not stat.S_ISDIR(metadata.st_mode)
                or metadata.st_uid != os.getuid()
                or stat.S_IMODE(metadata.st_mode) != 0o700
                or actual_aliases != expected_aliases):
            raise EvidenceError("isolated trusted command directory changed")
    except OSError as exc:
        raise EvidenceError("isolated trusted command directory is unavailable") from exc
