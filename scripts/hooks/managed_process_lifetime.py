"""中断を伝える前に Cargo のプロセス群と別セッションの子孫を特定する。"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import managed_output_contract as contract
from managed_linux_guardian import GuardedCargo
from managed_process_origin import darwin_identity, darwin_successors, detached_roots, orphan_parent


ProcessTable = dict[int, tuple[int, int, str]]


def _process_table() -> ProcessTable:
    raw = subprocess.check_output(
        ["ps", "-U", str(os.getuid()), "-o", "pid=,ppid=,pgid=,stat=,lstart="],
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


def _store_survivors(info: dict[str, object], prior: ProcessTable,
                     owner: tuple[int, int] | None, watcher: int | None = None) -> None:
    # 親が既に終了すると、別セッションの子は元のPGIDにも親子関係にも現れない。
    # 起動前にはいなかった同一利用者の孤児の所属を照合する。シグナルは送らない。
    # 一覧取得の直後に孤児が終了しても、次の清掃で起動元から所属を再照合できるようにする。
    if sys.platform == "darwin" and owner:
        info["cargo_origin"] = owner[0]
        info["cargo_lineage"] = [owner[0]]
        info["prior_orphans"] = {str(pid): started for pid, (parent, _, started) in prior.items()
                                 if parent == 1}
    try:
        current = _process_table()
        adopter = orphan_parent()
        new = {pid for pid, (parent, _, started) in current.items()
               if parent == adopter and (pid not in prior or prior[pid][2] != started)}
        output = info.get("output")
        if sys.platform == "darwin" and owner and isinstance(output, str):
            roots = darwin_successors({owner[0]}, new, output)
        else:
            roots = detached_roots(owner, new)
        previous = info.get("cargo_descendants")
        if isinstance(previous, dict):
            roots.update(pid for pid, (_, _, started) in current.items() if previous.get(str(pid)) == started)
        roots.update(pid for pid, (_, group, _) in current.items() if group == info.get("child_pid"))
        tracked = _descendants(current, roots)
        if watcher is not None:
            # 監視役は子孫が終了するまでリースを保持する。監視役自身は出力を利用しない。
            tracked.pop(str(watcher), None)
        if tracked:
            info["cargo_descendants"] = tracked
            if sys.platform == "darwin":
                # 次の清掃までに直接の利用者が終了しても、起動後に生まれた子孫を見落とさない。
                identities = [darwin_identity(int(pid)) for pid in tracked]
                known = [identity[0] for identity in identities if identity]
                if owner:
                    info["cargo_lineage"] = sorted({owner[0], *known})
                elif len(known) == len(tracked):
                    info["cargo_lineage"] = sorted(known)
                    info["cargo_origin"] = min(known)
                    info["prior_orphans"] = {str(pid): started for pid, (parent, _, started) in prior.items()
                                             if parent == 1}
                else:
                    info["cargo_descendants"] = "unverified"
        else:
            info.pop("cargo_descendants", None)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if sys.platform == "darwin" and owner:
            if not isinstance(info.get("cargo_descendants"), dict):
                info["cargo_descendants"] = {}
        else:
            info["cargo_descendants"] = "unverified"
        print(f"managed validation output cannot verify Cargo survivors: {error}", file=sys.stderr)


def _descendants(table: ProcessTable, roots: set[int]) -> dict[str, str]:
    parents: dict[int, list[int]] = {}
    for pid, (parent, _, _) in table.items():
        parents.setdefault(parent, []).append(pid)
    descendants = list(roots)
    tracked: dict[str, str] = {}
    while descendants:
        pid = descendants.pop()
        if str(pid) not in tracked:
            tracked[str(pid)] = table[pid][2]
            descendants.extend(parents.get(pid, ()))
    return tracked


def _scratch_processes_active(info: dict[str, object]) -> bool:
    tracked = info.get("cargo_descendants")
    if tracked is None:
        return False
    if not isinstance(tracked, dict):
        return True
    try:
        table = _process_table()
        alive = {pid for pid, (_, _, started) in table.items() if tracked.get(str(pid)) == started}
        origin = info.get("cargo_origin")
        if sys.platform == "darwin" and type(origin) is int:
            prior = info.get("prior_orphans")
            if not isinstance(prior, dict):
                return True
            new = {pid for pid, (parent, _, started) in table.items()
                   if parent == 1 and prior.get(str(pid)) != started}
            saved = info.get("cargo_lineage")
            if saved is None:
                # 旧マーカーには識別子がないため、元の保護条件を維持する。
                return bool(alive or detached_roots((origin, 0), new))
            if not isinstance(saved, list) or not saved or any(type(n) is not int or n <= 0 for n in saved):
                return True
            known = set(saved)
            output = info.get("output")
            if not isinstance(output, str) or not output:
                return True
            roots = darwin_successors(known, new, output)
            # 直系の親がまだ生存している間にも、次の世代を記録しておく。
            current = _descendants(table, roots | alive)
            for key in current:
                identity = darwin_identity(int(key))
                if identity is None:
                    return True
                known.add(identity[0])
            info["cargo_lineage"] = sorted(known)
            return bool(current)
        return bool(alive)
    except (OSError, ValueError, subprocess.SubprocessError):
        return True


def _child_group_alive(child: subprocess.Popen[bytes] | GuardedCargo) -> bool:
    if os.name == "nt":
        return child.poll() is None
    try:
        os.killpg(child.pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _record_scratch_descendants(child: subprocess.Popen[bytes] | GuardedCargo, output: Path,
                                info: dict[str, object]) -> None:
    if info.get("cargo_descendants") == "unverified":
        # 通知または管理終了で親子関係が失われる前に、FDを閉じた子のPIDと開始時刻も保存する。
        try:
            table = _process_table()
            descendants = {pid for pid, (_, group, _) in table.items() if group == child.pid}
            if not descendants:
                raise ValueError("Cargo process group exited before observation")
            info["cargo_descendants"] = _descendants(table, descendants)
            contract._write_marker(output, info)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            info["cargo_descendants"] = "unverified"
            print(f"managed validation output cannot verify Cargo descendants: {error}", file=sys.stderr)


def _signal_scratch_cargo(child: subprocess.Popen[bytes] | GuardedCargo, output: Path,
                          info: dict[str, object], signum: int) -> None:
    _record_scratch_descendants(child, output, info)
    try:
        os.killpg(child.pid, signum)
    except ProcessLookupError:
        pass


def _wait_for_scratch_cargo(child: subprocess.Popen[bytes] | GuardedCargo, output: Path, info: dict[str, object],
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
