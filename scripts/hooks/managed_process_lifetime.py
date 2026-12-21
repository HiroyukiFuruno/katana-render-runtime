"""中断を伝える前に Cargo のプロセス群と別セッションの子孫を特定する。"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import managed_output_contract as contract


def _process_table() -> dict[int, tuple[int, int, str]]:
    raw = subprocess.check_output(
        ["ps", "-A", "-o", "pid=,ppid=,pgid=,stat=,lstart="],
        env={**os.environ, "LC_ALL": "C"}, text=True, timeout=5,
    )
    table = {}
    for line in raw.splitlines():
        pid, parent, group, state, started = line.split(None, 4)
        if not state.startswith("Z"):
            table[int(pid)] = (int(parent), int(group), started)
    if os.getpid() not in table:
        raise ValueError("cannot verify current process identity")
    return table


def _scratch_processes_active(info: dict[str, object]) -> bool:
    tracked = info.get("cargo_descendants")
    if tracked is None:
        return False
    if not isinstance(tracked, dict):
        return True
    try:
        table = _process_table()
        return any(str(pid) in tracked and tracked[str(pid)] == started
                   for pid, (_, _, started) in table.items())
    except (OSError, ValueError, subprocess.SubprocessError):
        return True


def _child_group_alive(child: subprocess.Popen[bytes]) -> bool:
    if os.name == "nt":
        return child.poll() is None
    try:
        os.killpg(child.pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _record_scratch_descendants(child: subprocess.Popen[bytes], output: Path,
                                info: dict[str, object]) -> None:
    if info.get("cargo_descendants") == "unverified":
        # 通知または管理終了で親子関係が失われる前に、FDを閉じた子のPIDと開始時刻も保存する。
        try:
            table = _process_table()
            parents: dict[int, list[int]] = {}
            descendants = [pid for pid, (_, group, _) in table.items() if group == child.pid]
            if not descendants:
                raise ValueError("Cargo process group exited before observation")
            for pid, (parent, _, _) in table.items():
                parents.setdefault(parent, []).append(pid)
            tracked: dict[str, str] = {}
            while descendants:
                pid = descendants.pop()
                if str(pid) not in tracked:
                    tracked[str(pid)] = table[pid][2]
                    descendants.extend(parents.get(pid, ()))
            info["cargo_descendants"] = tracked
            contract._write_marker(output, info)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            info["cargo_descendants"] = "unverified"
            print(f"managed validation output cannot verify Cargo descendants: {error}", file=sys.stderr)


def _signal_scratch_cargo(child: subprocess.Popen[bytes], output: Path,
                          info: dict[str, object], signum: int) -> None:
    _record_scratch_descendants(child, output, info)
    try:
        os.killpg(child.pid, signum)
    except ProcessLookupError:
        pass


def _wait_for_scratch_cargo(child: subprocess.Popen[bytes], output: Path, info: dict[str, object],
                            pending: list[int]) -> int:
    while True:
        if pending:
            _signal_scratch_cargo(child, output, info, pending.pop(0))
        try:
            status = child.wait(timeout=0.1)
        except subprocess.TimeoutExpired:
            continue
        if not pending:
            return status
