from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from freshness_policy import (
    RUNTIME_CATALOG,
    RUNTIME_CATALOG_CLI,
    MERMAID_SANKEY_PATCH_INPUTS,
)
from freshness_model import (
    Package,
)
from freshness_metadata import (
    load_bun_lock,
)
from freshness_history import (
    _has_exact_frozen_inputs,
    _is_verified_frozen_js_resolution,
    _is_verified_v0425_bun_freeze,
    _is_verified_v0426_bun_freeze,
)


def js_packages(root: Path) -> list[Package]:
    lock = load_bun_lock(root / "bun.lock")
    entries = lock.get("packages", {})
    if not isinstance(entries, dict):
        raise ValueError("bun.lock is missing package resolution data")
    packages: list[Package] = []
    for name in sorted(entries):
        if not isinstance(name, str):
            raise ValueError("invalid bun.lock package name")
        entry = entries.get(name)
        if not isinstance(entry, list) or not entry or not isinstance(entry[0], str):
            raise ValueError(f"resolved JavaScript package missing from bun.lock: {name}")
        resolved_name, separator, resolved_version = entry[0].rpartition("@")
        if not separator or not resolved_name or not resolved_version:
            raise ValueError(f"invalid bun.lock package entry: {name}")
        if name == "katana-render-validation":
            revision = "aa849302d0bb5735e494a2183d073bb0a64fad4b"
            owner = "github:HiroyukiFuruno/katana-render-validation#"
            manifest = json.loads((root / "package.json").read_text(encoding="utf-8"))
            if (manifest["devDependencies"].get(name) != owner + revision
                    or entry[0] != f"{name}@{owner}{revision[:7]}"):
                raise ValueError("shared validation revision does not match its lock")
            continue
        packages.append(Package("JavaScript", resolved_name, resolved_version))
    return packages


def js_lock_is_latest_compatible(root: Path) -> bool:
    """Use Bun's resolver for direct and transitive JavaScript freshness."""
    package = root / "package.json"
    lock = root / "bun.lock"
    current = (package.read_bytes(), lock.read_bytes())
    if _is_verified_frozen_js_resolution(root, current):
        print("Verified JavaScript dependencies retained for the frozen v0.4.24 candidate.")
        return True
    verify_moon_version_pins(root, current[0])
    if _is_verified_v0426_bun_freeze(root, current):
        print("Verified JavaScript dependencies retained for the frozen v0.4.26 candidate.")
        return True
    if _is_verified_v0425_bun_freeze(root, current):
        print("Verified JavaScript dependencies retained for the frozen v0.4.25 candidate.")
        return True
    with tempfile.TemporaryDirectory() as temporary_directory:
        candidate = Path(temporary_directory)
        for source in (package, lock):
            shutil.copy2(source, candidate / source.name)
        completed = subprocess.run(
            ["bun", "update", "--latest", "!@moonrepo/*"], cwd=candidate, check=False,
            capture_output=True, text=True,
            timeout=120,
        )
        if completed.returncode != 0:
            raise ValueError(f"bun update failed: {completed.stderr.strip()}")
        proposed = ((candidate / package.name).read_bytes(), (candidate / lock.name).read_bytes())
        return current == proposed


def verify_moon_version_pins(root: Path, manifest: bytes) -> None:
    moon_packages = [package for package in js_packages(root) if package.name.startswith("@moonrepo/")]
    if not moon_packages:
        return
    version = json.loads(manifest).get("devDependencies", {}).get("@moonrepo/cli")
    workspace = (root / ".moon/workspace.yml").read_text(encoding="utf-8")
    constraints = re.findall(r"(?m)^versionConstraint:\s*['\"]=([^'\"]+)['\"]\s*$", workspace)
    if (not isinstance(version, str) or constraints != [version]
            or any(package.current != version for package in moon_packages)):
        raise ValueError("Moon versions differ between package.json, bun.lock and workspace.yml")


def runtime_assets(root: Path, patch_inputs: dict[Path, str] = MERMAID_SANKEY_PATCH_INPUTS) -> list[Package]:
    catalog = (root / RUNTIME_CATALOG).resolve(strict=True)
    cli = RUNTIME_CATALOG_CLI.resolve(strict=True)
    try:
        completed = subprocess.run(
            ["bun", "run", str(cli), "--freshness-catalog", str(catalog)],
            # Bun/TypeScript を所有するリポジトリからCLIを起動し、fixture側の
            # cwdによってAST compilerの解決先が変わらないようにする。
            cwd=RUNTIME_CATALOG_CLI.resolve().parents[2],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except OSError as exc:
        raise ValueError("runtime asset catalog AST CLI failed to start") from exc
    if completed.returncode != 0:
        detail = completed.stderr.strip()
        suffix = f": {detail}" if detail else ""
        raise ValueError(f"runtime asset catalog AST CLI exited with {completed.returncode}{suffix}")

    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("runtime asset catalog AST CLI returned duplicate JSON properties")
            result[key] = value
        return result

    payload = json.loads(completed.stdout, object_pairs_hook=unique_object)
    if not isinstance(payload, list) or not payload:
        raise ValueError("runtime asset catalog AST CLI must return a non-empty JSON array")
    assets: list[Package] = []
    seen_kinds: set[str] = set()
    required_keys = {"kind", "version", "latestUrl"}
    for item in payload:
        if not isinstance(item, dict) or set(item) != required_keys:
            raise ValueError("runtime asset catalog AST CLI returned an invalid entry schema")
        kind, version, latest_url = item["kind"], item["version"], item["latestUrl"]
        if (
            not isinstance(kind, str) or not kind.strip()
            or not isinstance(version, str) or not version.strip()
            or not isinstance(latest_url, str) or not latest_url.strip()
        ):
            raise ValueError("runtime asset catalog AST CLI returned an empty or non-string entry value")
        if kind in seen_kinds:
            raise ValueError("runtime asset catalog AST CLI returned duplicate asset kinds")
        seen_kinds.add(kind)
        patched_sankey = (
            kind == "mermaid" and version == "12.3.0"
            and latest_url == "https://registry.npmjs.org/mermaid/latest"
            and _has_exact_frozen_inputs(root, patch_inputs)
        )
        assets.append(Package(
            "Runtime asset", f"{kind}|{latest_url}", version,
            mermaid_sankey_hold_candidate=patched_sankey,
        ))
    return assets
