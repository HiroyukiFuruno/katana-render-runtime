"""Run a validation producer while owning its disposable output directory."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from types import FrameType

from local_review_lock import review_lock
from managed_linux_guardian import GuardedCargo
import managed_output_contract as contract
from managed_output_cleanup import _dispose, _dispose_unless_resumable, _recover_abandoned, _retire_previous
from managed_process_lifetime import (
    _child_group_alive, _process_table, _signal_scratch_cargo,
    _store_survivors, _wait_for_scratch_cargo,
)
from managed_scratch_cargo import scratch_environment
from managed_process_origin import adopt_scratch_orphans, darwin_identity


def run_managed(family: str, output: Path, command: list[str], root: Path = contract.ROOT, *,
                keep_previous: bool = False, scratch_cargo: bool = False) -> int:
    root = root.resolve()
    output = contract.validate_output(family, str(output), root)
    environment = scratch_environment(family, root, output, command) if scratch_cargo else None
    namespace = output.parent
    namespace.mkdir(parents=True, exist_ok=True)
    lock_path = root / "tmp" / f".managed-validation-output.{family}.lock"
    with review_lock(lock_path), adopt_scratch_orphans(scratch_cargo):
        contract.validate_output(family, str(output), root)
        references = contract._references(root, family)
        _recover_abandoned(family, namespace, references)
        prior = _process_table() if scratch_cargo and os.name != "nt" else {}
        info: dict[str, object] = {"family": family, "output": str(output), "pid": os.getpid(), "status": "running"}
        if scratch_cargo and os.name != "nt":
            info["scratch_lease"] = True
            # 起動後にマーカーを書けない場合でも、終了不明の出力を次の実行から保護する。
            info["cargo_descendants"] = "unverified"
        with contract._marker(output).open("x", encoding="utf-8") as marker:
            json.dump(info, marker, sort_keys=True)
        child: subprocess.Popen[bytes] | GuardedCargo | None = None
        owner: tuple[int, int] | None = None
        interrupted: int | None = None
        pending: list[int] = []

        def stop(signum: int, _frame: FrameType | None) -> None:
            nonlocal interrupted
            if interrupted is None:
                interrupted = signum
            if info.get("scratch_lease"):
                pending.append(signum)
                return
            if child is not None:
                try:
                    if os.name != "nt":
                        os.killpg(child.pid, signum)
                    elif child.poll() is None:
                        child.terminate()
                except ProcessLookupError:
                    pass

        signals: list[signal.Signals] = [signal.SIGINT, signal.SIGTERM]
        if hasattr(signal, "SIGHUP"):
            signals.append(signal.SIGHUP)
        old = {sig: signal.getsignal(sig) for sig in signals}
        try:
            for sig in old:
                signal.signal(sig, stop)
            try:
                lease = contract._open_lease(output, create=True) if info.get("scratch_lease") else None
                try:
                    # 子孫が別のプロセスグループへ移っても、継承したFDで出力を保護する。
                    if lease is not None and sys.platform == "linux" and environment is not None:
                        child = GuardedCargo(command, root, environment, lease)
                    else:
                        child = subprocess.Popen(command, cwd=root, env=environment,
                                                 start_new_session=(os.name != "nt"),
                                                 pass_fds=(lease,) if lease is not None else ())
                finally:
                    if lease is not None:
                        os.close(lease)
                info["child_pid"] = child.pid
                contract._write_marker(output, info)
                if lease is not None:
                    owner = darwin_identity(child.pid)
                    status = _wait_for_scratch_cargo(child, output, info, pending)
                else:
                    if interrupted is not None:
                        stop(interrupted, None)
                    status = child.wait()
            except OSError as error:
                print(f"managed validation output: {error}", file=sys.stderr)
                if child is None:
                    # 起動失敗時には検査対象の子孫がいない。作成済みのリースだけを回収する。
                    info.pop("cargo_descendants", None)
                if child is not None and child.poll() is None:
                    if info.get("scratch_lease"):
                        _signal_scratch_cargo(child, output, info, interrupted or signal.SIGTERM)
                    else:
                        stop(int(signal.SIGTERM), None)
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
                status = 127
            if child is not None and info.get("scratch_lease"):
                # 通常終了・中断・起動後の記録失敗のどれでも、最後に残った子孫を照合する。
                watcher = child.watcher_pid if isinstance(child, GuardedCargo) else None
                _store_survivors(info, prior, owner, watcher)
        finally:
            for sig, handler in old.items():
                signal.signal(sig, handler)
        if child is not None and (_child_group_alive(child) or (os.name == "nt" and interrupted is not None)):
            if info.get("scratch_lease"):
                contract._write_marker(output, info)
            print("managed validation output: child process tree may still be active; preserving output", file=sys.stderr)
            # 子の終了が確認できない間は、次回の所有者確認まで物理出力を残す。
            return 128 + interrupted if interrupted is not None else status or 2
        if interrupted is not None:
            info["status"] = "interrupted"
            _dispose_unless_resumable(family, output, info, references)
            return 128 + interrupted
        if status == 0 and (not output.is_dir() or output.is_symlink()):
            status = 2
            print("managed validation output: successful command did not create its output", file=sys.stderr)
        if status != 0:
            info["status"] = "failed"
            _dispose_unless_resumable(family, output, info, references)
            return status
        info["status"] = "success"
        if family == "scratch":
            info["status"] = "cleanup_pending"
            _dispose(output, info, contract._references(root, family))
        else:
            contract._write_marker(output, info)
        if family != "scratch" and not keep_previous:
            _retire_previous(family, namespace, output, contract._references(root, family))
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--family", required=True, choices=sorted(contract.FAMILIES))
    parser.add_argument("--output", required=True)
    parser.add_argument("--keep-previous", action="store_true")
    parser.add_argument("--scratch-cargo", action="store_true",
                        help="Keep Cargo target and intermediate output in the managed scratch directory")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if not args.command or args.command[0] != "--" or len(args.command) == 1:
        parser.error("use -- COMMAND [ARG ...]")
    try:
        output = contract.validate_output(args.family, args.output)
        return run_managed(args.family, output, args.command[1:],
                           keep_previous=args.keep_previous, scratch_cargo=args.scratch_cargo)
    except (OSError, ValueError) as error:
        print(f"managed validation output: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
