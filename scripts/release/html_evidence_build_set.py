from __future__ import annotations

import hashlib
import json
import os
import platform
from pathlib import Path
from collections.abc import Sequence
import html_performance_reference as reference_domain
from html_evidence_build_proof import _validate_build_proof
from html_evidence_bundle import Bundle
from html_evidence_epoch_projection import fixed_source_pair
from html_evidence_git import git
from html_evidence_policy import DEFAULT_BASELINE_ARM_ID, baseline_arm_id
from html_evidence_program_reuse import _v3_origin_and_endpoints, _verified_v3_reuse_context
from html_evidence_reference import _validate_reference_parent_wrapper
from html_evidence_reuse import PartialEpochCurrentBuild
from html_evidence_types import GitQuery, JsonObject
from html_evidence_values import _object, _text, digest, require, sha256


def validate_expected_builds(bundle: Bundle, root: Path, first_expected: JsonObject, *,
                             git_query: GitQuery | None = None,
                             reuse_context: object = None) -> dict[str, JsonObject]:
    """Validate each immutable arm proof once for the whole catalog batch."""
    first_arms = _object(first_expected["arms"], "expected arms")
    expected_baseline = baseline_arm_id(first_expected)
    if expected_baseline == DEFAULT_BASELINE_ARM_ID:
        before = bundle.json(fixed_source_pair(first_expected)["before"])
        def query(path: Path, args: Sequence[str]) -> str:
            return git(path, *args, git_query=git_query)
        require(reference_domain.active_reference_at_commit(
            root, _text(before.get("head"), "measured source HEAD"), query,
            allow_legacy_missing=True) is None, "active reference wrapper is required")
    validated: dict[str, JsonObject] = {}
    for raw_arm, arm in ((expected_baseline, "baseline"), ("candidate", "candidate")):
        arm_value = _object(first_arms[raw_arm], "expected arm")
        if arm == "baseline" and expected_baseline != DEFAULT_BASELINE_ARM_ID:
            contract = _object(first_expected.get("referenceParent"), "reference contract")
            if contract.get("referenceKind") == "fresh-history-source":
                from html_performance_fresh_reference import validate_fresh_reference
                if reuse_context is None:
                    validated[arm] = validate_fresh_reference(bundle, root, first_expected,
                                                               git_query=git_query)
                else:
                    validated[arm] = validate_fresh_reference(bundle, root, first_expected,
                                                               git_query=git_query,
                                                               reuse_context=reuse_context)
            else:
                validated[arm] = _validate_reference_parent_wrapper(
                    bundle, root, first_expected, git_query=git_query)
        else:
            validated[arm] = _validate_build_proof(
                bundle, root, arm_value.get("build_artifact_ref"), arm, git_query=git_query,
                reuse_context=reuse_context)
    contract_value = first_expected.get("referenceParent")
    if isinstance(contract_value, dict) and contract_value.get("referenceKind") == "fresh-history-source":
        require(all(validated["baseline"].get(key) == validated["candidate"].get(key) for key in (
            "cargoExecutableSha256", "rustcExecutableSha256", "buildEnvironmentSha256",
            "toolVersions", "cargoConfigPins", "cargoLauncher", "rustcLauncher", "guardPython")),
            "fresh reference and candidate verified build environments differ")
    return validated


def _require_measurement_execution_environment(before: JsonObject) -> None:
    tool = _object(before.get("toolContext"), "measurement tool context")
    environment = dict(os.environ)
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    encoded = json.dumps(environment, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    require(tool.get("environmentSha256") == hashlib.sha256(encoded.encode()).hexdigest()
            and tool.get("platform") == platform.platform() and tool.get("cpuCount") == os.cpu_count(),
            "measurement execution environment differs")


def _same_binary_v3_reuse_context(
    bundle: Bundle, root: Path, expected: JsonObject, result: JsonObject,
    current: PartialEpochCurrentBuild, *, git_query: GitQuery | None,
    memory_policy_version: str | None = None,
) -> object:
    """実行済み worker と現 HEAD の build を再認証してから Rust 差分を許す。"""
    digest(current.manifest_sha256)
    digest(current.artifact_sha256)
    current_bundle = Bundle(current.directory)
    require(sha256(current.directory / "bundle.json") == current.manifest_sha256,
            "current build bundle manifest SHA differs")
    live_head = git(root, "rev-parse", "HEAD", git_query=git_query).strip()
    require(current_bundle.manifest.get("head") == live_head, "current build bundle HEAD differs")
    endpoints = _object(expected.get("endpointRefs"), "measurement endpoint refs")
    before = bundle.json(endpoints.get("before"))
    _, old = _v3_origin_and_endpoints(bundle, root, expected, result, before,
                                      bundle.json(endpoints.get("end")), git_query=git_query)
    ref = current_bundle.relative_reference(current.artifact_path, current.artifact_sha256)
    new = _validate_build_proof(current_bundle, root, ref, "candidate", git_query=git_query)
    require(new.get("head") == live_head, "current build source differs")
    for key in ("binarySha256", "lockSha256", "cargoExecutableSha256", "rustcExecutableSha256",
                "buildEnvironmentSha256", "toolVersions", "cargoConfigPins",
                "cargoLauncher", "rustcLauncher", "guardPython"):
        require(key in old and key in new and old[key] == new[key],
                "measured and current build differ: " + key)
    _require_measurement_execution_environment(before)
    context = _verified_v3_reuse_context(
        bundle, root, _text(bundle.manifest.get("head"), "measured HEAD"), expected,
        git_query=git_query, memory_policy_version=memory_policy_version, same_binary_rust=True)
    require(sha256(current.directory / "bundle.json") == current.manifest_sha256,
            "current build bundle changed during verification")
    return context
