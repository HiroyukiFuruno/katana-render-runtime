"""Merge a verified correction PR into its release branch, never into master."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

from full_check_admission import verify_ready_pr_review


REPOSITORY = "HiroyukiFuruno/katana-render-runtime"
BRANCH = re.compile(r"release/os-fix-(v[0-9]+\.[0-9]+\.[0-9]+)-[1-9][0-9]*")
PLATFORMS = {"linux": "Linux", "macos": "Darwin", "windows": "Windows"}


def gh(*args: str) -> str:
    return subprocess.check_output(["gh", *args, "--repo", REPOSITORY], text=True)


def object_json(text: str) -> dict[str, object]:
    value: object = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("GitHub/evidence response is not a JSON object")
    return {str(key): item for key, item in value.items()}


def validate(pr: dict[str, object], run: dict[str, object], receipt: dict[str, object], target_os: str) -> None:
    branch = BRANCH.fullmatch(str(pr.get("headRefName")))
    if branch is None or pr.get("baseRefName") != f"release/{branch[1]}":
        raise ValueError("correction PR must target its versioned release branch")
    if pr.get("state") != "OPEN" or pr.get("isDraft") is not False:
        raise ValueError("correction PR must be Open and Ready")
    if pr.get("isCrossRepository") is not False or pr.get("reviewDecision") == "CHANGES_REQUESTED":
        raise ValueError("correction PR violates repository/review scope")
    if (run.get("event") != "workflow_dispatch" or run.get("headBranch") != "release/verify"
            or run.get("workflowName") != "OS limited fix" or run.get("conclusion") != "success"):
        raise ValueError("target verification must be a successful manual verify run")
    if receipt.get("base") != pr.get("baseRefOid") or receipt.get("head") != pr.get("headRefOid"):
        raise ValueError("target evidence does not match current PR base and head")
    if receipt.get("phase") != "target" or receipt.get("os") != PLATFORMS[target_os]:
        raise ValueError("target evidence has the wrong OS or phase")
    measured = receipt.get("measured_lines")
    if (type(measured) is not int or measured < 0 or receipt.get("missed_lines") != 0
            or receipt.get("unmapped") != [] or receipt.get("diff_coverage") != (100 if measured else None)):
        raise ValueError("target evidence has missing executable coverage")


def read_pr(number: str) -> dict[str, object]:
    fields = "baseRefName,headRefName,baseRefOid,headRefOid,state,isDraft,isCrossRepository,reviewDecision"
    return object_json(gh("pr", "view", number, "--json", fields))


def verify_review(number: str, head: str, directory: Path) -> None:
    if not number.isdecimal():
        raise ValueError("PR number must be numeric")
    pull = object_json(subprocess.check_output(
        ["gh", "api", f"repos/{REPOSITORY}/pulls/{number}"], text=True))
    pull_head = pull.get("head")
    if not isinstance(pull_head, dict) or pull_head.get("sha") != head:
        raise ValueError("review PR does not match candidate HEAD")
    event = directory / "review-event.json"
    event.write_text(json.dumps({"number": int(number), "pull_request": pull}), encoding="utf-8")
    review = verify_ready_pr_review(Path.cwd(), event, REPOSITORY)
    if (review.get("review_complete") is not True or review.get("unresolved_threads") != 0
            or review.get("formal_changes_requested") != 0 or review.get("review_head_sha") != head):
        raise ValueError("correction PR review is not complete for the candidate HEAD")


def merge(number: str, run_id: str, target_os: str, apply: bool) -> None:
    pr = read_pr(number)
    run = object_json(gh("run", "view", run_id, "--json", "event,headBranch,workflowName,conclusion"))
    head = str(pr.get("headRefOid"))
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError("PR does not have an exact head SHA")
    with tempfile.TemporaryDirectory(prefix="krr-os-fix-receipt-") as directory:
        gh("run", "download", run_id, "--name", f"os-limited-fix-{head}", "--dir", directory)
        receipt = object_json((Path(directory) / "receipt.json").read_text(encoding="utf-8"))
        validate(pr, run, receipt, target_os)
        verify_review(number, head, Path(directory))
    if read_pr(number) != pr:
        raise ValueError("correction PR changed while checking target verification")
    if apply:
        gh("pr", "merge", number, "--match-head-commit", head, "--merge")
    print(f"OS correction PR #{number}: {'merged' if apply else 'verified'} at {head}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pr", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--os", required=True, choices=sorted(PLATFORMS))
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    merge(args.pr, args.run, args.os, args.apply)


if __name__ == "__main__":
    main()
