from __future__ import annotations

from pathlib import Path
from html_evidence_acceptance import _require_catalog_attempt_set, _require_formal_release_result
from html_evidence_attempt import validate_attempt
from html_evidence_build_set import _same_binary_v3_reuse_context
from html_evidence_bundle import Bundle
from html_evidence_catalog_validation import catalog_validation
from html_evidence_git import git, require_no_git_replacements
from html_evidence_policy import PHASES, VIEWPORTS
from html_evidence_program_reuse import _verified_v3_reuse_context
from html_evidence_reuse import PartialEpochCurrentBuild, _current_build_kwargs, _verified_reuse_context
from html_evidence_types import GitQuery, JsonObject, _memory_policy_kwargs
from html_evidence_values import _object, _objects, require, sha256


def _verify_impl(directory: Path, root: Path, *, git_query: GitQuery | None = None,
            require_catalog: bool, diagnostic_catalog: bool = False,
                         reuse_context: object = None, remote_context: object = None,
                         memory_policy_version: str | None = None,
                         current_build: PartialEpochCurrentBuild | None = None) -> JsonObject:
    bundle = Bundle(directory)
    head = git(root, "rev-parse", "HEAD", git_query=git_query).strip()
    attempts = _objects(bundle.manifest["attempts"], "viewport attempts")
    first_expected = bundle.json(attempts[0]["expected"]) if attempts else {}
    first_pair_value = first_expected.get("sourcePair")
    first_pair = _object(first_pair_value, "source pair") if first_pair_value is not None else {}
    first_is_v3 = first_pair.get("schema") == "krr-html-performance-source-epoch-v3"
    if remote_context is not None:
        from html_performance_remote_admission import RemoteEvidenceContext
        require(isinstance(remote_context, RemoteEvidenceContext)
                and reuse_context is None and not diagnostic_catalog
                and remote_context.head == head
                and remote_context.manifest_sha256 == sha256(directory / "bundle.json"),
                "remote evidence context differs")
    if current_build is not None:
        require(reuse_context is not None and first_is_v3 and bool(attempts),
                "current build reuse requires v3 source context")
    if reuse_context is None:
        require(bundle.manifest["head"] == head, "bundle is not current HEAD")
    else:
        from html_performance_source_reuse import SourceReuseContext
        if not isinstance(reuse_context, SourceReuseContext):
            raise ValueError("invalid source reuse context")
        checked_context = (_same_binary_v3_reuse_context(
            bundle, root, first_expected, bundle.json(attempts[0]["result"]), current_build,
            git_query=git_query, memory_policy_version=memory_policy_version)
            if current_build is not None else _verified_v3_reuse_context(
            bundle, root, reuse_context.measured_head, first_expected, git_query=git_query,
            memory_policy_version=memory_policy_version)
            if first_is_v3 else _verified_reuse_context(
                root, reuse_context.measured_head, git_query=git_query,
                allow_test_changes=reuse_context.artifact_equivalence,
                **_memory_policy_kwargs(memory_policy_version)))
        require(bundle.manifest["head"] == reuse_context.measured_head
                and head == reuse_context.eligible_head
                and checked_context == reuse_context, "reuse HEAD or source differs")
        head = reuse_context.measured_head
    if require_catalog:
        _require_catalog_attempt_set(attempts, first_expected)
    if "catalogCondition" in first_expected:
        return catalog_validation(
            bundle, root, first_expected, first_pair, first_is_v3, head, attempts, remote_context, reuse_context, git_query, memory_policy_version, diagnostic_catalog,
        )
    require(len(attempts) == 3, "all three viewports required")
    values = [validate_attempt(bundle, root, attempt, git_query=git_query) for attempt in attempts]
    require([v["viewport"] for v in values] == [{"width": w, "height": h, "scale": 1} for w, h in VIEWPORTS], "viewport coverage/order differs")
    shared = [{k: v[k] for k in v if k != "viewport"} for v in values]
    require(shared[0] == shared[1] == shared[2], "three viewports do not share exact source/fixture/state/build/context")
    return {"head": head, "checks": 60, "phaseRecords": len(VIEWPORTS) * len(PHASES) * 50, "performanceNonregression": True}


def _verify(directory: Path, root: Path, *, git_query: GitQuery | None = None,
            require_catalog: bool, diagnostic_catalog: bool = False,
            reuse_context: object = None, remote_context: object = None,
            memory_policy_version: str | None = None,
            current_build: PartialEpochCurrentBuild | None = None) -> JsonObject:
    require_no_git_replacements(root, git_query=git_query)
    result = _verify_impl(directory, root, git_query=git_query, require_catalog=require_catalog,
                          diagnostic_catalog=diagnostic_catalog, reuse_context=reuse_context,
                          remote_context=remote_context,
                          **_current_build_kwargs(current_build),
                          **_memory_policy_kwargs(memory_policy_version))
    require_no_git_replacements(root, git_query=git_query)
    return result


def verify(directory: Path, root: Path, *, git_query: GitQuery | None = None,
           memory_policy_version: str | None = None) -> JsonObject:
    result = _verify(directory, root, git_query=git_query, require_catalog=True,
                     **_memory_policy_kwargs(memory_policy_version))
    _require_formal_release_result(result)
    return result
