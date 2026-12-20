from __future__ import annotations

from pathlib import Path
from html_evidence_acceptance import _catalog_memory_summary
from html_evidence_attempt import validate_attempt
from html_evidence_build_set import validate_expected_builds
from html_evidence_bundle import Bundle
from html_evidence_catalog_checks import catalog_checks
from html_evidence_catalog_resources import catalog_resources
from html_evidence_current_source import current_source
from html_evidence_epoch_projection import fixed_source_pair
from html_evidence_policy import NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES, PHASES
from html_evidence_program_chain import _host_load_source_records
from html_evidence_types import GitQuery, JsonObject, SharedCurrentSource
from html_evidence_values import _integer, _object, _text, require


def catalog_validation(
    bundle: Bundle,
    root: Path,
    first_expected: JsonObject,
    first_pair: JsonObject,
    first_is_v3: bool,
    head: str,
    attempts: list[JsonObject],
    remote_context: object,
    reuse_context: object,
    git_query: GitQuery | None,
    memory_policy_version: str | None,
    diagnostic_catalog: bool,
) -> JsonObject:
    from html_performance_remote_admission import RemoteEvidenceContext
    require(len(attempts) == 84, "catalog performance requires all 84 conditions")
    expected_rows = [bundle.json(attempt["expected"]) for attempt in attempts]
    v3_rows = [_object(value.get("sourcePair"), "source pair").get("schema")
               == "krr-html-performance-source-epoch-v3" for value in expected_rows]
    if any(v3_rows):
        require(remote_context is None, "unsupported v3 remote source context")
        require(diagnostic_catalog or reuse_context is not None,
                "v3 formal acceptance requires current build equivalence")
        require(all(value.get("arms") == first_expected.get("arms")
                    and fixed_source_pair(value) == fixed_source_pair(first_expected)
                    for value in expected_rows),
                "v3 catalog attempts do not share the fixed build and source")
        require(first_is_v3 and all(
            _object(value.get("sourcePair"), "source pair").get("epochContextRef")
            == first_pair.get("epochContextRef") for value in expected_rows),
            "v3 catalog program source differs")
    legacy_expected = next((value for value, is_v3 in zip(expected_rows, v3_rows, strict=True)
                            if not is_v3), None)
    validated_builds: dict[str, JsonObject] | None = None
    if not diagnostic_catalog:
        if remote_context is None:
            if legacy_expected is not None:
                validated_builds = validate_expected_builds(
                    bundle, root, legacy_expected, git_query=git_query, reuse_context=reuse_context)
        else:
            assert isinstance(remote_context, RemoteEvidenceContext)
            validated_builds = remote_context.builds
    shared_source: SharedCurrentSource | None = None
    shared_before: JsonObject | None = None
    if remote_context is None and reuse_context is None and legacy_expected is not None:
        source_pair = fixed_source_pair(legacy_expected)
        shared_before = bundle.json(source_pair["before"])
        shared_source = SharedCurrentSource(root, _text(shared_before.get("head"), "source HEAD"),
                                            current_source(root, shared_before, git_query=git_query),
                                            Path(_text(shared_before.get("root"), "source root")))
    assessments: list[JsonObject] | None = [] if memory_policy_version is not None else None
    exceptions: list[JsonObject] | None = [] if memory_policy_version is not None else None
    if remote_context is None:
        values = [validate_attempt(bundle, root, attempt, git_query=git_query,
                                   validated_builds=None if is_v3 else validated_builds,
                                   reuse_context=reuse_context,
                                   shared_source=None if is_v3 else shared_source,
                                   memory_policy_version=memory_policy_version,
                                   memory_assessment_sink=assessments,
                                   memory_exception_sink=exceptions)
                  for attempt, is_v3 in zip(attempts, v3_rows, strict=True)]
    else:
        values = [validate_attempt(bundle, root, attempt, git_query=git_query,
                                   validated_builds=validated_builds, reuse_context=reuse_context,
                                   remote_context=remote_context,
                                   memory_policy_version=memory_policy_version,
                                   memory_assessment_sink=assessments,
                                   memory_exception_sink=exceptions) for attempt in attempts]
    memory_summary = _catalog_memory_summary(bundle, attempts, assessments=assessments)
    if exceptions:
        memory_summary["memoryPolicyExceptions"] = exceptions
    from html_performance_host_load_validation import verify_catalog_host_load
    verify_catalog_host_load(bundle, attempts, _host_load_source_records(
        bundle, root, first_expected, head, git_query=git_query,
        memory_policy_version=memory_policy_version))
    non_comparable_ids = {
        _text(_object(value["catalogCondition"], "catalog condition")["condition_id"],
              "non-comparable condition id")
        for value in values if value.get("comparisonStatus") == "nonComparable"
    }
    paired_conditions = sum(value.get("comparisonStatus") == "paired" for value in values)
    non_comparable_conditions = len(non_comparable_ids)
    require(
        (paired_conditions == 84 and non_comparable_conditions == 0)
        or (paired_conditions == 72
            and non_comparable_ids == set(NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES)),
        "catalog performance requires 84 paired conditions or the exact 72/12 comparison set",
    )
    candidate_samples = sum(_integer(value.get("candidateSamples"),
                                      "candidate sample count") for value in values)
    sample_records = sum(_integer(value.get("sampleRecords"),
                                   "sample record count") for value in values)
    phase_records = sum(_integer(value.get("phaseRecords"),
                                 "condition phase record count") for value in values)
    expected_samples = 84 * 25 + paired_conditions * 25
    require(candidate_samples == 84 * 25 and sample_records == expected_samples
            and phase_records == sample_records * len(PHASES),
            "catalog candidate/sample/phase totals differ")
    manifest, validation, catalog_plan, catalog_plan_ref = catalog_resources(
        values, bundle, root, diagnostic_catalog,
    )
    minimum_score = catalog_checks(
        bundle, values, root, first_expected, remote_context, manifest, validation, catalog_plan, catalog_plan_ref,
    )
    if shared_source is not None and shared_before is not None:
        require(current_source(root, shared_before, git_query=git_query) == shared_source.records,
                "source changed during catalog verification")
    result: JsonObject = {"head": head, "checks": 1680,
            "phaseRecords": phase_records, "sampleRecords": sample_records,
            "candidateSamples": candidate_samples,
            "conditions": 84, "candidateConditions": 84,
            "pairedConditions": paired_conditions,
            "nonComparableConditions": non_comparable_conditions,
            "htmlStage90": {"threshold": 90, "minimumScore": minimum_score,
                            "acceptance": validation["acceptance"],
                            "fontIdentityEquivalence": validation["fontIdentityEquivalence"]},
            "performanceNonregression": not bool(exceptions), **memory_summary}
    if exceptions:
        result["releaseAcceptance"] = {
            "kind": "issue-126-initial-rss-exception-v1",
            "memoryPolicyExceptions": exceptions,
        }
    return result
