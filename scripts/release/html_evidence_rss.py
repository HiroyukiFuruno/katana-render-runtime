from __future__ import annotations

import re
from pathlib import Path
from html_evidence_bundle import Bundle
from html_evidence_types import JsonObject
from html_evidence_values import _object, _text, digest, require, sha256
from html_evidence_worker_identity import _v3_json_digest


def _issue_126_initial_rss_exception(
    bundle: Bundle, root: Path, expected: JsonObject, paths: list[Path],
    canonical: JsonObject, retained: list[float], requested: str,
) -> bool:
    """認証済みv7評価のうち、固定releaseの初回RSSだけをpolicyへ委譲する。"""
    if requested != "html-memory-v7":
        return False
    manifest_sha256 = sha256(bundle.directory / "bundle.json")
    try:
        cargo = (root / "Cargo.toml").read_text(encoding="utf8")
    except OSError:
        return False
    versions = re.findall(r'^\[workspace\.package\]\nversion = "([0-9]+\.[0-9]+\.[0-9]+)"$',
                          cargo, flags=re.MULTILINE)
    if len(versions) != 1:
        return False
    from html_performance_release_exception import (ISSUE_NUMBER, allows_issue_126_initial_rss,
                                                    post_cold_increment_projection)
    condition = _object(expected.get("catalogCondition"), "memory catalog condition")
    return allows_issue_126_initial_rss(
        release_version=versions[0], issue_number=ISSUE_NUMBER,
        candidate_head=_text(bundle.manifest.get("head"), "measured HEAD"),
        bundle_manifest_sha256=manifest_sha256,
        condition_id=_text(condition.get("condition_id"), "memory condition ID"),
        policy_version=requested, canonical_policy=canonical,
        projection=post_cold_increment_projection(paths, expected, retained),
    )


def _require_v2_memory_policy(
    bundle: Bundle, expected: JsonObject, result: JsonObject,
    paths: list[Path], *, non_comparable: bool,
    root: Path | None = None,
    policy_version: str | None = None,
    assessment_sink: list[JsonObject] | None = None,
    exception_sink: list[JsonObject] | None = None,
    policy_sink: list[JsonObject] | None = None,
    allow_rejected: bool = False,
) -> bool:
    if "memoryPolicy" not in result:
        return False
    retention_ref = _object(expected.get("memoryRetentionRef"), "memory retention reference")
    saved = _object(result["memoryPolicy"], "memory policy")
    from html_performance_memory_evidence import evaluate_candidate_only, evaluate_paired
    from html_performance_memory_policy import SUPPORTED_POLICY_VERSIONS
    from html_performance_retention_evidence import read_retained_rss

    retained = read_retained_rss(bundle, expected)
    original_version = _text(saved.get("version"), "saved memory policy version")
    require(original_version in SUPPORTED_POLICY_VERSIONS,
            "unsupported saved memory policy version")
    evaluator = evaluate_candidate_only if non_comparable else evaluate_paired
    canonical = evaluator(paths, expected, retained, policy_version=original_version)
    require(saved == canonical, "saved memory policy differs from authenticated evidence")
    requested = original_version if policy_version is None else policy_version
    require(requested in SUPPORTED_POLICY_VERSIONS, "unsupported memory policy version")
    if requested != original_version:
        canonical = evaluator(paths, expected, retained, policy_version=requested)
    if policy_sink is not None:
        policy_sink.append(canonical)
    accepted = (canonical.get("candidateRetentionPass") is True if non_comparable
                else canonical.get("policyPass") is True)
    exception_applied = False
    if not accepted and not non_comparable and root is not None:
        exception_applied = _issue_126_initial_rss_exception(
            bundle, root, expected, paths, canonical, retained, requested,
        )
        accepted = exception_applied
    if exception_applied and exception_sink is not None:
        catalog = _object(expected.get("catalogCondition"), "memory catalog condition")
        exception_sink.append({
            "issue": 126,
            "conditionId": _text(catalog.get("condition_id"), "memory condition id"),
            "phase": "cold_open",
            "originalPolicyPass": False,
            "policySha256": _v3_json_digest(canonical),
            "retentionSha256": _text(retention_ref.get("sha256"), "retention SHA"),
            "bundleManifestSha256": sha256(bundle.directory / "bundle.json"),
        })
    if assessment_sink is not None:
        catalog = _object(expected.get("catalogCondition"), "memory catalog condition")
        retention_sha = _text(retention_ref.get("sha256"), "retention SHA")
        digest(retention_sha)
        assessment_sink.append({
            "conditionId": _text(catalog.get("condition_id"), "memory condition id"),
            "version": requested, "policySha256": _v3_json_digest(canonical),
            "retentionSha256": retention_sha,
            "originalPolicyVersion": original_version,
            "originalPolicySha256": _v3_json_digest(saved),
        })
    if allow_rejected:
        return accepted
    if non_comparable:
        require(accepted,
                "candidate retained memory regression")
    else:
        require(accepted, "paired time/memory regression")
    return True
