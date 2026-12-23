from __future__ import annotations

from collections.abc import Callable
import copy
import json
import os
from pathlib import Path

from mac_fixture_api import EVIDENCE
from mac_fixture_bun import BUN_ARCHIVE_SHA256, BUN_ASSET_URL, BUN_BINARY_SHA256, BUN_RELEASE
import macos_analysis_tools
from mac_fixture_metadata import (
    BASE,
    HEAD,
    REPOSITORY,
    RUST_COMPONENT_DIGESTS,
    RUST_EXECUTABLE_DIGESTS,
    STABLE_RUST,
    fixture_host_tool_proof,
)


def valid_comment() -> dict[str, object]:
    analysis_tools = macos_analysis_tools.expected_analysis_tools(
        Path("/tmp/krr-local-macos-inputs-fixture"),
    )
    commands = [
        {
            "id": command_id,
            "argv": list(argv),
            "exit_code": 0,
            "duration_ms": 1,
            "log_sha256": "c" * 64,
        }
        for command_id, argv in EVIDENCE.COMMANDS
    ]
    payload = {
        "schema": EVIDENCE.SCHEMA,
        "repository": REPOSITORY,
        "pull_request": 7,
        "base_sha": BASE,
        "head_sha": HEAD,
        "workflow_sha256": "d" * 64,
        "scope_sha256": EVIDENCE.scope_digest("d" * 64),
        "completed_at": "2027-01-15T08:00:00Z",
        "platform": "macos-arm64",
        "tools": {
            "macos": "27.2.1", "architecture": "arm64", "rust_host": "aarch64-apple-darwin",
            "rustc": f"rustc {STABLE_RUST['rustc']}",
            "cargo": f"cargo {STABLE_RUST['cargo_cli']}", "java": 'openjdk version "25.0.5" 2026-10-20', "bun": "1.4.5",
            "clippy": f"clippy {STABLE_RUST['clippy_cli']}",
            "rustfmt": f"rustfmt {STABLE_RUST['rustfmt_cli']}",
            "java_home": "/Library/Java/JavaVirtualMachines/temurin-25.jdk/Contents/Home",
            "java_vendor": "Eclipse Adoptium",
            "just": "just 1.40.0", "graphviz": "dot - graphviz version 12.0.0",
            "just_path": "/tmp/krr-local-macos-inputs-fixture/trusted-just/just",
            "just_release": "1.40.0", "just_asset": "just-1.40.0-aarch64-apple-darwin.tar.gz",
            "just_asset_url": "https://github.com/casey/just/releases/download/1.40.0/just-1.40.0-aarch64-apple-darwin.tar.gz",
            "just_asset_sha256": "a" * 64, "just_binary_sha256": "b" * 64,
            "bun_release": EVIDENCE.BUN_RELEASE_TAG,
            "bun_asset": EVIDENCE.BUN_ASSET_NAME,
            "bun_asset_url": BUN_ASSET_URL,
            "bun_asset_sha256": BUN_ARCHIVE_SHA256,
            "bun_binary_sha256": BUN_BINARY_SHA256,
            "command_binding": json.dumps({
                "path": os.pathsep.join((
                    "/tmp/krr-local-macos-inputs-fixture/trusted-commands",
                    *EVIDENCE.SYSTEM_COMMAND_PATH,
                )),
                "path_policy": EVIDENCE.COMMAND_PATH_POLICY,
                "executables": {
                    name: [
                        "/tmp/krr-local-macos-inputs-fixture/trusted-just/just" if name == "just"
                        else "/opt/homebrew/bin/bun" if name in ("bun", "bunx")
                        else fixture_host_tool_proof().dot_path if name == "dot"
                        else "/Library/Java/JavaVirtualMachines/temurin-25.jdk/Contents/Home/bin/java" if name == "java"
                        else "/opt/homebrew/Cellar/node/26.15.0/bin/node" if name == "node"
                        else "/opt/homebrew/Cellar/imagemagick/7.1.2-38/bin/magick" if name == "magick"
                        else "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" if name == "chrome"
                        else analysis_tools[name][0] if name in analysis_tools else f"/trusted/{name}",
                        BUN_BINARY_SHA256 if name in ("bun", "bunx")
                        else fixture_host_tool_proof().graphviz_files[fixture_host_tool_proof().dot_path].value if name == "dot"
                        else fixture_host_tool_proof().java_files["bin/java"].value if name == "java"
                        else EVIDENCE.NEXTEST_BINARY_SHA256 if name == "cargo-nextest"
                        else analysis_tools[name][1] if name in analysis_tools else RUST_EXECUTABLE_DIGESTS.get(name, "c" * 64),
                    ]
                    for name in (*EVIDENCE.RUST_EXECUTABLE_PATHS, "rustup", "just", "cargo-nextest", "bun", "bunx",
                                 "dot", "bash", "python3", "java", "git", "source_git", "sw_vers", "uname", "node",
                                 "magick", "chrome", "uv", "uvx", "shellcheck")
                },
                "rust_components": RUST_COMPONENT_DIGESTS,
                "host_tool_provenance": EVIDENCE.TOOL_PROVENANCE.serialized_host_tool_proof(fixture_host_tool_proof()),
            }, sort_keys=True, separators=(",", ":")),
        },
        "commands": commands,
        "environment": EVIDENCE.SCOPE_PARAMETERS,
        "logs_sha256": "e" * 64,
    }
    return {
        "id": 41,
        "body": EVIDENCE.MARKER + "\n" + json.dumps(payload, separators=(",", ":")),
        "created_at": payload["completed_at"],
        "updated_at": payload["completed_at"],
        "author_association": "OWNER",
        "user": {"login": "owner"},
    }


def snapshots(
    comment: object, *, changed_second: bool = False, api_fail: bool = False,
    bun_release: object | None = None, bun_api_fail: bool = False,
) -> Callable[[str], object]:
    pr = {
        "number": 7,
        "state": "open",
        "base": {"sha": BASE, "ref": "master", "repo": {"full_name": REPOSITORY}},
        "head": {"sha": HEAD, "ref": "release/v1.2.3", "repo": {"full_name": REPOSITORY}},
    }
    repo = {"full_name": REPOSITORY, "owner": {"login": "owner"}}
    compare = {"merge_base_commit": {"sha": BASE}, "status": "ahead"}
    calls: dict[str, int] = {}

    def fetch(path: str) -> object:
        calls[path] = calls.get(path, 0) + 1
        if api_fail:
            raise RuntimeError("offline")
        if path == f"repos/{REPOSITORY}":
            return repo
        if path == f"repos/{REPOSITORY}/pulls/7":
            value = copy.deepcopy(pr)
            if changed_second and calls[path] == 2:
                head = value["head"]
                if isinstance(head, dict):
                    head["sha"] = "f" * 40
            return value
        if path == f"repos/{REPOSITORY}/compare/{BASE}...{HEAD}":
            return compare
        if path == f"repos/{EVIDENCE.JUST_RELEASE_REPOSITORY}/releases/latest":
            return {
                "tag_name": "1.40.0", "draft": False, "prerelease": False,
                "assets": [{
                    "name": "just-1.40.0-aarch64-apple-darwin.tar.gz",
                    "browser_download_url": "https://github.com/casey/just/releases/download/1.40.0/just-1.40.0-aarch64-apple-darwin.tar.gz",
                    "digest": "sha256:" + "a" * 64, "size": 123,
                }],
            }
        if path == f"repos/{EVIDENCE.BUN_RELEASE_REPOSITORY}/releases/tags/{EVIDENCE.BUN_RELEASE_TAG}":
            if bun_api_fail:
                raise RuntimeError("Bun release metadata unavailable")
            return copy.deepcopy(BUN_RELEASE if bun_release is None else bun_release)
        if path.startswith(f"repos/{REPOSITORY}/issues/7/comments?"):
            if isinstance(comment, list):
                return copy.deepcopy(comment)
            return [copy.deepcopy(comment)] if comment is not None else []
        raise AssertionError(f"unexpected API path {path}")

    return fetch
