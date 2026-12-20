from __future__ import annotations

from collections.abc import Callable, Sequence
import shutil
from pathlib import Path

from cargo_capacity_guard_build_script_ownership import SourcePin, source_pin


def _macho_noso_records(value: object, expected: Sequence[Path], manifest_pin: dict[str, object]) -> dict[Path, tuple[str, ...]]:
    from cargo_capacity_guard import _array
    import cargo_capacity_guard_native_cli_observation as native_guard

    report = native_guard.exact(value, {"schema", "status", "parser", "manifest", "files"}, "compact Mach-O facts")
    native_guard.require(report["schema"] == "kdr-linter/macho-noso-facts/v1" and report["status"] == "verified", "compact Mach-O facts status differs")
    parser = native_guard.exact(report["parser"], {"crate", "version", "checksum", "features"}, "compact Mach-O parser pin")
    native_guard.require(parser == {"crate": "object", "version": "0.41.1", "checksum": parser["checksum"], "features": ["read", "std"]}
                         and isinstance(parser["checksum"], str) and len(parser["checksum"]) == 64
                         and all(char in "0123456789abcdef" for char in parser["checksum"]), "compact Mach-O parser pin differs")
    manifest = native_guard.exact(report["manifest"], {"path", "sha256"}, "compact input manifest")
    native_guard.require(manifest == {"path": manifest_pin["path"], "sha256": manifest_pin["sha256"]}, "compact input manifest pin differs")
    rows = _array(report["files"], "compact Mach-O files")
    if len(rows) != len(expected):
        raise RuntimeError("compact Mach-O file count differs")
    return _macho_noso_file_rows(rows, expected)


def _macho_noso_file_rows(rows: Sequence[object], expected: Sequence[Path]) -> dict[Path, tuple[str, ...]]:
    from cargo_capacity_guard import _array
    import cargo_capacity_guard_native_cli_observation as native_guard

    result: dict[Path, tuple[str, ...]] = {}
    for row, path in zip(rows, expected, strict=True):
        item = native_guard.exact(row, {"path", "size", "sha256", "format", "nOso"}, "compact Mach-O file")
        native_guard.require(item["path"] == str(path) and item["format"] in ("MachO32", "MachO64"), "compact Mach-O file identity differs")
        pin = source_pin(path)
        native_guard.require(item["size"] == pin.stamp[4] and item["sha256"] == pin.sha256, "compact Mach-O input pin differs")
        result[path] = _macho_noso_names(_array(item["nOso"], "compact N_OSO records"))
    return result


def _macho_noso_names(symbols: Sequence[object]) -> tuple[str, ...]:
    from cargo_capacity_guard import _integer, _text
    import cargo_capacity_guard_native_cli_observation as native_guard

    names: list[str] = []
    indices: set[int] = set()
    for value in symbols:
        row = native_guard.exact(value, {"symbolIndex", "name"}, "compact N_OSO record")
        index = _integer(row["symbolIndex"], "N_OSO symbol index")
        if index in indices:
            raise RuntimeError("compact N_OSO symbol index repeats")
        indices.add(index)
        names.append(_text(row["name"], "N_OSO symbol name"))
    return tuple(names)


def _macho_noso_input_row(path: Path) -> dict[str, object]:
    pin = source_pin(path)
    return {"path": str(pin.path), "size": pin.stamp[4], "sha256": pin.sha256}


def make_compact_noso_query(
    root: Path, logs: Path, environment: dict[str, str]
) -> tuple[Callable[[Sequence[Path]], dict[Path, tuple[str, ...]]], tuple[SourcePin, ...]]:
    import cargo_capacity_guard_native_cli_observation as native_guard
    from produce_html_performance_evidence import command

    bun, rtk = shutil.which("bun"), shutil.which("rtk")
    receipt = root / "tmp/quality/rust-facts-host/current/receipt.json"
    runner = root / "scripts/runtime-bundles/runtime-rust-facts-host.ts"
    if bun is None or rtk is None:
        raise RuntimeError("compact Mach-O facts host tools are unavailable")
    pins = tuple(source_pin(Path(item).resolve(strict=True)) for item in (bun, rtk, receipt, runner))

    def execute(paths: Sequence[Path]) -> dict[Path, tuple[str, ...]]:
        if not paths:
            return {}
        rows = [_macho_noso_input_row(path) for path in paths]
        logs.mkdir(parents=True, exist_ok=True)
        manifest_path = logs / "macho-noso-input.json"
        manifest_pin = native_guard.exclusive_json(manifest_path, {"schema": "krr-macho-noso-input/v1", "files": rows})
        argv = [str(pins[1].path), "proxy", str(pins[0].path), str(pins[3].path), "run", str(root), "macho-noso", str(manifest_path), str(pins[2].path)]
        report = native_guard.parse_json(command(argv, text=True, cwd=root, env=environment, role="metadata", log_directory=logs).encode("utf-8"))
        return _macho_noso_records(report, paths, manifest_pin)

    return execute, pins


def bind_compact_noso_verification(
    query: Callable[[Sequence[Path]], dict[Path, tuple[str, ...]]], verify: Callable[[], None]
) -> Callable[[Sequence[Path]], dict[Path, tuple[str, ...]]]:
    def execute(paths: Sequence[Path]) -> dict[Path, tuple[str, ...]]:
        verify()
        result = query(paths)
        verify()
        return result
    return execute
