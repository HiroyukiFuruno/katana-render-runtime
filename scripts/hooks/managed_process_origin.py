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


def _inherited_target(pid: int, output: str) -> bool:
    # 清掃間に複数世代が終了すると、残る元親IDだけでは所属を辿れない。
    # 同一ユーザーの新しい孤児に限定し、管理対象の完全一致だけを見る。
    # https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/sysctl.h
    kernel, procargs2 = 1, 49
    mib = (ctypes.c_int * 3)(kernel, procargs2, pid)
    libc = ctypes.CDLL(None, use_errno=True)
    size = ctypes.c_size_t(os.sysconf("SC_ARG_MAX"))
    storage = ctypes.create_string_buffer(size.value)
    needle = b"\x00CARGO_TARGET_DIR=" + os.fsencode(output) + b"\x00"
    try:
        if libc.sysctl(mib, 3, storage, ctypes.byref(size), None, 0) != 0 or size.value < 4:
            raise OSError(ctypes.get_errno(), "cannot verify scratch target ownership")
        # 引数や環境をPythonの文字列・ログ・マーカーに取り込まない。
        libc.memmem.restype = ctypes.c_void_p
        return bool(libc.memmem(storage, size, needle, ctypes.c_size_t(len(needle))))
    finally:
        ctypes.memset(storage, 0, ctypes.sizeof(storage))


def darwin_successors(known: set[int], candidates: set[int], output: str) -> set[int]:
    # PIDや開始順の一致だけでは、同時に起動した別の検証を区別できない。
    # fork時の親IDは親の終了後も不変。親から子の順に今回確認できた系統をたどる。
    identities: list[tuple[int, int, int]] = []
    for pid in candidates:
        identity = darwin_identity(pid)
        if identity is None or not identity[1]:
            raise ValueError("cannot verify orphan parent identity")
        identities.append((*identity, pid))
    related: set[int] = set()
    for unique, parent, pid in sorted(identities):
        related_by_origin = unique in known or parent in known
        if related_by_origin or (parent >= min(known) and _inherited_target(pid, output)):
            known.add(unique)
            related.add(pid)
    return related
