"""Independent API fixture for the published HTML owner proof tests."""
from __future__ import annotations

from collections.abc import Callable

import html_owner_proof

SOURCE = "a" * 40
HEAD = "b" * 40
TREE = "c" * 40
PULL = 19
RUN = 49855226396
JOB = 153638483597
VISUAL_JOB = 153625012290
VISUAL_JOB_STEPS = (
    "Verify HTML validation scripts",
    "Verify the final table comparison before the catalog",
    "Compare HTML against Chrome for the authorized release phase",
    "Compare HTML interactions against Chrome",
    "Upload HTML comparison evidence",
    "Upload HTML interaction evidence",
)


def steps(*names: str) -> list[dict[str, object]]:
    return [{"name": name, "conclusion": "success"} for name in names]


def responses(performance_steps: list[dict[str, object]]) -> dict[str, dict[str, object]]:
    api = html_owner_proof.API
    return {
        f"{api}/pulls/{PULL}": {
            "merged": True,
            "merge_commit_sha": SOURCE,
            "head": {"sha": HEAD},
            "base": {"ref": "main"},
        },
        f"{api}/git/commits/{SOURCE}": {"sha": SOURCE, "tree": {"sha": TREE}},
        f"{api}/git/commits/{HEAD}": {"sha": HEAD, "tree": {"sha": TREE}},
        f"{api}/actions/runs/{RUN}": {
            "path": html_owner_proof.WORKFLOW,
            "event": "pull_request",
            "id": RUN,
            "head_sha": HEAD,
            "conclusion": "success",
            "head_repository": {"full_name": html_owner_proof.REPO},
        },
        f"{api}/actions/jobs/{JOB}": {
            "name": html_owner_proof.JOB,
            "head_sha": HEAD,
            "id": JOB,
            "run_id": RUN,
            "conclusion": "success",
            "steps": performance_steps,
        },
        f"{api}/actions/jobs/{VISUAL_JOB}": {
            "name": "HTML Chrome fidelity (Linux x64)",
            "head_sha": HEAD,
            "id": VISUAL_JOB,
            "run_id": RUN,
            "conclusion": "success",
            "steps": steps(*VISUAL_JOB_STEPS),
        },
    }


def request(performance_steps: list[dict[str, object]]) -> Callable[[str], object]:
    values = responses(performance_steps)

    def fetch(url: str) -> object:
        return values[url]

    return fetch


def evidence() -> dict[str, object]:
    return {
        "head": HEAD,
        "tree": TREE,
        "pull": PULL,
        "run": RUN,
        "job": JOB,
        "visual_job": VISUAL_JOB,
    }
