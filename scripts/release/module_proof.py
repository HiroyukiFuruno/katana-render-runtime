#!/usr/bin/env python3
"""Verify published renderer crates and their owner CI provenance."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import subprocess
import tarfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import cast

from module_package_contract import verify_archive
from module_svg_provenance import ENGINE_VERSION

ROOT = Path(__file__).parents[2]
MANIFEST = ROOT / "docs/release/module-proofs.json"
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
EXPECTED = {
    "katana-render-contract": ("0.1.0", "HiroyukiFuruno/katana-render-contract", ".github/workflows/contract.yml"),
    "katana-render-support": ("0.1.0", "HiroyukiFuruno/katana-render-support", ".github/workflows/runtime-support.yml"),
    "katana-js-runtime": ("0.1.2", "HiroyukiFuruno/katana-js-runtime", ".github/workflows/js-runtime.yml"),
    "katana-svg-engine": (ENGINE_VERSION, "HiroyukiFuruno/katana-svg-engine", ".github/workflows/svg-engine.yml"),
    "katana-diagram-bridge": ("0.1.25", "HiroyukiFuruno/katana-svg-engine", ".github/workflows/svg-engine.yml"),
    "katana-render-drawio-assets": ("0.4.26", "HiroyukiFuruno/katana-render-drawio", ".github/workflows/drawio.yml"),
    "katana-render-drawio": ("0.4.27", "HiroyukiFuruno/katana-render-drawio", ".github/workflows/drawio.yml"),
    "katana-render-mermaid": ("0.4.26", "HiroyukiFuruno/katana-render-mermaid", ".github/workflows/mermaid-native.yml"),
    "katana-render-html": ("0.4.27", "HiroyukiFuruno/katana-render-html", ".github/workflows/html-native.yml"),
    "katana-render-mathjax": ("0.4.28", "HiroyukiFuruno/katana-render-mathjax", ".github/workflows/mathjax.yml"),
    "katana-render-plantuml": ("0.4.27", "HiroyukiFuruno/katana-render-plantuml", ".github/workflows/plantuml.yml"),
}
ALLOWED_KRR = {"katana-render-runtime", "katana-render-runtime-assets", "katana-render-runtime-cli"}
OWNER_WORKFLOW = ".github/workflows/test-and-build.yml"
PUBLISH_WORKFLOW = ".github/workflows/publish-crates.yml"
def run_number(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("invalid workflow run ID")
    return value

def object_value(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError(f"{label} must be an object")
    return cast(dict[str, object], value)
def fetch(url: str) -> object:
    headers = {"Accept": "application/json", "User-Agent": "katana-render-runtime-module-proof/1"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    if "api.github.com/" in url:
        path = url.split("api.github.com/", 1)[1]
        result = subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True)
        return cast(object, json.loads(result.stdout))
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return cast(object, json.loads(response.read()))
def bytes_fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "katana-render-runtime-module-proof/1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return bytes(response.read())
def crate_proof(name: str, version: str) -> dict[str, object]:
    payload = object_value(fetch(f"https://crates.io/api/v1/crates/{urllib.parse.quote(name)}/versions"), "versions response")
    versions = payload.get("versions", [])
    if not isinstance(versions, list):
        raise ValueError("versions response has invalid shape")
    rows = [object_value(item, "crate version") for item in versions]
    row = next((item for item in rows if item.get("num") == version), None)
    if row is None or not isinstance(row.get("checksum"), str) or row.get("yanked") is True:
        raise ValueError(f"missing crates.io version: {name} {version}")
    archive = bytes_fetch(f"https://crates.io/api/v1/crates/{name}/{version}/download")
    archive_sha = hashlib.sha256(archive).hexdigest()
    if archive_sha != row["checksum"]:
        raise ValueError(f"crate archive checksum mismatch: {name}")
    vcs_sha: object = None
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        verify_archive(ROOT, name, version, tar)
        member = next((item for item in tar.getmembers() if item.name == f"{name}-{version}/.cargo_vcs_info.json"), None)
        if member is not None:
            stream = tar.extractfile(member)
            if stream is not None:
                value = object_value(json.loads(stream.read()), ".cargo_vcs_info.json")
                git = object_value(value.get("git"), ".cargo_vcs_info.json git")
                vcs_sha = git.get("sha1")
                if git.get("dirty", False) is not False:
                    raise ValueError(f"published source has a dirty or invalid marker: {name}")
    if not isinstance(vcs_sha, str) or len(vcs_sha) != 40:
        raise ValueError(f"missing .cargo_vcs_info.json SHA: {name}")
    return {"version": version, "checksum": row["checksum"], "archive_sha256": archive_sha, "source_sha": vcs_sha}
def run_proof(repository: str, run_id: int, source_sha: str, workflow: str, event: str) -> dict[str, object]:
    run = object_value(fetch(f"https://api.github.com/repos/{repository}/actions/runs/{run_id}"), "workflow run")
    if run.get("id") != run_id or run.get("head_sha") != source_sha:
        raise ValueError(f"CI run identity mismatch: {repository} {run_id}")
    if run.get("path") != workflow or run.get("event") != event or run.get("status") != "completed" or run.get("conclusion") != "success":
        raise ValueError(f"CI run is not a successful required run: {repository} {run_id}")
    repository_info = object_value(run.get("repository"), "workflow repository")
    if repository_info.get("full_name") != repository:
        raise ValueError(f"CI run repository mismatch: {repository} {run_id}")
    return {"repository": repository, "workflow": workflow, "run_id": run_id, "head_sha": source_sha, "event": event, "conclusion": "success"}
def lock_proof(rows: dict[str, dict[str, object]]) -> dict[str, bool]:
    import tomllib

    lock = tomllib.loads((ROOT / "Cargo.lock").read_text(encoding="utf-8"))
    raw_packages = lock.get("package", [])
    if not isinstance(raw_packages, list):
        raise ValueError("Cargo.lock package list has invalid shape")
    packages = [object_value(item, "Cargo.lock package") for item in raw_packages]
    return lock_matches(rows, packages)


def lock_matches(rows: dict[str, dict[str, object]], packages: list[dict[str, object]]) -> dict[str, bool]:
    names = {item.get("name") for item in packages}
    unknown = {name for name in names if isinstance(name, str) and name.startswith("katana-render-")} - set(rows) - ALLOWED_KRR
    if unknown:
        raise ValueError(f"unregistered katana renderer in Cargo.lock: {sorted(unknown)}")
    result: dict[str, bool] = {}
    for name, row in rows.items():
        matches = [item for item in packages if item.get("name") == name and item.get("version") == row["version"]]
        all_versions = [item for item in packages if item.get("name") == name]
        result[name] = len(matches) == 1 and len(all_versions) == 1 and matches[0].get("source") == REGISTRY and matches[0].get("checksum") == row["checksum"]
    return result


def main() -> int:
    from module_workflows import additional_pushes

    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("write", "check"))
    args = parser.parse_args()
    if args.command == "write":
        from module_proof_record import build_manifest

        manifest = build_manifest()
        if not all(cast(dict[str, bool], manifest["lock_match"]).values()):
            raise SystemExit("Cargo.lock does not match the published registry proofs")
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    saved = object_value(json.loads(MANIFEST.read_text(encoding="utf-8")), "module proof manifest")
    if saved.get("schema") != 1 or saved.get("registry") != "crates.io" or saved.get("lock_path") != "Cargo.lock":
        raise SystemExit("module proof schema, registry, or lock_path is invalid")
    saved_crates = object_value(saved.get("crates"), "module proof crates")
    if set(saved_crates) != set(EXPECTED):
        raise SystemExit("module proof contains an unknown or missing crate")
    fresh: dict[str, dict[str, object]] = {}
    for name, (version, repository, workflow) in EXPECTED.items():
        proof = crate_proof(name, version)
        proof["repository"] = repository
        stored = object_value(saved_crates.get(name), f"module proof crate: {name}")
        if any(stored.get(key) != proof.get(key) for key in ("version", "checksum", "archive_sha256", "source_sha", "repository")) or stored.get("owner_workflow") != workflow:
            raise SystemExit(f"published crate proof changed: {name}")
        proof["owner_workflow"] = workflow
        ci = object_value(stored.get("ci"), f"module proof CI: {name}")
        publication = object_value(ci.get("publication"), f"module proof publication: {name}")
        if publication.get("workflow") != PUBLISH_WORKFLOW or publication.get("event") != "workflow_dispatch":
            raise SystemExit(f"publication workflow is not publish-crates.yml: {name}")
        owner_push = object_value(ci.get("owner_push"), f"module proof owner push: {name}")
        source_sha = cast(str, proof["source_sha"])
        def verify_push(run_id: int, path: str, repo: str = repository, sha: str = source_sha) -> dict[str, object]:
            return run_proof(repo, run_id, sha, path, "push")

        proof["ci"] = {
            "publication": run_proof(repository, run_number(publication["run_id"]), source_sha, PUBLISH_WORKFLOW, "workflow_dispatch"),
            "owner_push": verify_push(run_number(owner_push["run_id"]), workflow),
            "additional_pushes": additional_pushes(ci, workflow, verify_push),
        }
        fresh[name] = proof
    lock = lock_proof(fresh)
    if saved_crates != fresh or saved.get("lock_match") != lock or not all(lock.values()):
        raise SystemExit("module proof or Cargo.lock mismatch")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
