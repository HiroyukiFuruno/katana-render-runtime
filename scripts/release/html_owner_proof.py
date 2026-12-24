"""Confirm that the published HTML tree passed both visual and paired measurement jobs."""
from __future__ import annotations

from collections.abc import Callable
from typing import cast

import html_owner_actions
from module_proof import fetch, object_value

REPO = "HiroyukiFuruno/katana-render-html"
API = f"https://api.github.com/repos/{REPO}"
WORKFLOW = ".github/workflows/html-native.yml"
JOB = "Native paired HTML time and RSS nonregression"
VISUAL_JOB = "HTML Chrome fidelity (Linux x64)"
VISUAL_STEPS = {
    "Verify HTML validation scripts",
    "Verify the final table comparison before the catalog",
    "Compare HTML against Chrome for the authorized release phase",
    "Compare HTML interactions against Chrome",
    "Upload HTML comparison evidence",
    "Upload HTML interaction evidence",
}
REUSE = {"Verify optional local HTML performance evidence", "Report local HTML performance evidence"}
FRESH = {
    "Capture all 84 HTML catalog conditions", "Verify all 84 HTML images and font identities",
    "Measure all 84 catalog conditions against baseline", "Verify paired performance and RSS nonregression",
}


def positive_id(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("invalid HTML evidence ID")
    return value


def successful_steps(payload: dict[str, object]) -> set[str]:
    steps = payload.get("steps")
    if not isinstance(steps, list):
        raise ValueError("missing HTML step results")
    successful: set[str] = set()
    for value in steps:
        step = object_value(value, "HTML step")
        name = step.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("invalid HTML step name")
        if step.get("conclusion") == "success":
            successful.add(name)
    return successful


def verify_steps(payload: dict[str, object]) -> None:
    successful = successful_steps(payload)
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
    visual_id = positive_id(evidence.get("visual_job"))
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

    legacy = row.get("version") == "0.4.26"
    attempt = None if legacy else positive_id(run.get("run_attempt"))

    def verified_job(number: int, name: str) -> dict[str, object]:
        job = object_value(request(f"{API}/actions/jobs/{number}"), name)
        if (job.get("name") != name or job.get("head_sha") != head or job.get("id") != number
                or job.get("run_id") != run_id or job.get("conclusion") != "success"):
            raise ValueError(f"{name} was not successful for this PR")
        if not legacy and positive_id(job.get("run_attempt")) != attempt:
            raise ValueError("HTML workflow attempt differs")
        return job

    performance = verified_job(job_id, JOB)
    visual = successful_steps(verified_job(visual_id, VISUAL_JOB))
    if legacy:
        verify_steps(performance)
        if not VISUAL_STEPS <= visual:
            raise ValueError("incomplete HTML visual or interaction evidence")
        return

    verification = None
    if "verification_job" in evidence:
        lookup = verified_job(positive_id(evidence["verification_job"]), "verify-performance")
        verification = successful_steps(lookup)
    html_owner_actions.verify_steps(successful_steps(performance), visual, verification)
    html_owner_actions.verify_tree(request(f"{API}/git/trees/{tree}?recursive=1"), tree)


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
    print("HTML visual, interaction and performance evidence matches the published source tree.")


if __name__ == "__main__":
    main()
