from __future__ import annotations

import math
from pathlib import Path
from typing import cast
from collections.abc import Mapping
from html_evidence_baseline import _validate_noncomparable_baseline_order
from html_evidence_bundle import Bundle
from html_evidence_execution import execution_binary_refs, planned_execution_inputs, require_execution_binary_role
from html_evidence_policy import PHASES, non_comparable_baseline_fragment
from html_evidence_provenance import provenance_file_refs, validate_context_input_refs
from html_evidence_report import _validate_report
from html_evidence_sample import validate_measurement_sample
from html_evidence_types import JsonObject
from html_evidence_values import _numeric, _object, _objects, _text, read_json, require


def attempt_rows(
    bundle: Bundle,
    root: Path,
    expected: JsonObject,
    manifest: JsonObject,
    catalog_expected: object,
    recorded_root: Path,
    is_v3: bool,
    plan: JsonObject,
    dom: JsonObject,
    capture_ref: JsonObject | None,
    link_capture_refs: list[JsonObject],
    before_context: JsonObject,
    remote_context: object,
    result: JsonObject,
    expected_arms: JsonObject,
    provenance: JsonObject,
    expected_baseline: str,
    source_pair: JsonObject,
    validated_builds: Mapping[str, JsonObject] | None,
) -> tuple[list[Path], list[JsonObject], bool, str | None, JsonObject | None]:
    provenance_refs = (provenance_file_refs(dom, file_resolver=bundle.file if remote_context is not None or is_v3 else None)
                       if catalog_expected is not None else [])
    binary_refs = execution_binary_refs(bundle, expected, validated_builds)
    context_inputs = validate_context_input_refs(
        before_context, expected, _object(source_pair["snapshot"], "snapshot reference"),
        capture_ref if catalog_expected is not None else None, link_capture_refs, provenance_refs,
        planned_execution_inputs(recorded_root if catalog_expected is not None else root, expected, binary_refs),
    )
    require(manifest["measurement_executed"] is True and manifest["input_sha256"] == expected["fixture_sha256"] and manifest["environment_sha256"] == provenance["environment_sha256"], "runner context differs")
    if catalog_expected is not None:
        catalog = _object(catalog_expected, "catalog condition")
        require(manifest.get("condition_id") == catalog["condition_id"]
                and manifest.get("operation_evidence_ref") == expected["operationEvidenceRef"],
                "catalog pair manifest condition/evidence differs")
    order, pins = _objects(manifest["order"], "pair order"), _objects(expected["reportPins"], "report pins")
    require(len(order) == len(pins) == 10, "five paired runs required")
    non_comparable_fragment = non_comparable_baseline_fragment(expected)
    is_non_comparable = manifest.get("measurement_status") == "nonComparable"
    non_comparable_failure: JsonObject | None = None
    if is_non_comparable:
        non_comparable_condition = _object(catalog_expected, "non-comparable catalog condition")
        require(non_comparable_fragment is not None
                and result.get("comparisonStatus") == "nonComparable",
                "non-comparable measurement is not an approved baseline condition")
        failures = _objects(manifest.get("failures"), "non-comparable failures")
        require(len(failures) == 5, "non-comparable condition must retain five baseline slots")
        non_comparable_failure = failures[0]
        require(non_comparable_failure.get("status") == "nonComparable"
                and non_comparable_failure.get("conditionId") == non_comparable_condition["condition_id"]
                and non_comparable_failure.get("fragment") == non_comparable_fragment,
                "non-comparable failure does not match its catalog condition")
    else:
        require(result.get("comparisonStatus") == "paired",
                "paired comparison status is missing")
    paths = []
    candidate_reports: list[JsonObject] = []
    for index in range(len(order)):
        row, pin = order[index], pins[index]
        pair = index // 2
        arm = ("baseline", "candidate")[index % 2] if pair % 2 == 0 else ("candidate", "baseline")[index % 2]
        raw_arm = expected_baseline if arm == "baseline" else arm
        binary_sha = _object(expected_arms[raw_arm], "expected arm")["binary_sha256"]
        require(row["arm"] == arm and type(row["pair_index"]) is int and row["pair_index"] == pair and row["executable_sha256"] == binary_sha, "pair order/binary differs")
        require_execution_binary_role(row, binary_refs[arm])
        bundle.file({"path": row["executable"], "sha256": binary_sha})
        binary_context = context_inputs[_text(row["executable"], "executable path")]
        require(binary_context["exists"] is True and binary_context["sha256"] == binary_sha, "binary context proof differs")
        require(row["output"] == pin["path"] and Path(_text(pin["path"], "report path")).name == f"{arm}-{pair}.json", "report path/order differs")
        path = bundle.file(pin)
        require(path.name == f"{arm}-{pair}.json", "transport must retain report basename")
        report = read_json(path)
        if is_non_comparable and arm == "baseline":
            require(non_comparable_failure is not None,
                    "non-comparable baseline failure is missing")
            _validate_noncomparable_baseline_order(
                bundle, expected, row, report, pair,
                cast(str, non_comparable_fragment), cast(JsonObject, non_comparable_failure),
            )
            continue
        require(report["measurement_executed"] is True and type(report["pair_index"]) is int and type(report["sample_count"]) is int and report["sample_count"] == 5, "actual five samples required")
        if is_non_comparable:
            arm_from_report, samples_from_report = _validate_report(report, expected)
            require(arm_from_report == "candidate" and len(samples_from_report) == 5
                    and not report.get("failure"),
                    "non-comparable candidate report must contain five samples")
            candidate_reports.append(report)
        if catalog_expected is not None:
            catalog = _object(catalog_expected, "catalog condition")
            require(report.get("condition_id") == catalog["condition_id"]
                    and report.get("case_id") == catalog["case_id"]
                    and report.get("state") == catalog["state"]
                    and report.get("operation_kind") == catalog["operation_kind"]
                    and report.get("operation_evidence_ref") == expected["operationEvidenceRef"]
                    and report.get("catalog_condition") == catalog,
                    "catalog raw performance report identity differs")
        samples = _objects(report["samples"], "report samples")
        require([s["sample"] for s in samples] == list(range(5)) and all(type(s["sample"]) is int and set(_object(s["phases"], "sample phases")) == set(PHASES) for s in samples), "incomplete sample/phase coverage")
        for sample in samples:
            validate_measurement_sample(sample, expected, plan, candidate=arm == "candidate")
        loads = _objects(row["workerLoads"], "worker loads")
        require(len(loads) == 5, "all five worker load observations required")
        for load in loads:
            require(set(load) == {"before", "after"} and all(type(load[k]) in (int, float) and math.isfinite(_numeric(load[k], "worker load")) and 0 <= _numeric(load[k], "worker load") <= 0.25 for k in ("before", "after")), "worker quiet load limit exceeded")
        require(row["load_ratio_before"] == max(_numeric(x["before"], "worker before load") for x in loads) and row["load_ratio_after"] == max(_numeric(x["after"], "worker after load") for x in loads), "worker load aggregate differs")
        for key in ("load_ratio_before", "load_ratio_after"):
            value = _numeric(row[key], "quiet load")
            require(type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 0.25, "quiet load limit exceeded")
        if not is_non_comparable or arm == "candidate":
            paths.append(path)
    return paths, candidate_reports, is_non_comparable, non_comparable_fragment, non_comparable_failure
