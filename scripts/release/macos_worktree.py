from __future__ import annotations

import hashlib
import os
import platform
import shutil
import stat
import subprocess

import macos_policy
from macos_model import EvidenceError, sha256_bytes


def clean_existing_node_modules() -> None:
    node_modules = macos_policy.ROOT / "node_modules"
    try:
        mode = node_modules.lstat().st_mode
    except FileNotFoundError:
        return
    try:
        if stat.S_ISDIR(mode) and not stat.S_ISLNK(mode):
            shutil.rmtree(node_modules)
        else:
            node_modules.unlink()
    except OSError as exc:
        raise EvidenceError("cannot remove ignored node_modules before dependency install") from exc


def reject_git_replace_refs() -> None:
    environment = dict(os.environ)
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    ref_bases = {"refs/replace/"}
    configured_base = environment.get("GIT_REPLACE_REF_BASE")
    if configured_base:
        ref_bases.add(configured_base.rstrip("/") + "/")
    for ref_base in ref_bases:
        result = subprocess.run(
            [git_program(), "--no-replace-objects", "for-each-ref", "--format=%(refname)", ref_base],
            cwd=macos_policy.ROOT, check=True, text=True, capture_output=True, env=environment,
        )
        if result.stdout.strip():
            raise EvidenceError("Git replacement refs invalidate local proof")


def run_git(*args: str) -> str:
    reject_git_replace_refs()
    environment = dict(os.environ)
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    result = subprocess.run(
        [git_program(), "--no-replace-objects", *args], cwd=macos_policy.ROOT, check=True, text=True,
        capture_output=True, env=environment,
    )
    return result.stdout.strip()


def git_program() -> str:
    return "/usr/bin/git" if platform.system() == "Darwin" else "git"


def git_status() -> str:
    return run_git("status", "--porcelain", "--untracked-files=all")


def require_standard_index_flags() -> None:
    # WHY: Git status は assume-unchanged と skip-worktree の変更を隠す。
    entries = run_git("ls-files", "-v", "-z").split("\0")
    if any(entry and entry[0] != "H" for entry in entries):
        raise EvidenceError("nonstandard Git index flags invalidate local proof")


def head_worktree_bytes_digest(expected_head: str) -> str:
    object_format = run_git("rev-parse", "--show-object-format")
    if object_format not in {"sha1", "sha256"}:
        raise EvidenceError("unsupported Git object format")
    try:
        reject_git_replace_refs()
        environment = dict(os.environ)
        environment["GIT_NO_REPLACE_OBJECTS"] = "1"
        tree = subprocess.run(
            [git_program(), "--no-replace-objects", "ls-tree", "-r", "-z", "--full-tree", expected_head],
            cwd=macos_policy.ROOT, check=True, capture_output=True,
            env=environment,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise EvidenceError("cannot read tracked HEAD tree") from exc
    records: list[bytes] = []
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        try:
            metadata, name = entry.split(b"\t", 1)
            mode_bytes, kind, object_id = metadata.split(b" ", 2)
            mode = mode_bytes.decode("ascii")
        except (ValueError, UnicodeDecodeError) as exc:
            raise EvidenceError("HEAD tree entry is malformed") from exc
        if mode == "160000" or kind != b"blob" or mode not in {"100644", "100755", "120000"}:
            raise EvidenceError("tracked gitlinks or unsupported tracked file types invalidate local proof")
        path = macos_policy.ROOT / os.fsdecode(name)
        try:
            file_mode = path.lstat().st_mode
            if stat.S_ISLNK(file_mode):
                working_mode = "120000"
                working_bytes = os.fsencode(os.readlink(path))
            elif stat.S_ISREG(file_mode):
                working_mode = "100755" if file_mode & stat.S_IXUSR else "100644"
                working_bytes = path.read_bytes()
            else:
                raise EvidenceError(f"unsupported tracked worktree entry: {os.fsdecode(name)}")
        except OSError as exc:
            raise EvidenceError(f"tracked worktree entry is unavailable: {os.fsdecode(name)}") from exc
        digest = hashlib.new(object_format)
        digest.update(f"blob {len(working_bytes)}\0".encode("ascii"))
        digest.update(working_bytes)
        if working_mode != mode or digest.hexdigest().encode("ascii") != object_id:
            raise EvidenceError(f"tracked worktree bytes differ from HEAD: {os.fsdecode(name)}")
        records.append(mode_bytes + b" " + object_id + b"\t" + name + b"\0")
    if run_git("rev-parse", "HEAD") != expected_head:
        raise EvidenceError("HEAD changed while checking tracked worktree bytes")
    return sha256_bytes(b"".join(records))
