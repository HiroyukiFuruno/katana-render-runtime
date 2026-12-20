from __future__ import annotations

import re
from pathlib import Path
from datetime import datetime
from html_evidence_acceptance import _require_html84_acceptance
from html_evidence_policy import PendingEvidence
from html_evidence_types import GitQuery, JsonObject
from html_evidence_values import _integer, _object, _objects, _text, require
from html_evidence_verification import _verify


def _verify_catalog_diagnostic(directory: Path, root: Path, *,
                               git_query: GitQuery | None = None) -> JsonObject:
    result = _verify(directory, root, git_query=git_query, require_catalog=True,
                     diagnostic_catalog=True)
    _require_html84_acceptance(
        _object(result.get("htmlStage90"), "HTML84 diagnostic result"), diagnostic=True,
    )
    return result


def _verify_legacy_diagnostic(directory: Path, root: Path, *,
                              git_query: GitQuery | None = None) -> JsonObject:
    return _verify(directory, root, git_query=git_query, require_catalog=False)


def latest_acquisition_generation(runs: list[JsonObject]) -> JsonObject:
    if not runs:
        raise PendingEvidence("current-source CI run has not started")
    for run in runs:
        require(_integer(run.get("id"), "CI run id") > 0 and _integer(run.get("run_attempt"), "CI attempt") > 0, "invalid CI generation")
        started = _text(run.get("run_started_at"), "CI generation start time")
        require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", started) is not None, "invalid CI generation start time")
        try:
            datetime.strptime(started, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError as error:
            raise ValueError("invalid CI generation start time") from error
    latest_start = max(_text(run["run_started_at"], "CI generation start time") for run in runs)
    latest = [run for run in runs if run["run_started_at"] == latest_start]
    require(len(latest) == 1, "ambiguous latest CI generation")
    return latest[0]


def _require_acquisition_jobs(jobs: JsonObject, run_id: int) -> list[JsonObject]:
    rows = _objects(jobs["jobs"], "CI jobs")
    require(jobs["total_count"] == len(rows), "incomplete current CI jobs")
    for name in ("Test and Build (ubuntu-latest, linux64)", "Test and Build (mac-arm64)",
                 "Test and Build (windows-latest, win64)", "Native paired HTML time and RSS nonregression"):
        matches = [job for job in rows if job["name"] == name]
        require(len(matches) == 1 and matches[0]["run_id"] == run_id
                and matches[0]["status"] == "completed" and matches[0]["conclusion"] == "success",
                f"current producer dependency did not succeed: {name}")
    return rows


def _completed_pr_binding(run: JsonObject, repository: str, head: str) -> tuple[int, str] | None:
    if run.get("event") != "pull_request":
        return None
    repo, bindings = run.get("repository"), run.get("pull_requests")
    if (not isinstance(repo, dict) or repo.get("full_name") != repository
            or not isinstance(bindings, list) or len(bindings) != 1
            or not isinstance(bindings[0], dict)):
        return None
    binding = bindings[0]
    number, base, pr_head = binding.get("number"), binding.get("base"), binding.get("head")
    if (type(number) is not int or number <= 0 or not isinstance(base, dict)
            or not isinstance(pr_head, dict) or pr_head.get("sha") != head):
        return None
    base_sha = base.get("sha")
    if not isinstance(base_sha, str) or re.fullmatch(r"[a-f0-9]{40}", base_sha) is None:
        return None
    return number, base_sha
