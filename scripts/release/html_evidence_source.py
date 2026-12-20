from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import cast
from collections.abc import Mapping
from html_evidence_bundle import Bundle
from html_evidence_current_source import _source_for_validation
from html_evidence_epoch_projection import _validate_epoch_projection_context
from html_evidence_git import records_map
from html_evidence_live_programs import _v3_live_programs
from html_evidence_policy import DEFAULT_BASELINE_ARM_ID, HARNESS_ROOT, LOCK_SHA, SOURCE_KEYS, baseline_arm_id
from html_evidence_program_chain import _v3_program_source
from html_evidence_types import GitQuery, JsonObject, SharedCurrentSource, SourceContract, SourceEpochV3Validation
from html_evidence_values import _object, _objects, _text, require


def _source_contract_v3(
    bundle: Bundle, root: Path, expected: JsonObject, validation: SourceEpochV3Validation | None,
    *, git_query: GitQuery | None, validated_builds: Mapping[str, JsonObject] | None,
    reuse_context: object, shared_source: SharedCurrentSource | None,
    memory_policy_version: str | None = None,
) -> SourceContract:
    from html_performance_epoch_reuse import EpochProjection, compare_epoch_projections

    if not isinstance(validation, SourceEpochV3Validation):
        raise ValueError("authenticated epoch projection is required")
    contract = _object(expected["sourcePair"], "v3 source pair")
    require(set(contract) == {"schema", "epochSourcePair", "epochContextRef",
                              "beforeContextRef", "endContextRef"}, "v3 source pair fields differ")
    endpoints = _object(expected.get("endpointRefs"), "endpoint references")
    require(contract["beforeContextRef"] == endpoints.get("before")
            and contract["endContextRef"] == endpoints.get("end"), "v3 live context references differ")
    references = [contract["epochContextRef"], contract["beforeContextRef"], contract["endContextRef"]]
    pins = [_object(ref, "v3 context reference") for ref in references]
    checksums = (validation.fixed_context_sha256, validation.before_context_sha256,
                 validation.end_context_sha256)
    require(all(pin.get("sha256") == checksum for pin, checksum in zip(pins, checksums, strict=True)),
            "v3 authenticated context pin differs")
    contexts = [bundle.json(pin) for pin in pins]
    projections = [validation.fixed_projection, validation.before_projection, validation.end_projection]
    for context, projection in zip(contexts, projections, strict=True):
        _validate_epoch_projection_context(context, projection)
    nested = _object(contract.get("epochSourcePair"), "fixed epoch source pair")
    require(contexts[0]["source"] == bundle.json(nested["before"]),
            "fixed epoch source context differs")
    origin_root = Path(_text(bundle.json(nested["before"]).get("root"), "fixed epoch root"))
    for context in contexts[1:]:
        require(context.get("schema") == "krr-html-performance-context-epoch-v3",
                "v3 live context schema differs")
    fixed_programs = _v3_program_source(origin_root, contexts[0], contexts[1:], git_query=git_query,
                                         memory_policy_version=memory_policy_version)
    live_programs = [_v3_live_programs(origin_root, _object(context.get("liveCheckout"), "live checkout"))
                     for context in contexts[1:]]
    changes = frozenset(path for records in live_programs for path in fixed_programs
                        if records[path] != fixed_programs[path])
    compare_epoch_projections(bundle, cast(EpochProjection, projections[0]),
                              bundle, cast(EpochProjection, projections[1]), program_changes=changes)
    compare_epoch_projections(bundle, cast(EpochProjection, projections[1]),
                              bundle, cast(EpochProjection, projections[2]), program_changes=changes)
    original = {**expected, "sourcePair": nested}
    return source_contract(bundle, root, original, git_query=git_query,
                           validated_builds=validated_builds, reuse_context=reuse_context,
                           shared_source=shared_source)


def source_contract(bundle: Bundle, root: Path, expected: JsonObject, *,
                    git_query: GitQuery | None = None,
                    validated_builds: Mapping[str, JsonObject] | None = None,
                    reuse_context: object = None,
                    shared_source: SharedCurrentSource | None = None,
                    epoch_validation: SourceEpochV3Validation | None = None,
                    memory_policy_version: str | None = None) -> SourceContract:
    contract = _object(expected["sourcePair"], "source pair")
    if contract.get("schema") == "krr-html-performance-source-epoch-v3":
        return _source_contract_v3(bundle, root, expected, epoch_validation, git_query=git_query,
                                   validated_builds=validated_builds, reuse_context=reuse_context,
                                   shared_source=shared_source, memory_policy_version=memory_policy_version)
    require(epoch_validation is None, "epoch validation requires v3 source schema")
    before, end, approved = (bundle.json(contract[k]) for k in ("before", "end", "approvedSourceRef"))
    require(all(document.get("stableEndpoints") is True for document in (before, end, approved)), "unstable source endpoint")
    require(all(before[k] == end[k] == approved[k] for k in SOURCE_KEYS), "source epoch differs")
    require(before["inventoryDigest"] == contract["approvedInventoryDigest"], "approved inventory differs")
    approved_ref = _object(contract["approvedSourceRef"], "approved source reference")
    matches = [p for p in _objects(contract["inputPins"], "source input pins") if p.get("path") == approved_ref["path"]]
    require(len(matches) == 1 and matches[0].get("sha256") == approved_ref["sha256"], "approved source pin missing")
    saved = _source_for_validation(root, before, git_query=git_query, reuse_context=reuse_context,
                                   shared_source=shared_source)
    snapshot = bundle.json(contract["snapshot"])
    rows = snapshot["records"]
    actual = records_map(rows)
    require(set(actual) == set(saved) and all(actual[p] == value for p, value in saved.items()), "snapshot source subset/extra")
    require(actual[HARNESS_ROOT + "Cargo.lock"][0] == LOCK_SHA, "harness lock differs")
    require(snapshot["digest"] == hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest(), "snapshot digest differs")
    snapshot_ref = _object(contract["snapshot"], "source snapshot reference")
    expected_baseline = baseline_arm_id(expected)
    for raw_arm, arm_value in _object(expected["arms"], "expected arms").items():
        arm = _object(arm_value, "expected arm")
        if raw_arm == expected_baseline and expected_baseline != DEFAULT_BASELINE_ARM_ID:
            if validated_builds is None or "baseline" not in validated_builds:
                raise ValueError("verified reference parent build is missing")
            build = validated_builds["baseline"]
            require(arm["source_snapshot_sha256"] == build["sourceSnapshotSha256"]
                    and arm["lock_sha256"] == build["lockSha256"],
                    "reference parent build provenance differs")
        else:
            require(arm["source_snapshot_sha256"] == snapshot_ref["sha256"]
                    and arm["lock_sha256"] == LOCK_SHA, "shared build provenance differs")
    return {"head": _text(before["head"], "source HEAD"), "source": saved, "snapshot": _text(snapshot_ref["sha256"], "snapshot SHA256")}
