"""親が終了した後も、作業ディレクトリに依存せず検証の子孫を識別する。"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import ctypes
import os
import sys


@contextmanager
def adopt_scratch_orphans(enabled: bool) -> Iterator[None]:
    if not enabled or sys.platform != "linux":
        yield
        return
    # Linux の subreaper は別セッションへ移った孫も引き取る。呼び出し元の設定を復元する。
    # https://man7.org/linux/man-pages/man2/PR_SET_CHILD_SUBREAPER.2const.html
    get_subreaper, set_subreaper = 37, 36
    prctl = ctypes.CDLL(None, use_errno=True).prctl
    original = ctypes.c_int()
    if prctl(get_subreaper, ctypes.byref(original), 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "cannot inspect Cargo subreaper")
    if original.value:
        yield
        return
    if prctl(set_subreaper, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "cannot enable Cargo subreaper")
    try:
        yield
    finally:
        if prctl(set_subreaper, 0, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "cannot restore Cargo subreaper")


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


def orphan_parent() -> int:
    return os.getpid() if sys.platform == "linux" else 1


def detached_roots(owner: tuple[int, int] | None, candidates: set[int]) -> set[int]:
    if owner is None or sys.platform != "darwin":
        return candidates
    # XNU は fork 時に単調増加する識別子を割り当てる。起動前からいた親の子だけを除く。
    # https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/kern_fork.c
    roots = set()
    for pid in candidates:
        identity = darwin_identity(pid)
        if identity is None or not identity[1] or identity[1] >= owner[0]:
            roots.add(pid)
    return roots
