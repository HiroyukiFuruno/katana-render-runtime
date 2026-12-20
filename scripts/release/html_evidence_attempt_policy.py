from __future__ import annotations

from pathlib import Path
from typing import cast
from html_evidence_aggregate import evaluate_measurement_policy
from html_evidence_bundle import Bundle
from html_evidence_policy import PHASES
from html_evidence_rss import _require_v2_memory_policy
from html_evidence_summary import _validated_attempt_summary
from html_evidence_types import JsonObject, SourceContract
from html_evidence_values import _integer, _object, _objects, _text, require


def attempt_policy(
    bundle: Bundle,
    root: Path,
    expected: JsonObject,
    result: JsonObject,
    manifest: JsonObject,
    catalog_expected: object,
    source: SourceContract,
    paths: list[Path],
    candidate_reports: list[JsonObject],
    is_non_comparable: bool,
    non_comparable_fragment: str | None,
    non_comparable_failure: JsonObject | None,
    memory_policy_version: str | None,
    memory_assessment_sink: list[JsonObject] | None,
    memory_exception_sink: list[JsonObject] | None,
    memory_acceptance_sink: list[bool] | None,
    allow_memory_rejected: bool,
) -> JsonObject:
    if is_non_comparable:
        condition = _object(catalog_expected, "non-comparable catalog condition")
        condition_id = _text(condition.get("condition_id"), "non-comparable condition id")
        first_failure = cast(JsonObject, non_comparable_failure)
        expected_failures: list[JsonObject] = [first_failure]
        expected_failures.extend({
            "status": "missing",
            "reason": "baseline skipped after known fragment refusal",
            "afterFailure": first_failure,
        } for _ in range(4))
        require(manifest.get("failures") == expected_failures,
                "non-comparable skipped baseline slots differ")
        require(len(candidate_reports) == 5
                and sum(len(_objects(row["samples"], "candidate samples"))
                        for row in candidate_reports) == 25,
                "non-comparable candidate requires all 25 samples")
        expected_policy: JsonObject = {
            "status": "nonComparable",
            "policyPass": False,
            "reason": "known baseline fragment navigation refusal",
            "conditionId": condition_id,
            "fragment": non_comparable_fragment,
            "candidateOperationalPass": True,
            "candidateSamples": 25,
            "phaseRecords": len(PHASES) * 25,
        }
        require(result.get("policy") == expected_policy,
                "saved non-comparable candidate policy differs")
        memory_accepted = _require_v2_memory_policy(
            bundle, expected, result, paths, non_comparable=True,
            root=root,
            policy_version=memory_policy_version, assessment_sink=memory_assessment_sink,
            exception_sink=memory_exception_sink,
            allow_rejected=allow_memory_rejected,
        )
        if memory_acceptance_sink is not None:
            memory_acceptance_sink.append(memory_accepted)
        return _validated_attempt_summary(
            expected, source, "nonComparable", candidate_samples=25,
            sample_records=25,
            phase_records=len(PHASES) * 25,
        )
    canonical_policy = evaluate_measurement_policy(paths, expected)
    aggregate = _object(canonical_policy["aggregate"], "canonical aggregate")
    require(aggregate["measurement_executed"] is True, "actual measurements absent")
    saved = _object(result["policy"], "measurement policy")
    require(saved == canonical_policy, "saved paired policy differs from raw reports")
    memory_accepted = _require_v2_memory_policy(
        bundle, expected, result, paths, non_comparable=False,
        root=root,
        policy_version=memory_policy_version, assessment_sink=memory_assessment_sink,
        exception_sink=memory_exception_sink,
        allow_rejected=allow_memory_rejected,
    )
    if memory_acceptance_sink is not None:
        memory_acceptance_sink.append(memory_accepted)
    if not memory_accepted and "memoryPolicy" not in result:
        require(canonical_policy["policyPass"] is True, "paired time/RSS regression")
    require(result.get("comparisonStatus") == "paired",
            "paired condition comparison status differs")
    arms = _object(aggregate["arms"], "aggregate arms")
    arm_values = [_object(value, "aggregate arm") for value in arms.values()]
    require(all(a["sample_count"] == 25 and all(
        _object(
            _object(a["phases"], "aggregate phases")[phase],
            f"{phase} aggregate",
        )["sample_count"] == 25
        for phase in PHASES
    ) for a in arm_values), f"{len(PHASES) * 50} phase records required")
    # 診断用acceptance:falseは許可し、生データの20条件だけで受理する。
    return _validated_attempt_summary(
        expected, source, "paired", candidate_samples=25, sample_records=50,
        phase_records=_integer(canonical_policy.get("phaseRecords"),
                               "paired phase record count"),
    )
