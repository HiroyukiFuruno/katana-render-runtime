"""Read the pre-split Rust source fixture from one immutable Git commit."""

from __future__ import annotations

import io
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

BASE = "805d199265c015b515af11f3e5db640a59203d04"
FIXTURE = "crates/kdr-linter/tests/support/pre_split_fixture.rs"
ROOT_PREFIX = "crates/katana-render-runtime/src/"


def git(*args: str, cwd: Path, data: bytes | None = None) -> bytes:
    return subprocess.check_output(
        ["git", "--no-replace-objects", "--literal-pathspecs", *args], cwd=cwd, input=data
    )


def input_paths(root: Path) -> tuple[str, ...]:
    source = (root / FIXTURE).read_text(encoding="utf-8")
    if f'const BASE: &str = "{BASE}";' not in source:
        raise ValueError("pre-split BASE disagrees with the Rust parser fixture")
    match = re.search(r"const INPUTS: &\[&str\] = &\[(.*?)\];", source, re.S)
    if not match:
        raise ValueError("pre-split INPUTS declaration is missing")
    paths = tuple(re.findall(r'"([^"\\]+)"', match.group(1)))
    rust = tuple(
        path for path in paths if validate_member(path).suffix in {"", ".rs"}
    )
    if not rust or any(not path.startswith(ROOT_PREFIX) for path in rust):
        raise ValueError("invalid pre-split Rust fixture selection")
    return rust


def validate_member(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts or name != path.as_posix():
        raise ValueError(f"unsafe archive path: {name}")
    return path


def collect(root: Path) -> dict[str, str]:
    if git("rev-parse", "--verify", f"{BASE}^{{commit}}", cwd=root).decode().strip() != BASE:
        raise ValueError("pre-split base commit does not resolve exactly")
    requested = input_paths(root)
    tree = git("ls-tree", "-rz", BASE, "--", *requested, cwd=root)
    blobs: dict[str, str] = {}
    for row in tree.decode().split("\0"):
        if not row:
            continue
        meta, path = row.split("\t", 1)
        if validate_member(path).suffix != ".rs":
            continue
        mode, kind, oid = meta.split()
        if mode not in {"100644", "100755"} or kind != "blob" or path in blobs:
            raise ValueError(f"unsafe pre-split Rust input: {path}")
        blobs[path] = oid
    for path in requested:
        if path not in blobs and not any(name.startswith(f"{path}/") for name in blobs):
            raise ValueError(f"missing pre-split Rust input: {path}")
    data = "".join(f"{oid}\n" for oid in blobs.values()).encode("ascii")
    stream = io.BytesIO(git("cat-file", "--batch", data=data, cwd=root))
    values: dict[str, str] = {}
    for path, oid in blobs.items():
        actual, kind, size = stream.readline().decode("ascii").split()
        if actual != oid or kind != "blob":
            raise ValueError(f"unexpected pre-split object: {path}")
        body = stream.read(int(size))
        if len(body) != int(size) or stream.read(1) != b"\n":
            raise ValueError(f"truncated pre-split object: {path}")
        values[path] = body.decode("utf-8")
    if stream.read(1):
        raise ValueError("unexpected trailing Git objects")
    return values


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    json.dump(collect(root), sys.stdout, ensure_ascii=False, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
