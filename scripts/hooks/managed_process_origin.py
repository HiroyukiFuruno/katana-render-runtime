"""親が終了した後、別セッションに残った検証プロセスの由来を照合する。"""
from __future__ import annotations

import ctypes
from pathlib import Path
import subprocess
import sys


def darwin_identity(pid: int) -> tuple[int, int] | None:
    if sys.platform != "darwin":
        return None
    # XNU proc_uniqidentifierinfo の親識別子は再親化後も変わらない。
    # https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/proc_info_private.h
    identifier_info = 17
    data = (ctypes.c_uint64 * 7)()
    library = ctypes.CDLL("/usr/lib/libproc.dylib")
    size = library.proc_pidinfo(pid, identifier_info, ctypes.c_uint64(0), data, ctypes.sizeof(data))
    if size != 56 or not data[2]:
        return None
    return int(data[2]), int(data[3])


def _workspace_users(root: Path, candidates: set[int]) -> set[int]:
    if not candidates:
        return set()
    # アプリの起動など、別の作業で生まれた孤児を検証の所有者にしない。
    pids = ",".join(map(str, sorted(candidates)))
    check = subprocess.run(
        ["lsof", "-nP", "-a", "-d", "cwd", "-p", pids, "-F0pn"],
        capture_output=True, timeout=5,
    )
    if check.returncode not in (0, 1) or check.stderr:
        raise ValueError("cannot check working directories of new sessions")
    pid = None
    # 情報が欠けたPIDは、後続の開始時刻の照合で終了を確認するまで保持する。
    found = candidates.copy()
    for field in check.stdout.split(b"\0"):
        field = field.lstrip(b"\n")
        if field.startswith(b"p"):
            pid = int(field[1:])
        if field.startswith(b"n") and pid in candidates:
            path = Path(field[1:].decode(errors="surrogateescape"))
            if path.is_absolute() and path != root and root not in path.parents:
                found.discard(pid)
    return found


def detached_roots(root: Path, owner: tuple[int, int] | None, candidates: set[int]) -> set[int]:
    # 直接の親が終了した場合は、作業ディレクトリを変えた子も識別する。
    result = set()
    if owner is not None:
        for pid in candidates:
            identity = darwin_identity(pid)
            if identity is not None and identity[1] == owner[0]:
                result.add(pid)
    return result | _workspace_users(root, candidates - result)
