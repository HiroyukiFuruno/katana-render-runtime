#!/usr/bin/env python3
"""Select the explicitly authorized HTML release phase and bind it to source."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = Path("scripts/release/html-fidelity-policy.json")
ACTION_PATHS = tuple(
    Path(".github/actions") / name / "action.yml" for name in (
        "asset-tests",
        "automation-contracts",
        "automation-source",
        "html-owner",
        "linux-contracts",
        "native-checks",
        "native-tools",
        "preflight-tools",
        "quality-evidence",
        "runtime-assets",
        "source-quality",
        "validation-scope",
    )
)
SOURCE_PATHS = (
    *ACTION_PATHS,
    Path(".github/workflows/test-and-build.yml"), Path("scripts/release/verify_ci_quality_evidence.py"),
    POLICY_PATH, Path("scripts/release/html_fidelity_policy.py"), Path("Justfile"),
    *(Path("scripts/just") / (name + ".just") for name in (
        "rust-quality", "runtime-bundles", "runtime-audit", "html-fidelity", "automation",
        "release", "html-performance", "plantuml", "mermaid", "drawio",
    )),
    Path("scripts/html/fidelity-suite.ts"), Path("scripts/html/interim-feature-results.ts"),
    Path("scripts/html/fidelity-acceptance-cli.ts"),
    Path("scripts/html/feature-catalog.ts"), Path("scripts/html/fidelity-phase.ts"),
    Path("scripts/html/dynamic-fidelity.ts"), Path("scripts/html/visual-state-fidelity.ts"),
    Path("tests/fixtures/html/feature-catalog.json"),
)


def select_html_policy(version: str, source_ref: str, root: Path = ROOT) -> dict[str, object]:
    raw = (root / POLICY_PATH).read_bytes()
    policy = json.loads(raw)
    interim_release = {
        "version": "0.4.24", "phase": "interim", "threshold": 90,
        "authorization": "https://github.com/HiroyukiFuruno/katana-render-runtime/issues/109",
    }
    release95 = {
        "workBranch": "release/html-fidelity-106", "preReleaseVersion": "0.4.24",
        "version": "0.4.25", "phase": "release95", "threshold": 95,
        "authorization": "https://github.com/HiroyukiFuruno/katana-render-runtime/issues/134",
    }
    release95_continuations = {
        "0.4.26": "https://github.com/HiroyukiFuruno/katana-render-runtime/issues/138",
        "0.4.27": "https://github.com/HiroyukiFuruno/katana-render-runtime/issues/149",
    }
    required = {
        "schema": 1, "defaultPhase": "final", "interimRelease": interim_release,
        "release95": release95, "release95Continuations": release95_continuations,
    }
    if json.dumps(policy, sort_keys=True) != json.dumps(required, sort_keys=True):
        raise ValueError("invalid or unauthorized HTML fidelity release policy")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("invalid release version")
    release95_work_refs = {release95["workBranch"], f"refs/heads/{release95['workBranch']}"}
    interim_refs = {
        "release/v0.4.24", "refs/heads/release/v0.4.24", "master", "refs/heads/master",
        "refs/tags/v0.4.24",
    }
    verification_refs = {"release/verify", "refs/heads/release/verify"}
    if source_ref not in verification_refs and source_ref.startswith(("release/v", "refs/heads/release/v", "refs/tags/v")):
        if source_ref.rsplit("v", 1)[1] != version:
            raise ValueError("release source ref and package version differ")
    branch_authorizations = {str(release95["version"]): str(release95["authorization"]), **release95_continuations}
    release95_authorization: str | None = None
    if source_ref in release95_work_refs and version in {release95["preReleaseVersion"], release95["version"]}:
        release95_authorization = str(release95["authorization"])
    elif source_ref in {f"release/v{version}", f"refs/heads/release/v{version}"}:
        release95_authorization = branch_authorizations.get(version)
    source_hash = hashlib.sha256()
    for name in SOURCE_PATHS:
        source_hash.update(str(name).encode() + b"\0" + (root / name).read_bytes() + b"\0")
    authorization: str | None
    if release95_authorization is not None:
        phase, threshold, authorization = "release95", 95, release95_authorization
    elif version == interim_release["version"] and source_ref in interim_refs:
        phase, threshold, authorization = "interim", 90, str(interim_release["authorization"])
    else:
        phase, threshold, authorization = "final", 99, None
    return {"phase": phase, "threshold": threshold,
            "version": version, "authorization": authorization,
            "policy_sha256": hashlib.sha256(raw).hexdigest(), "source_sha256": source_hash.hexdigest()}


def workspace_version(root: Path = ROOT) -> str:
    import tomllib
    value = tomllib.loads((root / "Cargo.toml").read_text())["workspace"]["package"]["version"]
    if not isinstance(value, str):
        raise ValueError("workspace version is not a string")
    return value


def evidence_policy_version(source_ref: str, root: Path = ROOT) -> str:
    if re.fullmatch(r"release/v\d+\.\d+\.\d+", source_ref):
        return source_ref.removeprefix("release/v")
    return workspace_version(root)


def fidelity_recipe_for_phase(phase: object) -> str:
    recipes = {
        "final": "html-fidelity-check",
        "interim": "html-fidelity-interim-check",
        "release95": "html-fidelity-release95-check",
    }
    if not isinstance(phase, str) or phase not in recipes:
        raise ValueError("unsupported HTML fidelity recipe phase")
    return recipes[phase]


def assert_head_source_binding(head_sha: str, root: Path = ROOT) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", head_sha):
        raise ValueError("invalid current source HEAD")
    # merge checkout も、選択・比較契約が現在の PR HEAD と一致する場合だけ再利用する。
    for name in (*SOURCE_PATHS, Path("Cargo.toml")):
        expected = subprocess.check_output(["git", "show", f"{head_sha}:{name}"], cwd=root)
        if expected != (root / name).read_bytes():
            raise ValueError(f"HTML source differs from current HEAD: {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default=os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF"))
    parser.add_argument("--head-sha", default=os.environ.get("PR_HEAD_SHA") or os.environ.get("GITHUB_SHA"))
    parser.add_argument("--format", choices=("json", "recipe", "phase"), default="json")
    args = parser.parse_args()
    source_ref = args.ref or subprocess.check_output(["git", "symbolic-ref", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    if args.head_sha:
        assert_head_source_binding(args.head_sha)
    selection = select_html_policy(workspace_version(), source_ref)
    if args.format == "phase":
        print(selection["phase"])
    elif args.format == "recipe":
        print(fidelity_recipe_for_phase(selection["phase"]))
    else:
        print(json.dumps(selection, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
