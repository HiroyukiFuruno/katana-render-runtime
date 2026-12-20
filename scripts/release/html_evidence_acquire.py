from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from html_evidence_diagnostic import _completed_pr_binding, _require_acquisition_jobs, latest_acquisition_generation
from html_evidence_git import git
from html_evidence_policy import PendingEvidence
from html_evidence_types import GitQuery, JsonObject
from html_evidence_values import _integer, _object, _objects, _text, read_json, require, sha256, unique_object


def acquire(directory: Path, root: Path, repository: str, current_producer: bool = False, *,
            git_query: GitQuery | None = None) -> JsonObject:
    from html_performance_memory_policy import CURRENT_ACCEPTANCE_POLICY_VERSION
    from html_performance_remote_admission import verify_authenticated_remote
    # 同一SHAの成功CI由来だけを取得し、証跡の欠落を環境変数で免除しない。
    require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository) is not None, "invalid repository")
    head = git(root, "rev-parse", "HEAD", git_query=git_query).strip()
    require(not directory.exists(), "acquisition destination already exists")
    def api(path: str) -> JsonObject:
        return _object(json.loads(subprocess.check_output(["gh", "api", path]), object_pairs_hook=unique_object), "GitHub response")
    pull: JsonObject
    pull_head: JsonObject
    pull_base: JsonObject
    if current_producer:
        # 自分のCIのpreflightだけが、既に成功した依存jobを全workflow完了前に読む。
        # 公開経路の取得は従来どおりcompleted/successのworkflowだけを受理する。
        require(os.environ.get("GITHUB_JOB") == "preflight" and os.environ.get("GITHUB_EVENT_NAME") == "pull_request", "current producer acquisition is only for PR preflight")
        event = read_json(Path(os.environ["GITHUB_EVENT_PATH"]))
        pull = _object(event["pull_request"], "pull request")
        pull_head = _object(pull["head"], "PR head")
        pull_base = _object(pull["base"], "PR base")
        require(pull["draft"] is False and pull_head["sha"] == head and _object(pull_head["repo"], "PR repository")["full_name"] == repository and pull_base["ref"] == "master" and re.fullmatch(r"release/v[0-9]+\.[0-9]+\.[0-9]+", _text(pull_head["ref"], "PR branch")) is not None, "current producer PR identity mismatch")
        run_id, attempt = int(os.environ["GITHUB_RUN_ID"]), int(os.environ["GITHUB_RUN_ATTEMPT"])
        require(run_id > 0 and attempt > 0, "invalid current CI generation")
        run = api(f"repos/{repository}/actions/runs/{run_id}")
        require(run["id"] == run_id and run["run_attempt"] == attempt and run["event"] == "pull_request" and run["path"] == ".github/workflows/test-and-build.yml" and _object(run["repository"], "CI repository")["full_name"] == repository and _object(run["head_repository"], "CI head repository")["full_name"] == repository, "current CI generation identity mismatch")
        require(any(binding["number"] == pull["number"] and _object(binding["head"], "CI PR head")["sha"] == head and _object(binding["base"], "CI PR base")["sha"] == pull_base["sha"] for binding in _objects(run["pull_requests"], "CI PR bindings")), "current CI PR head/base binding mismatch")
        jobs = api(f"repos/{repository}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100")
        job_rows = _require_acquisition_jobs(jobs, run_id)
    else:
        snapshot = api(f"repos/{repository}/actions/workflows/test-and-build.yml/runs?head_sha={head}&per_page=100")
        runs = _objects(snapshot["workflow_runs"], "workflow runs")
        require(type(snapshot["total_count"]) is int and snapshot["total_count"] == len(runs), "incomplete current-source workflow run page")
        runs = [r for r in runs if r["head_sha"] == head and _object(r["head_repository"], "CI head repository")["full_name"] == repository and r["path"] == ".github/workflows/test-and-build.yml"]
        run = latest_acquisition_generation(runs)
        if run["status"] != "completed":
            raise PendingEvidence("current-source CI/measurement is still running")
        require(run["conclusion"] == "success" and _integer(run["run_attempt"], "CI attempt") > 0, "latest exact-source CI attempt failed")
    if current_producer:
        runs_path = f"repos/{repository}/actions/workflows/test-and-build.yml/runs?event=pull_request&branch={pull_head['ref']}&per_page=100"
    else:
        runs_path = f"repos/{repository}/actions/workflows/test-and-build.yml/runs?head_sha={head}&per_page=100"
    def current_latest() -> JsonObject:
        snapshot = api(runs_path)
        rows = _objects(snapshot["workflow_runs"], "workflow runs")
        require(type(snapshot["total_count"]) is int and snapshot["total_count"] == len(rows), "incomplete current-source workflow run page")
        rows = [row for row in rows if _object(row["head_repository"], "CI head repository")["full_name"] == repository and row["path"] == ".github/workflows/test-and-build.yml"]
        if current_producer:
            rows = [row for row in rows if row.get("event") == "pull_request" and _object(row.get("repository", {}), "CI repository").get("full_name") == repository and any(binding.get("number") == pull["number"] and _object(binding.get("head", {}), "CI PR head").get("sha") == head and _object(binding.get("base", {}), "CI PR base").get("sha") == pull_base["sha"] for binding in _objects(row.get("pull_requests", []), "CI PR bindings"))]
        else:
            rows = [row for row in rows if row["head_sha"] == head]
        return latest_acquisition_generation(rows)
    if current_producer:
        require(current_latest() == run, "current producer is not latest exact-PR CI generation")
        from local_html_performance_evidence import ci_reused_local_evidence, verify_from_api
        if ci_reused_local_evidence(job_rows) and verify_from_api(
                repository, _integer(pull["number"], "PR number"),
                _text(pull_base["sha"], "PR base"), head):
            require(current_latest() == run, "current producer generation changed")
            directory.mkdir(parents=True)
            (directory / "acquisition.json").write_text(json.dumps({
                "kind": "owner-local-html-performance", "head": head, "runId": run["id"],
                "runAttempt": run["run_attempt"],
            }))
            return {"head": head, "kind": "owner-local-html-performance", "conditions": 84,
                    "memoryPolicyVersion": CURRENT_ACCEPTANCE_POLICY_VERSION}
    elif (run.get("event") in ("push", "workflow_dispatch")
          and run.get("head_branch") == "master"):
        from local_html_performance_evidence import ci_reused_local_evidence, verify_merged_from_api
        run_id = _integer(run.get("id"), "CI run id")
        attempt = _integer(run.get("run_attempt"), "CI attempt")
        completed_jobs = _require_acquisition_jobs(
            api(f"repos/{repository}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100"), run_id)
        if ci_reused_local_evidence(completed_jobs):
            require(verify_merged_from_api(repository, head),
                    "completed master CI local evidence is invalid")
            latest = api(f"repos/{repository}/actions/runs/{run_id}")
            require(current_latest() == run and all(latest.get(key) == run.get(key) for key in
                    ("id", "head_sha", "run_attempt", "status", "conclusion", "event", "head_branch")),
                    "completed CI generation changed")
            require(verify_merged_from_api(repository, head),
                    "completed master CI local evidence changed")
            directory.mkdir(parents=True)
            (directory / "acquisition.json").write_text(json.dumps({
                "repository": repository, "head": head, "runId": run_id, "runAttempt": attempt,
                "kind": "owner-local-html-performance",
            }))
            return {"head": head, "kind": "owner-local-html-performance", "conditions": 84,
                    "memoryPolicyVersion": CURRENT_ACCEPTANCE_POLICY_VERSION}
    elif (pr_binding := _completed_pr_binding(run, repository, head)) is not None:
        number, base = pr_binding
        from local_html_performance_evidence import ci_reused_local_evidence, verify_from_api
        run_id = _integer(run.get("id"), "CI run id")
        attempt = _integer(run.get("run_attempt"), "CI attempt")
        completed_jobs = _require_acquisition_jobs(
            api(f"repos/{repository}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100"), run_id)
        if ci_reused_local_evidence(completed_jobs) and verify_from_api(repository, number, base, head):
            latest = api(f"repos/{repository}/actions/runs/{run_id}")
            require(current_latest() == run and all(latest.get(key) == run.get(key) for key in
                    ("id", "head_sha", "run_attempt", "status", "conclusion", "event", "pull_requests")),
                    "completed CI generation changed")
            require(verify_from_api(repository, number, base, head),
                    "completed CI local evidence changed")
            directory.mkdir(parents=True)
            (directory / "acquisition.json").write_text(json.dumps({
                "kind": "owner-local-html-performance", "head": head, "runId": run_id,
                "runAttempt": attempt,
            }))
            return {"head": head, "kind": "owner-local-html-performance", "conditions": 84,
                    "memoryPolicyVersion": CURRENT_ACCEPTANCE_POLICY_VERSION}
    artifact_snapshot = api(f"repos/{repository}/actions/runs/{run['id']}/artifacts?per_page=100")
    artifacts = _objects(artifact_snapshot["artifacts"], "CI artifacts")
    require(artifact_snapshot["total_count"] == len(artifacts), "incomplete artifact page")
    matches = [a for a in artifacts if a["name"] == f"html-performance-paired-{head}-{run['id']}-{run['run_attempt']}" and a["expired"] is False]
    if current_producer and not matches:
        from local_html_performance_evidence import require_fresh_measurement_if_local_expired
        require_fresh_measurement_if_local_expired(job_rows)
    require(len(matches) == 1, "one immutable current-source performance artifact required")
    directory.mkdir(parents=True)
    archive = directory / "artifact.zip"
    archive.write_bytes(subprocess.check_output(["gh", "api", f"repos/{repository}/actions/artifacts/{matches[0]['id']}/zip"]))
    artifact_digest = matches[0].get("digest", "")
    require(artifact_digest == "sha256:" + sha256(archive), "GitHub artifact digest absent/mismatch")
    result = verify_authenticated_remote(directory, archive, root, repository, run,
                                         _text(matches[0]["name"], "artifact name"), head)
    latest = api(f"repos/{repository}/actions/runs/{run['id']}")
    require(all(latest[k] == run[k] for k in ("id", "head_sha", "run_attempt", "status", "conclusion")), "CI run changed during acquisition")
    # ZIP取得中の新規runも照合し、古い成功世代だけのGETで取得を完了しない。
    require(current_latest() == run, "latest CI generation changed during acquisition")
    (directory / "acquisition.json").write_text(json.dumps({"repository": repository, "head": head, "runId": run["id"], "runAttempt": run["run_attempt"], "artifactId": matches[0]["id"], "artifactDigest": artifact_digest}, indent=2) + "\n")
    return result
