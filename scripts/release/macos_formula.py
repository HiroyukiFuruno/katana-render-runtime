from __future__ import annotations

import re
from typing import Any

from macos_tool_model import CELLAR, ProvenanceError

NAME_RE = re.compile(r"[a-z0-9][a-z0-9+@._-]{0,79}\Z")
VERSION_RE = re.compile(r"[0-9][A-Za-z0-9.+_-]{0,79}\Z")
SHA_RE = re.compile(r"[0-9a-f]{64}\Z")


def _name(value: Any) -> str:
    if not isinstance(value, str) or NAME_RE.fullmatch(value) is None:
        raise ProvenanceError("Homebrew formula name is unsupported")
    return value


def _names(value: Any) -> list[str]:
    if not isinstance(value, list):
        raise ProvenanceError("Homebrew runtime dependency metadata is unsupported")
    names = [_name(item) for item in value]
    if len(names) != len(set(names)):
        raise ProvenanceError("Homebrew runtime dependency metadata is ambiguous")
    return names


def _formula(value: Any, name: str, tag: str) -> tuple[dict[str, Any], list[str]]:
    if not isinstance(value, dict) or value.get("name") != name or value.get("full_name") != name:
        raise ProvenanceError("Homebrew formula identity does not match the official request")
    versions = value.get("versions")
    revision = value.get("revision")
    if (not isinstance(versions, dict) or not isinstance(versions.get("stable"), str)
            or VERSION_RE.fullmatch(versions["stable"]) is None
            or type(revision) is not int or revision < 0 or revision > 100_000):
        raise ProvenanceError("Homebrew stable version metadata is unsupported")
    version = versions["stable"] + (f"_{revision}" if revision else "")
    deps = _names(value.get("dependencies")) + _names(value.get("recommended_dependencies", []))
    if len(deps) != len(set(deps)):
        raise ProvenanceError("Homebrew dependency classes overlap")
    runtime = value.get("runtime_dependencies")
    if runtime is not None:
        if not isinstance(runtime, list):
            raise ProvenanceError("Homebrew runtime dependency metadata is unsupported")
        direct: list[str] = []
        for item in runtime:
            if (not isinstance(item, dict) or type(item.get("declared_directly")) is not bool
                    or not isinstance(item.get("version"), str)
                    or VERSION_RE.fullmatch(item["version"]) is None):
                raise ProvenanceError("Homebrew runtime dependency entry is unsupported")
            dep = _name(item.get("full_name"))
            if item["declared_directly"]:
                direct.append(dep)
        if set(direct) != set(deps) or len(direct) != len(set(direct)):
            raise ProvenanceError("Homebrew runtime dependency metadata is inconsistent")
    try:
        stable = value["bottle"]["stable"]
        bottle_files = stable["files"]
        selected_tag = tag if tag in bottle_files else "all"
        selected = bottle_files[selected_tag]
    except (KeyError, TypeError) as exc:
        raise ProvenanceError("native macOS bottle is unavailable") from exc
    if (not isinstance(stable, dict) or stable.get("root_url") != "https://ghcr.io/v2/homebrew/core"
            or not isinstance(selected, dict) or not isinstance(selected.get("sha256"), str)
            or SHA_RE.fullmatch(selected["sha256"]) is None
            or selected.get("cellar") not in {CELLAR, ":any", ":any_skip_relocation"}):
        raise ProvenanceError("Homebrew bottle metadata is unsupported")
    expected_url = f"https://ghcr.io/v2/homebrew/core/{name.replace('@', '/')}/blobs/sha256:{selected['sha256']}"
    if selected.get("url") != expected_url:
        raise ProvenanceError("Homebrew bottle URL does not match its official digest")
    return {"name": name, "version": version, "bottle_tag": selected_tag, "url": expected_url,
            "sha256": selected["sha256"]}, deps
