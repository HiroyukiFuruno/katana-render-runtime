"""Owner-authenticated local HTML performance evidence; no private raw transport."""
from __future__ import annotations

import importlib.metadata
import json
import platform
import re
import subprocess
import time
import tomllib
from pathlib import Path
from typing import cast

import local_macos_evidence as mac
import html_performance_memory_policy as memory_policy
import html_performance_source_reuse_cli as reuse_cli
from html_performance_python_identity import installed_identity
from verify_completed_release_context import verified_merged_pr_binding
import verify_html_performance_evidence as gate

MARKER = "<!-- krr-local-html-performance:v1 -->"
SCHEMA = "krr-local-html-performance-v2"
COMMAND = "verify_html_performance_evidence.verify"
REUSE_COMMAND = "html_performance_source_reuse_cli.verify_reuse_request"
VISUAL_COMMAND = "catalog-stage90-validate-captures"
VISUAL_KIND = "v0.4.24-visual-v1"
DEFERRED_VISUAL_KIND = "v0.4.25-visual-v1"
V026_VISUAL_KIND = "v0.4.26-visual-v1"
VISUAL_KINDS = (VISUAL_KIND, DEFERRED_VISUAL_KIND, V026_VISUAL_KIND)
VISUAL_OBSERVER_SHA256 = "031c93c5e822ffd8d22121bb41ed139fb6fcc4e96f6aa1f43ea31ec36fb9242c"


def scope(workflow_sha: str) -> str:
    return mac.sha256_bytes(mac.canonical({"schema": SCHEMA, "command": COMMAND,
                                          "workflow_sha256": workflow_sha}))


def visual_scope(workflow_sha: str, verification_kind: str = VISUAL_KIND) -> str:
    scope = {"schema": SCHEMA, "command": VISUAL_COMMAND, "workflow_sha256": workflow_sha}
    if verification_kind != VISUAL_KIND:
        scope["verification_kind"] = verification_kind
    return mac.sha256_bytes(mac.canonical(scope))


def visual_kind_for_version(version: str) -> str:
    if version == "0.4.24":
        return VISUAL_KIND
    if version not in ("0.4.25", "0.4.26"):
        raise mac.EvidenceError("visual evidence is limited to v0.4.24 and deferred v0.4.25/v0.4.26")
    mode = subprocess.run(
        ["bash", str(mac.ROOT / "scripts/release/html-performance-publication-mode.sh"), version],
        cwd=mac.ROOT, text=True, capture_output=True, check=True,
    ).stdout.strip()
    if mode != "deferred-to-issue-106":
        raise mac.EvidenceError(f"v{version} visual evidence requires deferred HTML performance policy")
    return DEFERRED_VISUAL_KIND if version == "0.4.25" else V026_VISUAL_KIND


def workspace_version() -> str:
    with (mac.ROOT / "Cargo.toml").open("rb") as cargo:
        version = tomllib.load(cargo)["workspace"]["package"]["version"]
    if not isinstance(version, str):
        raise mac.EvidenceError("workspace version is invalid")
    return version


def _record(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise mac.EvidenceError(f"{label} is invalid")
    return value


def _sha(value: object, label: str) -> str:
    if not isinstance(value, str) or not mac.is_sha256(value):
        raise mac.EvidenceError(f"{label} SHA is invalid")
    return value


def _current_source_digest() -> str:
    result = subprocess.run(
        ["bun", "scripts/mermaid/native-source-manifest.ts", "--root", str(mac.ROOT)],
        cwd=mac.ROOT, text=True, capture_output=True, check=True,
    )
    return _sha(_record(json.loads(result.stdout), "current source manifest").get("digest"), "current source")


def validate_visual(manifest_path: Path, plan_path: Path) -> dict[str, object]:
    """Accept only the independent validator result, bound to current source and observer."""
    manifest_sha, plan_sha = gate.sha256(manifest_path), gate.sha256(plan_path)
    manifest = _record(json.loads(manifest_path.read_text(encoding="utf8")), "visual capture manifest")
    before = _record(manifest.get("producerContext"), "visual producer context")
    after = _record(manifest.get("producerContextAfter"), "visual producer context after")
    host = {"release": platform.release(), "version": platform.version()}
    if before.get("os") != host or after.get("os") != host:
        raise mac.EvidenceError("visual capture host differs from current macOS")
    source = _sha(_record(before.get("sourceManifest"), "visual source manifest").get("digest"), "visual source")
    if source != _sha(_record(after.get("sourceManifest"), "visual source manifest after").get("digest"), "visual source after") or source != _current_source_digest():
        raise mac.EvidenceError("visual capture source differs from current HEAD")
    conditions = manifest.get("conditions")
    if not isinstance(conditions, list) or len(conditions) != 84:
        raise mac.EvidenceError("visual capture does not contain 84 conditions")
    for condition in conditions:
        row = _record(condition, "visual condition")
        receipt_path = row.get("chromeReceiptPath")
        if not isinstance(receipt_path, str):
            raise mac.EvidenceError("visual condition receipt is absent")
        receipt_bytes = Path(receipt_path).read_bytes()
        if mac.sha256_bytes(receipt_bytes) != row.get("chromeReceiptSha256"):
            raise mac.EvidenceError("visual condition receipt SHA differs")
        receipt = _record(json.loads(receipt_bytes), "visual Chrome receipt")
        if receipt.get("browserExecutableSha256") != VISUAL_OBSERVER_SHA256:
            raise mac.EvidenceError("visual capture observer differs from CI pin")
    completed = subprocess.run(
        ["bun", "scripts/html/fidelity-acceptance-cli.ts", VISUAL_COMMAND,
         str(manifest_path), str(plan_path)],
        cwd=mac.ROOT, text=True, capture_output=True, check=True,
    )
    result = _record(json.loads(completed.stdout), "visual validation result")
    validated_conditions = result.get("conditions")
    if (result.get("schema") != "krr-html84-independent-stage90-validation-v1" or
            result.get("acceptance") is not True or result.get("threshold") != 90 or
            result.get("fontIdentityEquivalence") != "established" or
            not isinstance(validated_conditions, list) or len(validated_conditions) != 84 or
            result.get("manifestSha256") != manifest_sha or result.get("planSha256") != plan_sha or
            gate.sha256(manifest_path) != manifest_sha or gate.sha256(plan_path) != plan_sha):
        raise mac.EvidenceError("visual validation did not establish all HTML84 conditions")
    return {"capture_manifest_sha256": manifest_sha, "plan_sha256": plan_sha,
            "source_digest": source, "result_sha256": mac.sha256_bytes(mac.canonical(result)),
            "accepted_conditions": 84, "threshold": 90, "font_identity_equivalence": "established"}


def valid_macos_version(value: object) -> bool:
    if not isinstance(value, str) or re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,2}", value) is None:
        return False
    return int(value.split(".", 1)[0]) > 0


def require_measurement_host(directory: Path, host_platform: str) -> None:
    bundle = gate.Bundle(directory)
    attempts = gate._objects(bundle.manifest.get("attempts"), "performance attempts")
    gate.require(len(attempts) == 84, "measurement host requires all 84 conditions")
    for attempt in attempts:
        expected = bundle.json(attempt["expected"])
        endpoint = gate._object(expected.get("endpointRefs"), "measurement endpoints")
        before = bundle.json(endpoint.get("before"))
        tools = gate._object(before.get("toolContext"), "measurement tool context")
        manifest = bundle.json(attempt["pairManifest"])
        gate.require(tools.get("platform") == host_platform and manifest.get("platform") == host_platform,
                     "measurement platform differs from current host")


def _payload(comment: object) -> dict[str, object] | None:
    if not isinstance(comment, dict) or not isinstance(comment.get("body"), str):
        return None
    body = comment["body"]
    if not body.startswith(MARKER + "\n"):
        return None
    try:
        value = json.loads(body[len(MARKER) + 1:], object_pairs_hook=mac.reject_duplicate_keys)
        return cast(dict[str, object], value) if isinstance(value, dict) else None
    except (ValueError, TypeError):
        return None


def valid(comment: object, repository: str, number: int, base: str, head: str,
          workflow_sha: str, owner: str, now: int, *, hosted_macos: str | None = None) -> bool:
    value = _payload(comment)
    if not isinstance(comment, dict) or value is None:
        return False
    verification_kind = value.get("verification_kind")
    visual = verification_kind in VISUAL_KINDS
    if visual:
        keys = {"schema", "repository", "pull_request", "base_sha", "head_sha", "workflow_sha256",
                "scope_sha256", "completed_at", "command", "verification_kind", "platform", "os_version",
                "capture_manifest_sha256", "plan_sha256", "source_digest", "result_sha256",
                "accepted_conditions", "threshold", "font_identity_equivalence"}
        try:
            completed = mac.iso_timestamp(value.get("completed_at"))
            created = mac.iso_timestamp(comment.get("created_at"))
            updated = mac.iso_timestamp(comment.get("updated_at"))
        except mac.EvidenceError:
            return False
        user = comment.get("user")
        login = user.get("login") if isinstance(user, dict) else None
        return (set(value) == keys and isinstance(login, str) and login.lower() == owner.lower()
                and comment.get("author_association") == "OWNER" and value.get("schema") == SCHEMA
                and value.get("repository") == repository and type(value.get("pull_request")) is int and value.get("pull_request") == number
                and value.get("base_sha") == base and value.get("head_sha") == head
                and value.get("workflow_sha256") == workflow_sha
                and value.get("scope_sha256") == visual_scope(workflow_sha, str(verification_kind))
                and value.get("command") == VISUAL_COMMAND and value.get("platform") == "macos-arm64"
                and mac.macos_major(value.get("os_version")) == 27
                and (hosted_macos is None or mac.macos_major(hosted_macos) == 26)
                and all(mac.is_sha256(value.get(key)) for key in ("capture_manifest_sha256", "plan_sha256", "source_digest", "result_sha256"))
                and value.get("accepted_conditions") == 84 and value.get("threshold") == 90
                and value.get("font_identity_equivalence") == "established"
                and created == updated and abs(completed - created) <= 300 and 0 <= now - completed <= mac.FRESHNESS_SECONDS)
    keys = {"schema", "repository", "pull_request", "base_sha", "head_sha", "workflow_sha256",
            "scope_sha256", "completed_at", "command", "bundle_manifest_sha256", "result_sha256",
            "conditions", "candidate_conditions", "checks", "formal_pass", "platform", "os_version",
            "tools", "memory_policy_version"}
    kind = value.get("verification_kind")
    source_reuse = isinstance(kind, str) and kind in (
        "documentation-source-reuse-v1", *reuse_cli.ARTIFACT_REUSE_KINDS
    )
    if source_reuse:
        keys |= {"verification_kind", "measured_head", "eligibility_sha256"}
    user = comment.get("user")
    login = user.get("login") if isinstance(user, dict) else None
    raw_tools = value.get("tools")
    if not isinstance(raw_tools, dict):
        return False
    tools = cast(dict[str, object], raw_tools)
    if (set(value) != keys or not isinstance(login, str)
            or login.lower() != owner.lower()
            or comment.get("author_association") != "OWNER"
            or value.get("schema") != SCHEMA or value.get("repository") != repository
            or value.get("memory_policy_version") != memory_policy.CURRENT_ACCEPTANCE_POLICY_VERSION
            or type(value.get("pull_request")) is not int or value["pull_request"] != number
            or value.get("base_sha") != base or value.get("head_sha") != head
            or value.get("workflow_sha256") != workflow_sha or value.get("scope_sha256") != scope(workflow_sha)
            or value.get("command") != (REUSE_COMMAND if source_reuse else COMMAND)
            or (source_reuse and (not isinstance(value.get("measured_head"), str)
                                  or mac.SHA_RE.fullmatch(cast(str, value["measured_head"])) is None
                                  or not mac.is_sha256(value.get("eligibility_sha256"))))
            or value.get("platform") != "macos-arm64"
            or not valid_macos_version(value.get("os_version"))
            or (hosted_macos is not None and not mac.macos_proof_matches_host(
                value.get("os_version"), hosted_macos))
            or set(tools) != {"python", "scipy", "runtime_sha256"}
            or not isinstance(tools.get("python"), str)
            or not tools["python"]
            or tools.get("scipy") != "1.18.1"
            or not mac.is_sha256(tools.get("runtime_sha256"))
            or type(value.get("conditions")) is not int or value["conditions"] != 84
            or type(value.get("candidate_conditions")) is not int or value["candidate_conditions"] != 84
            or type(value.get("checks")) is not int or value["checks"] != 1680
            or value.get("formal_pass") is not True
            or not mac.is_sha256(value.get("bundle_manifest_sha256"))
            or not mac.is_sha256(value.get("result_sha256"))):
        return False
    try:
        completed = mac.iso_timestamp(value.get("completed_at"))
        created = mac.iso_timestamp(comment.get("created_at"))
        updated = mac.iso_timestamp(comment.get("updated_at"))
        return (created == updated and abs(completed - created) <= 300
                and 0 <= now - completed <= mac.FRESHNESS_SECONDS)
    except mac.EvidenceError:
        return False


def verify_from_api(repository: str, number: int, base: str, head: str, *,
                    hosted_macos: str | None = None, merge_head: str | None = None,
                    visual: bool = False) -> bool:
    try:
        if not mac.workflow_scope_supported():
            return False
        token = mac.gh_token()
        def snapshot() -> tuple[str, object, object, list[object]]:
            owner = mac.canonical_owner(mac.api_request(token, "GET", f"repos/{repository}"), repository)
            pr = mac.api_request(token, "GET", f"repos/{repository}/pulls/{number}")
            if mac.validate_pr(pr, repository, number, merge_head=merge_head) != (base, head):
                raise mac.EvidenceError("PR changed")
            compare = mac.api_request(token, "GET", f"repos/{repository}/compare/{base}...{head}")
            if not mac.base_is_merged(compare, base):
                raise mac.EvidenceError("base is not merged")
            comments = mac.read_comments_api(token, repository, number)
            return owner, pr, compare, comments
        first, second = snapshot(), snapshot()
        if mac.canonical(first) != mac.canonical(second):
            return False
        workflow_sha = mac.workflow_digest()
        visual_kind = visual_kind_for_version(workspace_version()) if visual else None
        if visual_kind is None:
            expected_scope = scope(workflow_sha)
        else:
            expected_scope = visual_scope(workflow_sha, visual_kind)
        now = int(time.time())
        marked = [item for item in first[3] if isinstance(item, dict)
                  and isinstance(item.get("body"), str) and item["body"].startswith(MARKER)]
        if any(_payload(item) is None for item in marked):
            return False
        current = [item for item in marked if (p := _payload(item)) is not None
                   and p.get("repository") == repository and p.get("pull_request") == number
                   and p.get("base_sha") == base and p.get("head_sha") == head
                   and p.get("workflow_sha256") == workflow_sha and p.get("scope_sha256") == expected_scope
                   and (p.get("verification_kind") == visual_kind if visual else p.get("verification_kind") not in VISUAL_KINDS)
                   and not mac.is_expired_receipt(item, p, now)]
        return len(current) == 1 and valid(current[0], repository, number, base, head,
                                           workflow_sha, first[0], now, hosted_macos=hosted_macos)
    except (mac.EvidenceError, ValueError, TypeError, KeyError, OSError, RuntimeError,
            subprocess.SubprocessError):
        return False


def verify_merged_from_api(repository: str, merge_head: str, *,
                           hosted_macos: str | None = None, visual: bool = False) -> bool:
    try:
        if not mac.workflow_scope_supported():
            return False
        token = mac.gh_token()

        def fetch(path: str) -> object:
            return mac.api_request(token, "GET", path)

        binding = verified_merged_pr_binding(fetch, repository, merge_head)
        if not verify_from_api(repository, *binding, hosted_macos=hosted_macos, merge_head=merge_head, visual=visual):
            return False
        return verified_merged_pr_binding(fetch, repository, merge_head) == binding
    except (mac.EvidenceError, ValueError, TypeError, KeyError, OSError, RuntimeError,
            subprocess.SubprocessError):
        return False


def collect(repository: str, number: int, directory: Path,
            reuse_request: Path | None = None) -> dict[str, object]:
    os_version = mac.macos_product_version()
    if platform.system() != "Darwin" or platform.machine() != "arm64" or not valid_macos_version(os_version):
        raise mac.EvidenceError("local collection requires macOS Apple Silicon")
    host_platform = platform.platform()
    mac.require_standard_index_flags()
    if mac.git_status() or not mac.workflow_scope_supported():
        raise mac.EvidenceError("source or workflow is not eligible")
    head = mac.run_git("rev-parse", "HEAD")
    source = mac.head_worktree_bytes_digest(head)
    workflow_sha = mac.workflow_digest()
    token = mac.gh_token()
    owner = mac.canonical_owner(mac.api_request(token, "GET", f"repos/{repository}"), repository)
    login = mac.api_request(token, "GET", "user")
    login_name = login.get("login") if isinstance(login, dict) else None
    if not isinstance(login_name, str) or login_name.lower() != owner.lower():
        raise mac.EvidenceError("repository owner required")
    pr_path = f"repos/{repository}/pulls/{number}"
    base, pr_head = mac.validate_pr(mac.api_request(token, "GET", pr_path), repository, number)
    if head != pr_head or mac.run_git("merge-base", base, head) != base:
        raise mac.EvidenceError("PR source differs")
    manifest_sha = gate.sha256(directory / "bundle.json")
    runtime_identity = installed_identity("1.18.1", "2.5.4")
    eligibility_sha: str | None = None
    verification_kind: str | None = None
    measured_head = head
    if reuse_request is None:
        result = gate.verify(directory, mac.ROOT,
                             memory_policy_version=memory_policy.CURRENT_ACCEPTANCE_POLICY_VERSION)
    else:
        eligibility_sha = gate.sha256(reuse_request)
        reuse_result = reuse_cli.verify_reuse_request(
            reuse_request, mac.ROOT, expected_measured_dir=directory,
            expected_measured_manifest_sha256=manifest_sha,
            expected_request_sha256=eligibility_sha,
            memory_policy_version=memory_policy.CURRENT_ACCEPTANCE_POLICY_VERSION,
        )
        gate.require(reuse_result.get("reuseEligibility") is True
                     and reuse_result.get("eligibleHead") == head,
                     "reuse eligibility does not match PR head")
        measured_head = gate._text(reuse_result.get("measuredHead"), "measured HEAD")
        gate.require(mac.SHA_RE.fullmatch(measured_head) is not None
                     and gate.Bundle(directory).manifest.get("head") == measured_head,
                     "reuse measured bundle head differs")
        reuse_kind = reuse_result.get("reuseKind")
        gate.require(reuse_kind in (None, *reuse_cli.ARTIFACT_REUSE_KINDS),
                     "unsupported reuse kind")
        verification_kind = ("documentation-source-reuse-v1" if reuse_kind is None
                             else cast(str, reuse_kind))
        result = gate._object(reuse_result.get("measuredResult"), "measured formal result")
        gate._require_formal_release_result(result)
        gate.require(gate.sha256(reuse_request) == eligibility_sha, "reuse request changed")
    gate._require_cli_current_memory(result, reused=False)
    if installed_identity("1.18.1", "2.5.4") != runtime_identity:
        raise mac.EvidenceError("scientific runtime changed during verification")
    require_measurement_host(directory, host_platform)
    if (result.get("head") != measured_head or result.get("conditions") != 84
            or result.get("candidateConditions") != 84 or result.get("checks") != 1680):
        raise mac.EvidenceError("formal HTML84 result differs")
    mac.require_standard_index_flags()
    if (mac.git_status() or mac.run_git("rev-parse", "HEAD") != head
            or mac.head_worktree_bytes_digest(head) != source or mac.workflow_digest() != workflow_sha
            or not mac.workflow_scope_supported() or gate.sha256(directory / "bundle.json") != manifest_sha
            or mac.macos_product_version() != os_version or platform.platform() != host_platform
            or (reuse_request is not None and gate.sha256(reuse_request) != eligibility_sha)
            or mac.validate_pr(mac.api_request(token, "GET", pr_path), repository, number) != (base, head)
            or not mac.base_is_merged(mac.api_request(token, "GET", f"repos/{repository}/compare/{base}...{head}"), base)):
        raise mac.EvidenceError("source or PR changed during verification")
    projection: dict[str, object] = {"schema": SCHEMA, "repository": repository, "pull_request": number,
            "base_sha": base, "head_sha": head, "workflow_sha256": workflow_sha,
            "scope_sha256": scope(workflow_sha), "completed_at": mac.utc_now(),
            "command": REUSE_COMMAND if reuse_request is not None else COMMAND,
            "bundle_manifest_sha256": manifest_sha, "result_sha256": mac.sha256_bytes(mac.canonical(result)),
            "conditions": 84, "candidate_conditions": 84, "checks": 1680,
            "memory_policy_version": result["memoryPolicyVersion"],
            "formal_pass": True, "platform": "macos-arm64", "os_version": os_version,
            "tools": {"python": platform.python_version(), "scipy": importlib.metadata.version("scipy"),
                      "runtime_sha256": runtime_identity}}
    if reuse_request is not None:
        projection.update({"verification_kind": verification_kind, "measured_head": measured_head,
                           "eligibility_sha256": eligibility_sha})
    return projection


def collect_visual(repository: str, number: int, manifest: Path, plan: Path) -> dict[str, object]:
    os_version = mac.macos_product_version()
    if platform.system() != "Darwin" or platform.machine() != "arm64" or mac.macos_major(os_version) != 27:
        raise mac.EvidenceError("visual collection requires macOS Apple Silicon 27")
    mac.require_standard_index_flags()
    if mac.git_status() or not mac.workflow_scope_supported():
        raise mac.EvidenceError("source or workflow is not eligible")
    visual_kind = visual_kind_for_version(workspace_version())
    head = mac.run_git("rev-parse", "HEAD")
    source = mac.head_worktree_bytes_digest(head)
    workflow_sha = mac.workflow_digest()
    token = mac.gh_token()
    owner = mac.canonical_owner(mac.api_request(token, "GET", f"repos/{repository}"), repository)
    login = mac.api_request(token, "GET", "user")
    if not isinstance(login, dict) or login.get("login", "").lower() != owner.lower():
        raise mac.EvidenceError("repository owner required")
    base, pr_head = mac.validate_pr(mac.api_request(token, "GET", f"repos/{repository}/pulls/{number}"), repository, number)
    if head != pr_head or mac.run_git("merge-base", base, head) != base:
        raise mac.EvidenceError("PR source differs")
    proof = validate_visual(manifest.resolve(), plan.resolve())
    if (mac.git_status() or mac.run_git("rev-parse", "HEAD") != head or mac.macos_product_version() != os_version or
            mac.head_worktree_bytes_digest(head) != source or mac.workflow_digest() != workflow_sha or
            mac.validate_pr(mac.api_request(token, "GET", f"repos/{repository}/pulls/{number}"), repository, number) != (base, head)):
        raise mac.EvidenceError("source or PR changed during visual verification")
    return {"schema": SCHEMA, "repository": repository, "pull_request": number, "base_sha": base,
            "head_sha": head, "workflow_sha256": workflow_sha, "scope_sha256": visual_scope(workflow_sha, visual_kind),
            "completed_at": mac.utc_now(), "command": VISUAL_COMMAND, "verification_kind": visual_kind,
            "platform": "macos-arm64", "os_version": os_version, **proof}


def ci_reused_local_evidence(jobs: list[dict[str, object]]) -> bool:
    paired = [job for job in jobs if job.get("name") == "Native paired HTML time and RSS nonregression"]
    if len(paired) != 1:
        return False
    steps = gate._objects(paired[0].get("steps", []), "paired job steps")
    return any(step.get("name") == "Report local HTML performance evidence"
               and step.get("conclusion") == "success" for step in steps)


def require_fresh_measurement_if_local_expired(jobs: list[dict[str, object]]) -> None:
    gate.require(not ci_reused_local_evidence(jobs),
                 "local HTML performance evidence expired or changed; rerun the required CI job for fresh measurement")


def main() -> int:
    import argparse
    import sys
    parser = argparse.ArgumentParser()
    parser.add_argument("--repository", required=True)
    parser.add_argument("--pr", type=int)
    parser.add_argument("--base")
    parser.add_argument("--head")
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--reuse-request", type=Path)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--verify-merged-head")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--visual", action="store_true")
    parser.add_argument("--visual-manifest", type=Path)
    parser.add_argument("--visual-plan", type=Path)
    args = parser.parse_args()
    try:
        if args.verify_merged_head is not None:
            if args.verify or args.publish or args.bundle or args.reuse_request or args.pr is not None or args.base or args.head or args.visual_manifest or args.visual_plan:
                raise mac.EvidenceError("invalid merged verification arguments")
            accepted = (platform.system() == "Darwin" and platform.machine() == "arm64"
                        and verify_merged_from_api(args.repository, args.verify_merged_head,
                                                   hosted_macos=mac.macos_product_version(), visual=args.visual))
            mac.output_reuse(accepted, __import__("os").environ.get("GITHUB_OUTPUT"))
            return 0
        if args.pr is None:
            raise mac.EvidenceError("PR number is required")
        if args.verify:
            if args.publish or args.bundle or args.reuse_request or args.visual_manifest or args.visual_plan or not args.base or not args.head:
                raise mac.EvidenceError("invalid verification arguments")
            accepted = (platform.system() == "Darwin" and platform.machine() == "arm64"
                        and verify_from_api(args.repository, args.pr, args.base, args.head,
                                            hosted_macos=mac.macos_product_version(), visual=args.visual))
            mac.output_reuse(accepted, __import__("os").environ.get("GITHUB_OUTPUT"))
            return 0
        if args.visual:
            if args.bundle or args.reuse_request or args.visual_manifest is None or args.visual_plan is None:
                raise mac.EvidenceError("visual manifest and plan are required")
            payload = collect_visual(args.repository, args.pr, args.visual_manifest, args.visual_plan)
        elif args.bundle is None or args.visual_manifest is not None or args.visual_plan is not None:
            raise mac.EvidenceError("bundle is required")
        else:
            payload = collect(args.repository, args.pr, args.bundle.resolve(),
                              args.reuse_request.absolute() if args.reuse_request is not None else None)
        if args.publish:
            token = mac.gh_token()
            base = gate._text(payload.get("base_sha"), "PR base")
            head = gate._text(payload.get("head_sha"), "PR head")
            if verify_from_api(args.repository, args.pr, base, head, visual=args.visual):
                print("A fresh local HTML proof already exists")
                return 0
            comments = mac.read_comments_api(token, args.repository, args.pr)
            for comment in comments:
                if not isinstance(comment, dict) or not isinstance(comment.get("body"), str):
                    continue
                if not comment["body"].startswith(MARKER):
                    continue
                prior = _payload(comment)
                if prior is None:
                    raise mac.EvidenceError("malformed HTML evidence marker")
                if (all(prior.get(key) == payload[key] for key in
                        ("repository", "pull_request", "base_sha", "head_sha", "workflow_sha256", "scope_sha256"))
                        and not mac.is_expired_receipt(comment, prior, int(time.time()))):
                    raise mac.EvidenceError("ambiguous current HTML evidence")
            posted = mac.api_request(token, "POST", f"repos/{args.repository}/issues/{args.pr}/comments",
                                     {"body": MARKER + "\n" + mac.canonical(payload).decode()})
            user = posted.get("user") if isinstance(posted, dict) else None
            owner = mac.canonical_owner(mac.api_request(token, "GET", f"repos/{args.repository}"), args.repository)
            posted_login = user.get("login") if isinstance(user, dict) else None
            if (not isinstance(posted_login, str) or posted_login.lower() != owner.lower()
                    or posted.get("author_association") != "OWNER"
                    or not verify_from_api(args.repository, args.pr, base, head, visual=args.visual)):
                raise mac.EvidenceError("published HTML evidence was not independently verified")
        kind = "visual" if args.visual else "performance"
        print(f"Local HTML {kind} evidence validated" + (" and published" if args.publish else ""))
        return 0
    except (mac.EvidenceError, ValueError, TypeError, KeyError, OSError, RuntimeError,
            subprocess.SubprocessError) as error:
        print(f"local HTML performance evidence failed: {type(error).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
