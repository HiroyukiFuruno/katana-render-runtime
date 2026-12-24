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


LOOKUP = 158796202180
CHECKOUT = "Checkout exact measurement source"
SETUP = "Run ./.github/actions/html-performance-setup"
REPORT = "Report local HTML performance evidence"
CAPTURE = "Measure HTML on Apple Silicon"
TREE_URL = f"{html_owner_proof.API}/git/trees/{TREE}?recursive=1"
LOOKUP_URL = f"{html_owner_proof.API}/actions/jobs/{LOOKUP}"
VISUAL_URL = f"{html_owner_proof.API}/actions/jobs/{VISUAL_JOB}"
JOB_URL = f"{html_owner_proof.API}/actions/jobs/{JOB}"


def release(version: str = "0.4.26") -> dict[str, object]:
    return {"repository": html_owner_proof.REPO, "source_sha": SOURCE, "version": version}


def composite(fresh: bool = False) -> dict[str, dict[str, object]]:
    values = responses(steps(CHECKOUT, SETUP, CAPTURE) if fresh else steps(REPORT))
    values[f"{html_owner_proof.API}/actions/runs/{RUN}"]["run_attempt"] = 1
    values[JOB_URL]["run_attempt"] = 1
    values[VISUAL_URL].update(
        run_attempt=1, steps=steps(
            "Run actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
            "Run ./.github/actions/html-visual",
        ),
    )
    values[LOOKUP_URL] = {
        **values[JOB_URL], "id": LOOKUP, "name": "verify-performance", "steps": steps(CHECKOUT, SETUP),
    }
    blobs = {
        ".github/workflows/html-native.yml": "35559995ec70abb2b7616790b13d5b64d1e28e75",
        ".github/actions/html-visual/action.yml": "ad2cbc631338aec9b2c5be968dfbf346203ee22f",
        ".github/actions/html-performance-setup/action.yml": "27cfb94d52ed0285704d869158e2e30a2bc9fdd7",
        ".github/actions/html-performance-capture/action.yml": "35e4c85aa7f1e08776469b308bf0a3d0539e5d82",
        "scripts/release/html-performance-publication-mode.sh": "a1e81c833919b1c81c747ad94f93a1651f466d89",
        "scripts/release/html-fidelity-policy.json": "4036cf438826bebeb78c1ea933cdd28491c12d7c",
    }
    values[TREE_URL] = {
        "sha": TREE, "truncated": False, "tree": [
            {"path": path, "type": "blob", "mode": "100644", "sha": sha} for path, sha in blobs.items()
        ],
    }
    return values


def mismatches() -> list[tuple[str, dict[str, object]]]:
    return [
        (LOOKUP_URL, {"steps": steps(CHECKOUT)}), (LOOKUP_URL, {"conclusion": "failure"}),
        (LOOKUP_URL, {"head_sha": SOURCE}), (LOOKUP_URL, {"run_id": RUN + 1}),
        (LOOKUP_URL, {"run_attempt": 2}), (LOOKUP_URL, {"name": "another"}),
        (VISUAL_URL, {"run_attempt": 2}), (VISUAL_URL, {"steps": steps("Run ./.github/actions/html-visual")}),
        (JOB_URL, {"steps": steps("Report local HTML visual evidence")}),
        (JOB_URL, {"steps": steps(REPORT, CAPTURE)}), (JOB_URL, {"run_attempt": 2}),
        (TREE_URL, {"sha": SOURCE}), (TREE_URL, {"truncated": True}), (TREE_URL, {"tree": []}),
    ]
