#!/usr/bin/env python3
"""判定cargo-shearの未接続sourceをKRR所有範囲へ限定する。"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import TypeAlias


SCHEMA = "krr-cargo-shear-unlinked-source-gate-v1"
EXPECTED_CARGO_SHEAR_VERSION = "1.14.1"
KNOWN_CODES = {
    "shear/unused_dependency",
    "shear/unused_workspace_dependency",
    "shear/empty_files",
    "shear/doctest_enabled_without_doctests",
    "shear/test_enabled_without_tests",
    "shear/unlinked_files",
}
KNOWN_VENDOR_UNLINKED_BY_PACKAGE = {
    "katana-render-runtime": frozenset({
        "vendor/private-v8/src/inspector_remote_object.rs",
        "vendor/private-v8/src/scope/tests/scope_deref_tests.rs",
        "vendor/svg-engine/resvg/clip.rs",
        "vendor/svg-engine/resvg/filter/mod.rs",
        "vendor/svg-engine/resvg/geom.rs",
        "vendor/svg-engine/resvg/image.rs",
        "vendor/svg-engine/resvg/mask.rs",
        "vendor/svg-engine/resvg/path.rs",
        "vendor/svg-engine/resvg/render.rs",
        "vendor/svg-engine/usvg/parser/mod.rs",
        "vendor/svg-engine/usvg/text/mod.rs",
        "vendor/svg-engine/usvg/tree/mod.rs",
        "vendor/svg-engine/usvg/writer.rs",
    }),
}
OWNED_TARGET_PREFIXES = ("src/", "tests/", "examples/", "benches/")
UNLINKED_HEADER = re.compile(r"^(?P<count>[0-9]+) unlinked files? in `(?P<package>[^`]+)`$")

JsonObject: TypeAlias = dict[str, object]


class GateError(ValueError):
    """入力またはcargo-shear契約を安全側で拒否する。"""


def _object(value: object, label: str) -> JsonObject:
    if not isinstance(value, dict):
        raise GateError(f"{label} must be an object")
    return value


def _string(value: object, label: str) -> str:
    if not isinstance(value, str):
        raise GateError(f"{label} must be a string")
    return value


def _validate_summary(value: object) -> dict[str, int]:
    summary = _object(value, "summary")
    if set(summary) != {"errors", "warnings", "fixed"}:
        raise GateError("unknown summary schema")
    result: dict[str, int] = {}
    for key in ("errors", "warnings", "fixed"):
        number = summary[key]
        if type(number) is not int or number < 0:
            raise GateError(f"summary.{key} must be a non-negative integer")
        result[key] = number
    return result


def _validate_finding(value: object) -> JsonObject:
    finding = _object(value, "finding")
    required = {"code", "severity", "message", "fixable"}
    allowed = required | {"file", "location", "help"}
    if not required <= set(finding) or not set(finding) <= allowed:
        raise GateError("unknown finding schema")
    code = _string(finding["code"], "finding.code")
    if code not in KNOWN_CODES:
        raise GateError(f"unknown cargo-shear diagnostic code: {code}")
    severity = _string(finding["severity"], "finding.severity")
    if severity not in {"error", "warning"}:
        raise GateError(f"unknown finding severity: {severity}")
    _string(finding["message"], "finding.message")
    if type(finding["fixable"]) is not bool:
        raise GateError("finding.fixable must be a boolean")
    if "file" in finding and finding["file"] is not None and not isinstance(finding["file"], str):
        raise GateError("finding.file must be a string or null")
    if "location" in finding and finding["location"] is not None:
        location = _object(finding["location"], "finding.location")
        if set(location) != {"offset", "length"}:
            raise GateError("unknown finding.location schema")
        for key in ("offset", "length"):
            number = location.get(key)
            if not isinstance(number, int) or isinstance(number, bool) or number < 0:
                raise GateError(f"finding.location.{key} must be a non-negative integer")
    if "help" in finding:
        _string(finding["help"], "finding.help")
    return finding


def _validated_relative_path(root: Path, value: str) -> str:
    if not value or "\x00" in value or "\\" in value:
        raise GateError(f"invalid unlinked path: {value!r}")
    path = Path(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in value.split("/")):
        raise GateError(f"invalid unlinked path: {value!r}")
    candidate = root / path
    if not candidate.is_file() or candidate.is_symlink():
        raise GateError(f"unlinked path is not a regular repository file: {value}")
    if candidate.resolve(strict=True) != candidate:
        raise GateError(f"unlinked path resolves outside repository: {value}")
    return value


def _unlinked_paths(crate_root: Path, message: str) -> tuple[str, list[str]]:
    lines = message.splitlines()
    if not lines:
        raise GateError("unlinked_files message is empty")
    match = UNLINKED_HEADER.fullmatch(lines[0])
    if match is None:
        raise GateError("unlinked_files message header is invalid")
    expected = int(match.group("count"))
    paths = [_validated_relative_path(crate_root, line) for line in lines[1:]]
    if len(paths) != expected or len(set(paths)) != len(paths):
        raise GateError("unlinked_files count or uniqueness does not match message")
    return match.group("package"), paths


def _package_roots(root: Path, payload: object) -> dict[str, Path]:
    metadata = _object(payload, "cargo metadata")
    packages = metadata.get("packages")
    if not isinstance(packages, list):
        raise GateError("cargo metadata packages must be an array")
    result: dict[str, Path] = {}
    repository_root = root.resolve(strict=True)
    for value in packages:
        package = _object(value, "cargo metadata package")
        name = _string(package.get("name"), "cargo metadata package.name")
        manifest_value = _string(package.get("manifest_path"), "cargo metadata package.manifest_path")
        if name in result:
            raise GateError(f"duplicate cargo metadata package: {name}")
        manifest = Path(manifest_value)
        if not manifest.is_absolute():
            manifest = repository_root / manifest
        manifest = manifest.resolve(strict=True)
        if manifest.name != "Cargo.toml" or not manifest.is_file():
            raise GateError(f"invalid cargo metadata manifest path: {manifest_value}")
        try:
            manifest.relative_to(repository_root)
        except ValueError as error:
            raise GateError(f"cargo metadata package is outside repository: {name}") from error
        result[name] = manifest.parent
    return result


def evaluate_report(root: Path, payload: object, package_roots: dict[str, Path], *,
                    tool_exit: int | None = None, tool_stderr: str = "") -> dict[str, object]:
    """Validate cargo-shear JSON and return an independent unlinked-source result."""
    root = root.resolve(strict=True)
    package_roots = _validated_package_roots(root, package_roots)
    report = _object(payload, "cargo-shear report")
    if set(report) != {"summary", "findings"}:
        raise GateError("unknown cargo-shear report schema")
    summary = _validate_summary(report["summary"])
    raw_findings = report["findings"]
    if not isinstance(raw_findings, list):
        raise GateError("findings must be an array")
    findings = [_validate_finding(value) for value in raw_findings]
    if tool_exit is not None and tool_exit not in {0, 1}:
        raise GateError(f"cargo-shear exited with unsupported status {tool_exit}")
    error_count = sum(finding["severity"] == "error" for finding in findings)
    warning_count = sum(finding["severity"] == "warning" for finding in findings)
    if summary["errors"] != error_count or summary["warnings"] != warning_count:
        raise GateError("cargo-shear summary severity counts do not match findings")
    if summary["fixed"] != 0:
        raise GateError("cargo-shear fixed count must be zero without --fix")

    unlinked: list[tuple[str, list[str]]] = []
    unlinked_findings: list[JsonObject] = []
    other: list[JsonObject] = []
    for finding in findings:
        if finding["code"] == "shear/unlinked_files":
            if finding.get("file") is not None or finding.get("location") is not None:
                raise GateError("unlinked_files must not have a source location")
            message = _string(finding["message"], "finding.message")
            package = _package_name(message, package_roots)
            parsed_package, paths = _unlinked_paths(package_roots[package], message)
            if parsed_package != package:
                raise GateError("unlinked_files package header changed during parsing")
            unlinked.append((package, paths))
            unlinked_findings.append(finding)
        else:
            other.append(finding)
    owned_src: list[dict[str, str]] = []
    vendor: list[dict[str, str]] = []
    out_of_scope: list[dict[str, str]] = []
    seen_paths: set[tuple[str, str]] = set()
    for package, paths in unlinked:
        if package not in package_roots:
            raise GateError("unlinked file package is absent from cargo metadata")
        for path in paths:
            if not isinstance(path, str):
                raise GateError("unlinked path is not a string")
            qualified_path = (package, path)
            if qualified_path in seen_paths:
                raise GateError("duplicate unlinked path across cargo-shear diagnostics")
            seen_paths.add(qualified_path)
            item = {"package": package, "path": path}
            if path.startswith(OWNED_TARGET_PREFIXES):
                owned_src.append(item)
            elif path in KNOWN_VENDOR_UNLINKED_BY_PACKAGE.get(package, frozenset()):
                vendor.append(item)
            elif path.startswith("vendor/"):
                raise GateError(f"unapproved vendor path: {path}")
            else:
                out_of_scope.append(item)

    result: dict[str, object] = {
        "schema": SCHEMA,
        "summary": summary,
        "toolExit": tool_exit,
        "unlinkedFindings": unlinked_findings,
        "ownedTargetUnlinked": owned_src,
        "approvedVendorUnlinked": vendor,
        "outOfScopeUnlinked": out_of_scope,
        "otherFindings": other,
    }
    if tool_stderr:
        result["toolStderr"] = tool_stderr
    result["status"] = "fail" if owned_src or out_of_scope else "pass"
    return result


def _package_name(message: str, package_roots: dict[str, Path]) -> str:
    lines = message.splitlines()
    if not lines:
        raise GateError("unlinked_files message is empty")
    match = UNLINKED_HEADER.fullmatch(lines[0])
    if match is None:
        raise GateError("unlinked_files message header is invalid")
    package = match.group("package")
    if package not in package_roots:
        raise GateError(f"unknown cargo metadata package: {package}")
    return package


def _validated_package_roots(root: Path, package_roots: dict[str, Path]) -> dict[str, Path]:
    result: dict[str, Path] = {}
    for name, value in package_roots.items():
        if not isinstance(name, str) or not name or not isinstance(value, Path):
            raise GateError("invalid cargo metadata package root")
        package_root = value.resolve(strict=True)
        try:
            package_root.relative_to(root)
        except ValueError as error:
            raise GateError(f"cargo metadata package is outside repository: {name}") from error
        manifest = package_root / "Cargo.toml"
        if not manifest.is_file() or manifest.is_symlink():
            raise GateError(f"cargo metadata package manifest is invalid: {name}")
        result[name] = package_root
    return result


def run_cargo_metadata(root: Path, cargo: str) -> dict[str, Path]:
    try:
        completed = subprocess.run(
            [cargo, "metadata", "--format-version=1", "--no-deps", "--locked"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise GateError(f"cargo metadata could not be started: {error}") from error
    if completed.returncode != 0:
        raise GateError(f"cargo metadata failed with exit {completed.returncode}: {completed.stderr}")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise GateError("cargo metadata did not produce valid JSON") from error
    return _package_roots(root, payload)


def check_cargo_shear_version(cargo: str, root: Path) -> None:
    try:
        completed = subprocess.run(
            [cargo, "shear", "--version"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise GateError(f"cargo-shear version could not be checked: {error}") from error
    if completed.returncode != 0:
        raise GateError(f"cargo-shear version check failed with exit {completed.returncode}")
    version = re.escape(EXPECTED_CARGO_SHEAR_VERSION)
    version_patterns = (re.compile(rf"\bcargo-shear\s+{version}\b"),
                        re.compile(rf"\bversion:\s*{version}\b", re.IGNORECASE))
    if not any(pattern.search(completed.stdout) for pattern in version_patterns):
        raise GateError(
            f"unsupported cargo-shear version; expected {EXPECTED_CARGO_SHEAR_VERSION}: "
            f"{completed.stdout.strip()}"
        )


def run_cargo_shear(root: Path, cargo: str) -> dict[str, object]:
    """Run cargo-shear; a launch failure is never converted into a passing report."""
    check_cargo_shear_version(cargo, root)
    package_roots = run_cargo_metadata(root, cargo)
    try:
        completed = subprocess.run(
            [cargo, "shear", "--locked", "--check-test-targets", "--format=json"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise GateError(f"cargo-shear could not be started: {error}") from error
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise GateError("cargo-shear did not produce valid JSON") from error
    return evaluate_report(root, payload, package_roots, tool_exit=completed.returncode, tool_stderr=completed.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--cargo", default="cargo")
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        if not root.is_dir() or args.root.is_symlink():
            raise GateError("--root must be a real directory")
        result = run_cargo_shear(root, args.cargo)
    except (OSError, GateError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, separators=(",", ":"))
    sys.stdout.write("\n")
    return 1 if result["status"] == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())
