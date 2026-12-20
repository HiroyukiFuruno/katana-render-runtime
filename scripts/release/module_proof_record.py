"""Resolve immutable workflow run IDs for an explicit module manifest update."""
from typing import cast

from module_workflows import required
from module_proof import (
    EXPECTED, PUBLISH_WORKFLOW, crate_proof, fetch, lock_proof,
    object_value, run_number, run_proof,
)


def owner_ci_proof(repository: str, source_sha: str, workflow: str) -> dict[str, object]:
    workflow_name = workflow.rsplit("/", 1)[-1]
    payload = object_value(fetch(f"https://api.github.com/repos/{repository}/actions/workflows/{workflow_name}/runs?head_sha={source_sha}&per_page=100"), "workflow runs")
    runs = payload.get("workflow_runs", [])
    if not isinstance(runs, list):
        raise ValueError("workflow runs response has invalid shape")
    candidates = [object_value(item, "workflow run") for item in runs]
    candidates = [run for run in candidates if run.get("head_sha") == source_sha and run.get("event") == "push" and run.get("path") == workflow and run.get("status") == "completed" and run.get("conclusion") == "success" and object_value(run.get("repository"), "workflow repository").get("full_name") == repository]
    if not candidates:
        raise ValueError(f"successful owner push CI is absent: {repository} {source_sha}")
    run = sorted(candidates, key=lambda item: str(item.get("updated_at", "")), reverse=True)[0]
    return run_proof(repository, run_number(run["id"]), source_sha, workflow, "push")


def ci_proof(repository: str, source_sha: str, workflow: str) -> dict[str, object]:
    payload = object_value(fetch(f"https://api.github.com/repos/{repository}/actions/runs?head_sha={source_sha}&per_page=100"), "workflow runs")
    runs = payload.get("workflow_runs", [])
    if not isinstance(runs, list):
        raise ValueError("workflow runs response has invalid shape")
    candidates = [object_value(item, "workflow run") for item in runs]
    candidates = [run for run in candidates if run.get("head_sha") == source_sha and run.get("conclusion") == "success" and run.get("path") == PUBLISH_WORKFLOW and run.get("event") == "workflow_dispatch"]
    if not candidates:
        raise ValueError(f"successful publication CI is absent: {repository} {source_sha}")
    run = sorted(candidates, key=lambda item: str(item.get("updated_at", "")), reverse=True)[0]
    return {"publication": run_proof(repository, run_number(run["id"]), source_sha, PUBLISH_WORKFLOW, "workflow_dispatch"), "owner_push": owner_ci_proof(repository, source_sha, workflow),
            "additional_pushes": {path: owner_ci_proof(repository, source_sha, path) for path in required(workflow)}}


def build_manifest() -> dict[str, object]:
    crates: dict[str, dict[str, object]] = {}
    for name, (version, repository, workflow) in EXPECTED.items():
        proof = crate_proof(name, version)
        proof["repository"] = repository
        proof["ci"] = ci_proof(repository, cast(str, proof["source_sha"]), workflow)
        proof["owner_workflow"] = workflow
        crates[name] = proof
    lock = lock_proof(crates)
    return {"schema": 1, "registry": "crates.io", "lock_path": "Cargo.lock", "crates": crates, "lock_match": lock}
