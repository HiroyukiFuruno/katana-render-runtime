from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from collections.abc import Mapping
from html_evidence_closure import _canonical_build_file, _canonical_build_path
from html_evidence_types import JsonObject, RustTool, RustupQuery
from html_evidence_values import _array, _object, _text, require, sha256


def resolve_rust_tool(root: Path, name: str, environment: Mapping[str, str], *,
                      cwd: Path | None = None, query: RustupQuery | None = None) -> RustTool:
    require(name in {"cargo", "rustc"}, "unsupported Rust tool")
    value = environment.get("RUSTC") if name == "rustc" else None
    value = value or shutil.which(name, path=environment.get("PATH"))
    if value is None:
        raise ValueError(name + " executable is unavailable")
    launcher = Path(value)
    if not launcher.is_absolute():
        located = shutil.which(value, path=environment.get("PATH")) if len(launcher.parts) == 1 else None
        launcher = Path(located) if located is not None else (cwd or root) / launcher
    launcher = Path(os.path.abspath(launcher))
    require(launcher.is_file() and os.access(launcher, os.X_OK), name + " launcher is not executable")
    physical_launcher = launcher.resolve(strict=True)
    rustup_value = shutil.which("rustup", path=environment.get("PATH"))
    rustup = Path(rustup_value).resolve(strict=True) if rustup_value is not None else None
    resolution_argv: tuple[str, ...] = ()
    if physical_launcher.name == "rustup":
        if rustup is None or rustup != physical_launcher:
            raise ValueError(name + " Rustup proxy cannot be identified")
        command = [str(rustup), "which", name]
        resolution_argv = tuple(command)
        selected_output = (query(command, cwd or root, environment) if query is not None else
                           subprocess.check_output(command, cwd=cwd or root, env=dict(environment), text=True))
        selected = selected_output.strip()
        executable = Path(selected)
        require(selected == str(executable) and executable.is_absolute()
                and executable.resolve(strict=True) == executable and executable.is_file()
                and os.access(executable, os.X_OK), name + " rustup toolchain path is invalid")
    else:
        executable = physical_launcher
    return RustTool(launcher, physical_launcher, executable, resolution_argv)


def validate_rust_tool_pin(proof: JsonObject, name: str, tool: RustTool) -> None:
    launcher_info = _object(proof.get(name + "Launcher"), name + " launcher pin")
    launcher = _canonical_build_path(launcher_info.get("path"), name + " launcher path")
    dispatcher = _canonical_build_file(launcher_info.get("resolvedPath"), name + " dispatcher path")
    resolution_argv = [_text(item, name + " resolver argv") for item
                       in _array(launcher_info.get("resolutionArgv"), name + " resolver argv")]
    executable_info = _object(proof.get(name + "Executable"), name + " executable pin")
    executable = _canonical_build_file(executable_info.get("path"), name + " executable path")
    require(launcher == tool.launcher and dispatcher == tool.dispatcher
            and resolution_argv == list(tool.resolution_argv)
            and sha256(dispatcher) == _text(launcher_info.get("sha256"), name + " dispatcher SHA")
            and executable == tool.executable
            and sha256(executable) == _text(executable_info.get("sha256"), name + " executable SHA"),
            name + " executable differs from build receipt")


def rust_tool_launcher_pin(tool: RustTool) -> JsonObject:
    return {"path": str(tool.launcher), "resolvedPath": str(tool.dispatcher),
            "sha256": sha256(tool.dispatcher), "resolutionArgv": list(tool.resolution_argv)}
