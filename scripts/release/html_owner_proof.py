"""Confirm that the published HTML tree passed the required paired measurement job."""
from __future__ import annotations

from collections.abc import Callable
from typing import cast

from module_proof import fetch, object_value

REPO = "HiroyukiFuruno/katana-render-html"
API = f"https://api.github.com/repos/{REPO}"
WORKFLOW = ".github/workflows/html-native.yml"
JOB = "Native paired HTML time and RSS nonregression"
REUSE = {"Verify optional local HTML performance evidence", "Report local HTML performance evidence"}
FRESH = {
    "Capture all 84 HTML catalog conditions", "Verify all 84 HTML images and font identities",
    "Measure all 84 catalog conditions against baseline", "Verify paired performance and RSS nonregression",
}


def positive_id(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("invalid HTML evidence ID")
    return value


def verify_steps(payload: dict[str, object]) -> None:
    steps = payload.get("steps")
    if not isinstance(steps, list):
        raise ValueError("missing HTML step results")
    successful = set()
    for value in steps:
        step = object_value(value, "HTML step")
        if step.get("conclusion") == "success":
            successful.add(step.get("name"))
    if not {"Checkout exact measurement source", "Verify HTML performance evidence regressions"} <= successful:
        raise ValueError("incomplete HTML performance verification")
    if not (REUSE <= successful or FRESH <= successful):
        raise ValueError("neither authenticated reuse nor full measurements passed")


def verify(row: dict[str, object], evidence: dict[str, object],
           request: Callable[[str], object] = fetch) -> None:
    if row.get("repository") != REPO:
        raise ValueError("unexpected HTML repository")
    published = row["source_sha"]
    head = evidence["head"]
    tree = evidence["tree"]
    for sha in (published, head, tree):
        if not isinstance(sha, str) or len(sha) != 40 or set(sha) - set("0123456789abcdef"):
            raise ValueError("invalid Git object ID")
    pull = positive_id(evidence["pull"])
    run_id = positive_id(evidence["run"])
    job_id = positive_id(evidence["job"])
    pr = object_value(request(f"{API}/pulls/{pull}"), "HTML pull")
    if (not pr.get("merged") or pr.get("merge_commit_sha") != published
            or object_value(pr.get("head"), "head").get("sha") != head
            or object_value(pr.get("base"), "base").get("ref") != "main"):
        raise ValueError("HTML release merge differs")
    for commit in (published, head):
        source = object_value(request(f"{API}/git/commits/{commit}"), "commit")
        if source.get("sha") != commit or object_value(source.get("tree"), "tree").get("sha") != tree:
            raise ValueError("HTML release tree differs from the measured PR")
    run = object_value(request(f"{API}/actions/runs/{run_id}"), "HTML workflow")
    if (run.get("path") != WORKFLOW or run.get("event") != "pull_request" or run.get("id") != run_id
            or run.get("head_sha") != head or run.get("conclusion") != "success"
            or object_value(run.get("head_repository"), "repository").get("full_name") != REPO):
        raise ValueError("unexpected HTML measurement workflow")
    job = object_value(request(f"{API}/actions/jobs/{job_id}"), "HTML paired job")
    if (job.get("name") != JOB or job.get("head_sha") != head or job.get("id") != job_id
            or job.get("run_id") != run_id or job.get("conclusion") != "success"):
        raise ValueError("HTML paired job was not successful for this PR")
    verify_steps(job)


def main() -> None:
    import json
    from module_proof import MANIFEST, lock_proof

    manifest = object_value(json.loads(MANIFEST.read_bytes()), "manifest")
    crates = object_value(manifest.get("crates"), "crates")
    if not all(lock_proof(cast(dict[str, dict[str, object]], crates)).values()):
        raise ValueError("HTML lock differs from module proofs")
    row = object_value(crates.get("katana-render-html"), "HTML crate")
    evidence = object_value(json.loads(MANIFEST.with_name("html-owner-proof.json").read_bytes()), "HTML proof")
    verify(row, evidence)
    print("HTML performance evidence matches the published source tree.")


if __name__ == "__main__":
    main()
