"""Run a validation producer while owning its disposable output directory."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from types import FrameType

from local_review_lock import review_lock

ROOT = Path(__file__).resolve().parents[2]
TMP = ROOT / "tmp"
FAMILIES = {
    "drawio-full": "krr-drawio-full",
    "drawio-ci": "krr-drawio-ci",
    "html-fidelity": "html-fidelity-runs",
    "html-stage90": "html-performance-stage90",
    "scratch": "validation-scratch",
}
NESTED_FAMILIES = frozenset({"html-fidelity", "html-stage90", "scratch"})
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _canonical(path: Path) -> Path:
    return path.resolve(strict=False)


def _is_symlinked(path: Path, boundary: Path | None = None) -> bool:
    current = path
    while current != current.parent and (boundary is None or current != boundary):
        if current.is_symlink():
            return True
        current = current.parent
    return False


def validate_output(family: str, value: str, root: Path = ROOT) -> Path:
    if family not in FAMILIES:
        raise ValueError(f"unknown family: {family}")
    root = root.resolve()
    output = Path(value)
    if not output.is_absolute():
        output = root / output
    tmp = _canonical(root / "tmp")
    if ".." in output.parts or _is_symlinked(output, tmp):
        raise ValueError("output path must not traverse links")
    output = _canonical(output)
    if (root / "tmp").is_symlink() or not output.is_relative_to(tmp):
        raise ValueError("output must be below the repository tmp directory")
    if family in NESTED_FAMILIES:
        namespace = tmp / FAMILIES[family]
    else:
        namespace = tmp
    if output.parent != namespace:
        raise ValueError("output is outside the family namespace")
    expected = FAMILIES[family]
    identifier = output.name if family in NESTED_FAMILIES else output.name.removeprefix(expected + ".")
    if not ID_RE.fullmatch(identifier) or (family not in NESTED_FAMILIES and not output.name.startswith(expected + ".")):
        raise ValueError("output name is not a managed unique run name")
    if _is_symlinked(output.parent, tmp) or output.exists() or output.is_symlink():
        raise ValueError("output must be a new, non-symlink path")
    return output


def _marker(path: Path) -> Path:
    return path.parent / f".{path.name}.managed.json"


def _lease(path: Path) -> Path:
    return _marker(path).with_suffix(".lease")


def _open_lease(output: Path, *, create: bool = False) -> int:
    import fcntl

    flags = os.O_RDWR | os.O_NOFOLLOW
    if create:
        flags |= os.O_CREAT | os.O_EXCL
    descriptor = os.open(_lease(output), flags, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(descriptor)
        raise
    return descriptor


def _references(root: Path, family: str) -> list[Path]:
    raw = os.environ.get("CARGO_CAPACITY_PROTECTED_REFS")
    values: object = json.loads(raw) if raw is not None else []
    if not isinstance(values, list):
        raise ValueError("CARGO_CAPACITY_PROTECTED_REFS must be a JSON array")
    refs: list[Path] = []
    for item in values:
        if not isinstance(item, str) or not Path(item).is_absolute():
            raise ValueError("protected references must be absolute paths")
        refs.append(Path(item).resolve(strict=False))
    if family == "scratch":
        # 使い捨ての出力に対する再利用予約は、明示された保護参照から取得する。
        return refs
    # 測定の現行基準・候補が原本に束縛される場合は、そのrun全体を保護する。
    tmp = root / "tmp"
    retained = tmp / "html-performance-retained"
    if retained.is_symlink():
        raise ValueError("retained measurement directory is a symlink")
    held: set[Path] = set()
    for manifest in retained.glob("*/measurement/bundle/bundle.json"):
        if manifest.is_symlink() or manifest.resolve() != manifest:
            raise ValueError("invalid retained manifest path")
        content: object = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(content, dict) or not isinstance(content.get("files"), list):
            raise ValueError("invalid retained measurement manifest")
        for row in content["files"]:
            if not isinstance(row, dict) or not isinstance(row.get("originalPath"), str):
                continue
            path = Path(row["originalPath"])
            if not path.is_absolute() or not path.is_relative_to(tmp):
                continue
            parts = path.relative_to(tmp).parts
            if len(parts) >= 2 and parts[0] in (FAMILIES["html-fidelity"], FAMILIES["html-stage90"]):
                held.add(tmp / parts[0] / parts[1])
            elif parts and parts[0].startswith((FAMILIES["drawio-full"] + ".", FAMILIES["drawio-ci"] + ".")):
                held.add(tmp / parts[0])
    return refs + sorted(held)


def _overlaps(path: Path, references: list[Path]) -> bool:
    return any(path == ref or path in ref.parents or ref in path.parents for ref in references)


def _write_marker(path: Path, data: dict[str, object]) -> None:
    marker = _marker(path)
    if marker.is_symlink() or not marker.is_file():
        raise ValueError("managed marker identity changed")
    temporary = marker.with_name(marker.name + f".{os.getpid()}.tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True)
    os.replace(temporary, marker)


def _read_marker(path: Path) -> dict[str, object] | None:
    if path.is_symlink():
        raise ValueError("managed marker is a symlink")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _remove_owned(path: Path, marker: Path) -> None:
    if marker != _marker(path) or marker.is_symlink() or not marker.is_file() or path.is_symlink() or path.resolve() != path:
        raise ValueError("managed cleanup identity changed")
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()
    marker.unlink()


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


def _dispose(output: Path, info: dict[str, object], references: list[Path]) -> bool:
    if _overlaps(output, references) or _scratch_processes_active(info):
        _write_marker(output, info)
        return False
    descriptor = None
    try:
        if info.get("scratch_lease") is True:
            descriptor = _open_lease(output)
        _remove_owned(output, _marker(output))
        if descriptor is not None:
            _lease(output).unlink()
    except (OSError, ValueError) as error:
        print(f"managed validation output cleanup failed: {error}", file=sys.stderr)
        if _marker(output).exists():
            _write_marker(output, info)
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
        _write_marker(output, info)
    else:
        _dispose(output, info, references)


def _recover_abandoned(family: str, namespace: Path, references: list[Path]) -> None:
    for marker in namespace.glob(".*.managed.json"):
        info = _read_marker(marker)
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
            if output.parent == namespace and _marker(output) == marker and not _overlaps(output, references):
                _dispose_unless_resumable(family, output, info, references)


def _retire_previous(family: str, namespace: Path, current: Path, references: list[Path]) -> None:
    for marker in namespace.glob(".*.managed.json"):
        info = _read_marker(marker)
        if not info or info.get("family") != family or info.get("status") not in ("success", "resumable"):
            continue
        raw_output = info.get("output")
        if not isinstance(raw_output, str):
            continue
        output = Path(raw_output)
        if output == current or output.parent != namespace or _marker(output) != marker or _overlaps(output, references):
            continue
        _dispose(output, info, references)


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


def _signal_scratch_cargo(child: subprocess.Popen[bytes], output: Path,
                          info: dict[str, object], signum: int) -> None:
    if info.get("cargo_descendants") == "unverified":
        # 通知で親子関係が失われる前に、継承FDを閉じた子のPIDと開始時刻を保存する。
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
            _write_marker(output, info)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            info["cargo_descendants"] = "unverified"
            print(f"managed validation output cannot verify Cargo descendants: {error}", file=sys.stderr)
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


def run_managed(family: str, output: Path, command: list[str], root: Path = ROOT, *,
                keep_previous: bool = False, scratch_cargo: bool = False) -> int:
    root = root.resolve()
    output = validate_output(family, str(output), root)
    if scratch_cargo and (family != "scratch" or any(
        arg == "--target-dir" or arg.startswith("--target-dir=") for arg in command
    )):
        raise ValueError("scratch Cargo requires the scratch family and owns the target directory")
    environment = None
    if scratch_cargo:
        environment = {**os.environ, "CARGO_TARGET_DIR": str(output),
                       "CARGO_BUILD_BUILD_DIR": str(output / "build")}
    namespace = output.parent
    namespace.mkdir(parents=True, exist_ok=True)
    lock_path = root / "tmp" / f".managed-validation-output.{family}.lock"
    with review_lock(lock_path):
        validate_output(family, str(output), root)
        references = _references(root, family)
        _recover_abandoned(family, namespace, references)
        info: dict[str, object] = {"family": family, "output": str(output), "pid": os.getpid(), "status": "running"}
        if scratch_cargo and os.name != "nt":
            info["scratch_lease"] = True
            # 起動後にマーカーを書けない場合でも、終了不明の出力を次の実行から保護する。
            info["cargo_descendants"] = "unverified"
        with _marker(output).open("x", encoding="utf-8") as marker:
            json.dump(info, marker, sort_keys=True)
        child: subprocess.Popen[bytes] | None = None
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
                lease = _open_lease(output, create=True) if info.get("scratch_lease") else None
                try:
                    # 子孫が別のプロセスグループへ移っても、継承したFDで出力を保護する。
                    child = subprocess.Popen(command, cwd=root, env=environment,
                                             start_new_session=(os.name != "nt"),
                                             pass_fds=(lease,) if lease is not None else ())
                finally:
                    if lease is not None:
                        os.close(lease)
                info["child_pid"] = child.pid
                _write_marker(output, info)
                if lease is not None:
                    status = _wait_for_scratch_cargo(child, output, info, pending)
                    if interrupted is None:
                        info.pop("cargo_descendants", None)
                else:
                    if interrupted is not None:
                        stop(interrupted, None)
                    status = child.wait()
            except OSError as error:
                print(f"managed validation output: {error}", file=sys.stderr)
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
        finally:
            for sig, handler in old.items():
                signal.signal(sig, handler)
        if child is not None and (_child_group_alive(child) or (os.name == "nt" and interrupted is not None)):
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
            _dispose(output, info, _references(root, family))
        else:
            _write_marker(output, info)
        if family != "scratch" and not keep_previous:
            _retire_previous(family, namespace, output, _references(root, family))
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--family", required=True, choices=sorted(FAMILIES))
    parser.add_argument("--output", required=True)
    parser.add_argument("--keep-previous", action="store_true")
    parser.add_argument("--scratch-cargo", action="store_true",
                        help="Keep Cargo target and intermediate output in the managed scratch directory")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if not args.command or args.command[0] != "--" or len(args.command) == 1:
        parser.error("use -- COMMAND [ARG ...]")
    try:
        output = validate_output(args.family, args.output)
        return run_managed(args.family, output, args.command[1:],
                           keep_previous=args.keep_previous, scratch_cargo=args.scratch_cargo)
    except (OSError, ValueError) as error:
        print(f"managed validation output: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
