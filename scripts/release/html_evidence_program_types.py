from __future__ import annotations

import subprocess
import types
import weakref
from pathlib import Path
from collections.abc import Callable
from html_evidence_git import git
from html_evidence_types import GitQuery


_ProgramItems = tuple[tuple[str, str, int], ...]
_ProgramEndpoints = tuple[tuple[str, _ProgramItems], ...]
_ProgramCache = Callable[[str, str, _ProgramItems, _ProgramEndpoints, str | None], _ProgramItems]
_PROGRAM_CACHES: weakref.WeakKeyDictionary[types.FunctionType, _ProgramCache] = weakref.WeakKeyDictionary()


def _matches_ancestor(root: Path, ancestor: str, head: str, *, git_query: GitQuery | None) -> bool:
    try:
        return git(root, "merge-base", ancestor, head, git_query=git_query).strip() == ancestor
    except subprocess.CalledProcessError:
        return False
