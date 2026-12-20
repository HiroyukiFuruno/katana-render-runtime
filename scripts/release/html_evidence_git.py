from __future__ import annotations

import os
import subprocess
from pathlib import Path
from collections.abc import Sequence
from html_evidence_types import GitQuery, SourceRecords
from html_evidence_values import _integer, _objects, _text, digest, require


def _git_output(root: Path, args: Sequence[str], *, git_query: GitQuery | None,
                input_bytes: bytes | None = None, text: bool = False) -> str | bytes:
    if git_query is not None:
        output = git_query(root, args, input_bytes, text)
    else:
        command = ["git", "-C", str(root), *args]
        if input_bytes is None:
            output = subprocess.check_output(command, text=text)
        else:
            output = subprocess.check_output(command, input=input_bytes, text=text)
    if text:
        require(isinstance(output, str), "Git text query returned binary output")
    else:
        require(isinstance(output, bytes), "Git binary query returned text output")
    return output


def git(root: Path, *args: str, git_query: GitQuery | None = None) -> str:
    output = _git_output(root, args, git_query=git_query, text=True)
    if not isinstance(output, str):
        raise ValueError("Git text query returned binary output")
    return output


def records_map(rows: object) -> SourceRecords:
    result: SourceRecords = {}
    for row in _objects(rows, "source records"):
        key = _text(row["path"], "source path")
        require(isinstance(key, str) and key not in result, "duplicate source path")
        checksum = _text(row["sha256"], "source SHA256")
        digest(checksum)
        size = _integer(row["size"], "source size")
        require(size >= 0, "invalid source size")
        result[key] = (checksum, size)
    return result


def require_no_git_replacements(root: Path, *, git_query: GitQuery | None = None) -> None:
    """置換参照でGitの解釈が変わるため、証跡の検証では使用を認めない。"""
    require(os.environ.get("GIT_REPLACE_REF_BASE") in (None, "refs/replace/"),
            "Git replacement ref base is not supported")
    refs = git(root, "for-each-ref", "--format=%(refname)", "refs/replace/", git_query=git_query)
    require(not refs.strip(), "Git replacement refs invalidate performance evidence")
