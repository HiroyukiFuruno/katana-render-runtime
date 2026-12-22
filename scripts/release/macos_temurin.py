"""Select the current Temurin LTS for both collection and receipt verification."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
import re
import tarfile
from typing import Any
from urllib import parse

from macos_tool_model import MAX_ARCHIVE_BYTES, ProvenanceError

JAVA_LTS = 25
_REPOSITORY = f"adoptium/temurin{JAVA_LTS}-binaries"
JAVA_RELEASE_API = f"https://api.github.com/repos/{_REPOSITORY}/releases/latest"
_TAG = re.compile(rf"jdk-{JAVA_LTS}\.\d+\.\d+(?:\.\d+)?\+\d+")
_PREFIX = f"OpenJDK{JAVA_LTS}U-jdk_aarch64_mac_hotspot_"


def matches_java_lts(value: object) -> bool:
    return isinstance(value, str) and re.search(
        rf'\bversion\s+["\']?{JAVA_LTS}(?:[.+"\'\s]|$)', value, re.IGNORECASE
    ) is not None


def matches_release(tag: object, asset: object, url: object) -> bool:
    if not isinstance(tag, str) or _TAG.fullmatch(tag) is None:
        return False
    version = tag.removeprefix("jdk-").replace("+", "_")
    name = f"{_PREFIX}{version}.tar.gz"
    download = f"https://github.com/{_REPOSITORY}/releases/download/{parse.quote(tag, safe='')}/{name}"
    return asset == name and url == download


def _java_release(value: Any) -> dict[str, str]:
    if (not isinstance(value, dict) or value.get("draft") is not False or value.get("prerelease") is not False
            or not isinstance(value.get("tag_name"), str) or _TAG.fullmatch(value["tag_name"]) is None
            or not isinstance(value.get("assets"), list)):
        raise ProvenanceError(f"official Temurin {JAVA_LTS} release metadata is unsupported")
    matches = [item for item in value["assets"] if isinstance(item, dict)
               and isinstance(item.get("name"), str)
               and re.fullmatch(_PREFIX + r"[0-9]+(?:\.[0-9]+){2,3}_[0-9]+\.tar\.gz", item["name"])]
    if len(matches) != 1:
        raise ProvenanceError("official Temurin native JDK asset is ambiguous")
    asset = matches[0]
    digest = asset.get("digest")
    if (not matches_release(value["tag_name"], asset["name"], asset.get("browser_download_url"))
            or not isinstance(digest, str) or re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None
            or type(asset.get("size")) is not int or not 0 < asset["size"] <= MAX_ARCHIVE_BYTES):
        raise ProvenanceError("official Temurin native JDK digest or URL is invalid")
    return {"release": value["tag_name"], "asset": asset["name"], "url": asset["browser_download_url"],
            "sha256": digest.removeprefix("sha256:")}


def install_authenticated_java(archive: bytes, identity: dict[str, str], destination: Path) -> None:
    # 検証済みの同じアーカイブを一時領域だけに展開し、システムの既定JDKには触れない。
    if (not matches_release(identity["release"], identity["asset"], identity["url"])
            or hashlib.sha256(archive).hexdigest() != identity["sha256"]):
        raise ProvenanceError("Temurin archive does not match its verified release")
    destination.mkdir(mode=0o700)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as bundle:
        bundle.extractall(destination, filter="data")
    home = destination.resolve(strict=True) / identity["release"] / "Contents/Home"
    if home.resolve(strict=True) != home or not home.is_dir():
        raise ProvenanceError("authenticated Temurin bundle has an unexpected Java home")
