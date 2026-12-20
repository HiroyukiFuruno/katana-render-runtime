"""列挙結果だけで再利用を許可せず、identity側の採用判定と境界を保つ。"""
from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import html_performance_inventory as physical_inventory
import runtime_script_profiles as profiles
from runtime_script_fingerprint_files import (
    ORCHESTRATION_METADATA, OVERRIDES, _adapter_inventory, _checked_inventory,
    _config_absence, _digest, _regular_record,
)
from runtime_script_fingerprint_quality import collect_quality_inputs as collect_quality_inputs

SCHEMA = "krr-tool-fingerprint-input-diagnostic-v1"
PROFILE = "runtime-unused-tool-fingerprint"
SEMANTIC_SCOPE = "krr-tool-fingerprint-profile-inputs-v1"
ALLOWED_RUNTIME_NAMES = frozenset(("BUN_CONFIG_NO_CLEAR_TERMINAL", "NODE_ENV",
                                   "NODE_REPL_TRUSTED_BROWSER_CLIENT_SHA256S"))
PROBE = "scripts/runtime-bundles/runtime-tool-fingerprint-input-probe.ts"
REVIEWED_SOURCES = {
    "scripts/runtime-bundles/runtime-bundle-tool-fingerprint_test.ts": "c3310ba77ad0a76f21b4119370f5fa9d78c816c441fc792ed33a2f26d6326fe5",
    "scripts/runtime-bundles/runtime-bundle-tool-fingerprint.ts": "b2f734840251199f02372fec8201510276811d880e9976ad8910438c4b52768c",
    PROBE: "5a27a1ae123f3668751caf1a35180a1266798a2329db57225693c5ac41523612",
    "scripts/runtime-bundles/tool-fingerprint-fixture.ts": "dcdd20a82f301608f96ac892f11016a03bbebebe2263e1092a9f3017b8515dfe",
}
SOURCE_FILES = (
    *REVIEWED_SOURCES,
    "package.json",
    "bun.lock",
    "tsconfig.json",
    "Justfile",
    "moon.yml",
    "scripts/mermaid/native-source-manifest.ts",
    "scripts/mermaid/native-build-receipt.ts",
    "scripts/mermaid/mermaid-pair-manifest.ts",
)

QUALITY_PROFILES = frozenset(profiles.QUALITY_SCRIPT_PROFILES)


def reviewed_source_records(repo: Path) -> list[dict[str, object]]:
    records = {name: _regular_record(repo, name) for name in SOURCE_FILES}
    if any(records[name].get("sha256") != digest for name, digest in REVIEWED_SOURCES.items()):
        raise ValueError("reviewed_source_changed")
    return list(records.values())


def collect(repo: Path, environment: Mapping[str, str]) -> dict[str, object]:
    """入力列挙に採用権限を持たせず、再利用判定との分離を維持する。"""
    result: dict[str, object] = {"schema": SCHEMA, "profile": PROFILE, "cacheable": False,
                                 "admission": "candidate-only"}
    try:
        if not repo.is_absolute() or repo.resolve(strict=True) != repo:
            raise ValueError("repository_not_canonical")
        unknown_runtime = [name for name in environment if (name.startswith("BUN_") or
                           name.startswith("NODE_")) and name not in ALLOWED_RUNTIME_NAMES]
        if any(environment.get(name) for name in OVERRIDES) or unknown_runtime:
            raise ValueError("unsupported_override")
        if any(value and (name.startswith("LD_") or name.startswith("DYLD_"))
               for name, value in environment.items()):
            raise ValueError("unsupported_loader_override")
        if environment.get("NODE_ENV", "") not in ("", "test", "development", "production"):
            raise ValueError("unsupported_node_env_mode")
        home = Path(environment.get("HOME", ""))
        if not home.is_absolute() or home.resolve(strict=True) != home:
            raise ValueError("home_not_canonical")
        absence = _config_absence(repo, home, environment)
        source_before = reviewed_source_records(repo)
        result_process = subprocess.run(
            ["bun", PROBE], cwd=repo, env=dict(environment),
            capture_output=True, check=False,
        )
        if result_process.returncode != 0:
            raise ValueError("resolver_unavailable")
        resolved = json.loads(result_process.stdout)
        if not isinstance(resolved, dict) or set(resolved) != {
            "zod", "utils", "cli", "moon", "libc", "bun", "platform", "arch"
        }:
            raise ValueError("resolver_shape_unsupported")
        if not isinstance(resolved["platform"], str) or not isinstance(resolved["arch"], str):
            raise ValueError("platform_shape_unsupported")
        if not isinstance(resolved["bun"], str) or not Path(resolved["bun"]).is_absolute():
            raise ValueError("bun_path_invalid")
        bun = Path(resolved["bun"]).resolve(strict=True)
        bun_record = physical_inventory._file_row(bun, bun.parent)
        node_modules = (repo / "node_modules").resolve(strict=True)
        if not node_modules.is_relative_to(repo):
            raise ValueError("node_modules_outside_repository")
        packages = [node_modules / "zod", node_modules / "@moonrepo" / "cli"]
        for key in ("zod", "utils", "cli", "moon"):
            value = resolved[key]
            if not isinstance(value, str) or not Path(value).is_absolute():
                raise ValueError("resolver_path_invalid")
            actual = Path(value).resolve(strict=True)
            if not actual.is_relative_to(node_modules) or not actual.is_file():
                raise ValueError("resolver_outside_installed_packages")
            if key == "zod" and not actual.is_relative_to(packages[0]):
                raise ValueError("zod_resolver_outside_package")
            if key in ("utils", "cli") and not actual.is_relative_to(packages[1]):
                raise ValueError("moon_resolver_outside_package")
            if key == "moon":
                if not actual.parent.name.startswith("core-") or actual.parent.parent != node_modules / "@moonrepo":
                    raise ValueError("moon_platform_package_invalid")
                if not (actual.parent / "package.json").is_file():
                    raise ValueError("moon_platform_manifest_missing")
                packages.append(actual.parent)
        if (sys.platform == "linux") != (resolved["libc"] is not None):
            raise ValueError("libc_platform_mismatch")
        if resolved["libc"] is not None:
            if not isinstance(resolved["libc"], str):
                raise ValueError("libc_resolver_invalid")
            libc = Path(resolved["libc"]).resolve(strict=True)
            if not libc.is_relative_to(node_modules / "detect-libc"):
                raise ValueError("libc_resolver_outside_package")
            packages.append(node_modules / "detect-libc")
        inventories = [_checked_inventory(path, node_modules) for path in packages]
        adapter_inventory = _adapter_inventory(repo)
        if source_before != [_regular_record(repo, item) for item in SOURCE_FILES]:
            raise ValueError("source_changed_during_inventory")
        if absence != _config_absence(repo, home, environment):
            raise ValueError("configuration_changed_during_inventory")
        repeated = subprocess.run(["bun", PROBE], cwd=repo, env=dict(environment),
                                  capture_output=True, check=False)
        if repeated.returncode != 0 or json.loads(repeated.stdout) != resolved:
            raise ValueError("resolver_changed_during_inventory")
        if (source_before != [_regular_record(repo, item) for item in SOURCE_FILES]
                or inventories != [_checked_inventory(path, node_modules) for path in packages]
                or adapter_inventory != _adapter_inventory(repo)
                or absence != _config_absence(repo, home, environment)):
            raise ValueError("inputs_changed_during_resolver")
        semantic_environment = {key: value for key, value in environment.items()
                                if key not in ORCHESTRATION_METADATA}
        components = {"sources": _digest(source_before), "packages": _digest(inventories),
                      "resolver": _digest(resolved), "bun": _digest(bun_record),
                      "configurationAbsence": _digest(absence), "adapter": _digest(adapter_inventory),
                      "semanticEnvironment": _digest(semantic_environment)}
        result.update({"inventorySha256": _digest({"sources": source_before, "packages": inventories,
                                                   "resolved": resolved, "bun": bun_record, "absent": absence,
                                                   "adapter": adapter_inventory, "scope": SEMANTIC_SCOPE,
                                                   "environmentSha256": components["semanticEnvironment"]}),
                       "componentDigests": components,
                       "semanticEnvironmentNames": sorted(semantic_environment),
                       "inputsCollected": True, "missReason": "diagnostic_not_admitted"})
    except ValueError as error:
        reason = str(error)
        result.update({"inputsCollected": False, "missReason": reason if reason.isidentifier()
                       else "input_collection_rejected"})
    except (OSError, TypeError):
        result.update({"inputsCollected": False, "missReason": "input_collection_unavailable"})
    return result


if __name__ == "__main__":
    # 検査の開始前に不一致を拒否する。実行時にも同じ照合と変更検出を行う。
    reviewed_source_records(Path(__file__).resolve().parents[2])
