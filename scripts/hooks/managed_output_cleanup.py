"""保護中・利用中の出力を残し、使用終了を確認できた所有物だけを回収する。"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import managed_output_contract as contract
from managed_process_lifetime import _scratch_processes_active


def _check_cargo_output(output: Path, info: dict[str, object]) -> None:
    if not output.exists():
        return
    entry = output.lstat()
    identity = [entry.st_dev, entry.st_ino]
    if (output.resolve() != output or not output.is_dir() or output.is_mount()
            or info.setdefault("cargo_output_identity", identity) != identity):
        raise ValueError("scratch Cargo output identity changed")
    # 利用者が確認できたときだけ再照会する。照会失敗を未使用と誤認しない。
    for _ in range(3):
        check = subprocess.run(["lsof", "-nP", "-t", "+D", str(output)], capture_output=True, timeout=30)
        if check.returncode == 1 and not check.stdout and not check.stderr:
            break
        pids = check.stdout.split()
        # macOS の +D は利用者のPIDを列挙しても終了値1を返す場合がある。
        if check.returncode not in (0, 1) or check.stderr or not pids or not all(pid.isdigit() for pid in pids):
            raise ValueError(f"scratch Cargo use unknown (lsof={check.returncode}, "
                             f"stderr={len(check.stderr)} bytes): {output}")
    else:
        raise ValueError(f"scratch Cargo output still used by {len(pids)} processes: {output}")
    current = output.lstat()
    if [current.st_dev, current.st_ino] != identity:
        raise ValueError("scratch Cargo output changed during inspection")


def _dispose(output: Path, info: dict[str, object], references: list[Path]) -> bool:
    if contract._overlaps(output, references) or _scratch_processes_active(info):
        contract._write_marker(output, info)
        return False
    descriptor = None
    try:
        if info.get("scratch_lease") is True:
            descriptor = contract._open_lease(output)
            _check_cargo_output(output, info)
        contract._remove_owned(output, contract._marker(output))
        if descriptor is not None:
            contract._lease(output).unlink()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"managed validation output cleanup failed: {error}", file=sys.stderr)
        if contract._marker(output).exists():
            contract._write_marker(output, info)
        return False
    finally:
        if descriptor is not None:
            os.close(descriptor)
    return True


def _resumable_stage(family: str, output: Path) -> bool:
    if family != "html-stage90":
        return False
    paths = [output / "captures" / name for name in (
        "catalog-stage90-capture-observation.json", "catalog-stage90-captures.json")]
    return all(path.is_file() and not path.is_symlink() for path in paths)


def _dispose_unless_resumable(family: str, output: Path, info: dict[str, object], references: list[Path]) -> None:
    if _resumable_stage(family, output):
        info["status"] = "resumable"
        contract._write_marker(output, info)
    else:
        _dispose(output, info, references)


def _recover_abandoned(family: str, namespace: Path, references: list[Path]) -> None:
    for marker in namespace.glob(".*.managed.json"):
        info = contract._read_marker(marker)
        recoverable = ("running", "failed", "interrupted", "cleanup_pending")
        if not info or info.get("family") != family or info.get("status") not in recoverable:
            continue
        pid, child_pid = info.get("pid"), info.get("child_pid")
        # Windowsには安全なkill(0)がない。POSIXでもchild情報欠落時は保守的に残す。
        if os.name == "nt" or type(pid) is not int or type(child_pid) is not int or pid <= 0 or child_pid <= 0:
            continue
        active = False
        for target, check in ((pid, os.kill), (child_pid, os.killpg)):
            try:
                check(target, 0)
                active = True
            except ProcessLookupError:
                continue
            except OSError:
                active = True
        if not active:
            raw_output = info.get("output")
            if not isinstance(raw_output, str):
                continue
            output = Path(raw_output)
            if output.parent == namespace and contract._marker(output) == marker and not contract._overlaps(output, references):
                _dispose_unless_resumable(family, output, info, references)


def _retire_previous(family: str, namespace: Path, current: Path, references: list[Path]) -> None:
    for marker in namespace.glob(".*.managed.json"):
        info = contract._read_marker(marker)
        if not info or info.get("family") != family or info.get("status") not in ("success", "resumable"):
            continue
        raw_output = info.get("output")
        if not isinstance(raw_output, str):
            continue
        output = Path(raw_output)
        if output == current or output.parent != namespace or contract._marker(output) != marker or contract._overlaps(output, references):
            continue
        _dispose(output, info, references)
