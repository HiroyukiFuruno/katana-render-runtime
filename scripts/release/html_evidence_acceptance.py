from __future__ import annotations

from html_evidence_bundle import Bundle
from html_evidence_types import JsonObject
from html_evidence_values import _array, _object, require


def _require_catalog_attempt_set(attempts: list[JsonObject], first_expected: JsonObject) -> None:
    require(len(attempts) == 84, "formal HTML performance requires all 84 catalog conditions")
    require("catalogCondition" in first_expected,
            "formal HTML performance requires catalog-bound current-source evidence")


def _require_html84_acceptance(validation: JsonObject, *, diagnostic: bool = False) -> None:
    if diagnostic:
        require(validation.get("acceptance") is False
                and validation.get("fontIdentityEquivalence") == "not-established",
                "HTML84 diagnostic evidence must remain unaccepted with font identity unresolved")
        return
    require(validation.get("acceptance") is True,
            "HTML84 visual acceptance is not established")
    require(validation.get("fontIdentityEquivalence") == "established",
            "HTML84 same-font equivalence is not established")


def _require_formal_release_result(result: JsonObject) -> None:
    stage90 = _object(result.get("htmlStage90"), "HTML84 stage90 result")
    _require_html84_acceptance(stage90)
    if result.get("performanceNonregression") is True:
        require("releaseAcceptance" not in result,
                "strict non-regression cannot carry a release exception")
        return
    raw_acceptance = result.get("releaseAcceptance")
    try:
        acceptance = _object(raw_acceptance, "release exception acceptance")
    except ValueError as error:
        raise ValueError("HTML performance non-regression is not established") from error
    exceptions = _array(acceptance.get("memoryPolicyExceptions"), "release exception conditions")
    exception_rows: list[JsonObject] = [_object(row, "release exception condition") for row in exceptions]
    condition_ids = {
        "events/expected-state/620x900@1",
        "events/expected-state/960x720@1",
        "input-state/focus-visible/960x720@1",
    }
    require(acceptance.get("kind") == "issue-126-initial-rss-exception-v1"
            and result.get("performanceNonregression") is False
            and len(exceptions) == 3
            and {row.get("conditionId") for row in exception_rows} == condition_ids
            and all(row.get("issue") == 126
                    and row.get("originalPolicyPass") is False
                    and row.get("phase") == "cold_open"
                    for row in exception_rows),
            "HTML performance non-regression is not established")


def _catalog_memory_summary(bundle: Bundle, attempts: list[JsonObject], *,
                            assessments: list[JsonObject] | None = None) -> JsonObject:
    """Summarize only attempts already authenticated by validate_attempt."""
    results = [bundle.json(attempt["result"]) for attempt in attempts]
    present = ["memoryPolicy" in result for result in results]
    if not any(present):
        return {}
    require(len(results) == 84 and all(present),
            "catalog memory policy requires all 84 conditions")
    from html_performance_memory_policy import SUPPORTED_POLICY_VERSIONS

    if assessments is not None:
        versions = {row.get("version") for row in assessments}
        require(len(assessments) == 84 and len(versions) == 1
                and versions <= set(SUPPORTED_POLICY_VERSIONS),
                "catalog memory policy assessment differs")
        return {"memoryPolicyVersion": next(iter(versions)), "retainedMemoryConditions": 84,
                "memoryPolicyAssessments": assessments}
    versions = {_object(result["memoryPolicy"], "memory policy").get("version") for result in results}
    require(len(versions) == 1 and versions <= set(SUPPORTED_POLICY_VERSIONS),
            "catalog memory policy version differs")
    return {"memoryPolicyVersion": next(iter(versions)), "retainedMemoryConditions": 84}
