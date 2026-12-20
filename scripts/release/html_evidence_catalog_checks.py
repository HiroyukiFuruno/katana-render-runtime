from __future__ import annotations

import math
from pathlib import Path
from typing import cast
from html_evidence_bundle import Bundle
from html_evidence_epoch_projection import fixed_source_pair
from html_evidence_fixture_state import _same_json
from html_evidence_types import JsonObject, SourceContract
from html_evidence_values import _integer, _numeric, _object, _objects, _text, digest, require


def catalog_checks(
    bundle: Bundle,
    values: list[JsonObject],
    root: Path,
    first_expected: JsonObject,
    remote_context: object,
    manifest: JsonObject,
    validation: JsonObject,
    catalog_plan: JsonObject,
    catalog_plan_ref: JsonObject,
) -> float:
    catalog_path = Path(_text(manifest.get("catalogPath"), "feature catalog path"))
    catalog_sha = _text(manifest.get("catalogSha256"), "feature catalog SHA")
    digest(catalog_sha)
    source_root = root if remote_context is None else Path(_text(
        bundle.json(fixed_source_pair(first_expected)["before"])["root"],
        "recorded source root"))
    catalog_relative = catalog_path.relative_to(source_root).as_posix()
    require(manifest.get("profile") == "catalog-stage90-captures"
            and manifest.get("acceptance") is False
            and catalog_plan.get("catalogPath") == str(catalog_path)
            and catalog_plan.get("catalogSha256") == catalog_sha
            and catalog_plan.get("profile") == "krr-html84-condition-plan-v1"
            and catalog_plan.get("acceptance") is False
            and manifest.get("planPath") == catalog_plan_ref["path"]
            and manifest.get("planSha256") == catalog_plan_ref["sha256"],
            "catalog manifest/plan binding differs")
    source = cast(SourceContract, values[0]["source"])
    require(source["source"].get(catalog_relative, (None,))[0] == catalog_sha,
            "catalog feature source is not current committed source")
    expected_catalog = _objects(catalog_plan.get("conditions"), "planned catalog condition")
    captured_catalog = _objects(manifest.get("conditions"), "captured catalog condition")
    validated_chrome = _objects(validation.get("conditions"), "validated Chrome conditions")
    require(len(expected_catalog) == len(captured_catalog) == len(validated_chrome) == 84,
            "catalog manifest/plan/Chrome validation coverage differs")
    actual_conditions = [_object(value["catalogCondition"], "measured catalog condition") for value in values]
    evidence_by_id = {
        _text(_object(value["catalogCondition"], "catalog condition")["condition_id"], "condition id"):
            _object(value["operationEvidenceRef"], "evidence reference")
        for value in values
    }
    require([_text(item.get("condition_id"), "measured condition id") for item in actual_conditions]
            == [_text(item.get("conditionId"), "planned condition id") for item in expected_catalog],
            "measured condition order or coverage differs")
    captured_by_id = {_text(item.get("conditionId"), "captured condition id"): item for item in captured_catalog}
    chrome_by_id = {_text(item.get("conditionId"), "validated Chrome condition id"): item
                    for item in validated_chrome}
    require(len(captured_by_id) == len(captured_catalog) == len(chrome_by_id) == len(validated_chrome),
            "catalog capture or Chrome validation ids are duplicated")
    for expected in expected_catalog:
        condition_id = _text(expected.get("conditionId"), "planned condition id")
        captured_value = captured_by_id.get(condition_id)
        if captured_value is None:
            raise ValueError(f"captured catalog condition is missing: {condition_id}")
        captured = captured_value
        match = next(item for item in actual_conditions if item["condition_id"] == condition_id)
        for plan_key, output_key in (("caseId", "case_id"), ("state", "state"),
                                     ("operationKind", "operation_kind"),
                                     ("targetSelector", "target_selector"),
                                     ("sourceSha256", "fixture_sha256")):
            require(expected.get(plan_key) == match.get(output_key),
                    f"measured catalog {output_key} differs: {condition_id}")
        require(expected.get("viewport") == match.get("viewport")
                and captured.get("caseId") == expected.get("caseId")
                and captured.get("state") == expected.get("state")
                and captured.get("operationKind") == expected.get("operationKind")
                and captured.get("sourceSha256") == expected.get("sourceSha256")
                and captured.get("viewport") == expected.get("viewport"),
                f"measured/captured catalog tuple differs: {condition_id}")
        evidence_ref = evidence_by_id[condition_id]
        require(captured.get("krrReportPath") == evidence_ref["path"]
                and captured.get("krrReportSha256") == evidence_ref["sha256"],
                f"measured catalog evidence ref differs: {condition_id}")
        chrome_row = chrome_by_id.get(condition_id)
        if chrome_row is None:
            raise ValueError(f"strict Chrome validation is missing: {condition_id}")
        require(captured.get("status") == "captured"
                and _same_json(captured.get("chromeState"), captured.get("krrState")),
                f"catalog Chrome/KRR state is not captured and identical: {condition_id}")
        match_value = next(value for value in values
                           if _object(value["catalogCondition"], "catalog condition")["condition_id"] == condition_id)
        chrome_capture_ref = _object(match_value["chromeCaptureRef"], "Chrome capture reference")
        chrome_receipt_ref = _object(match_value["chromeReceiptRef"], "Chrome receipt reference")
        for row, kind, ref in ((chrome_row, "capture", chrome_capture_ref),
                               (chrome_row, "receipt", chrome_receipt_ref)):
            path_key, sha_key, size_key = kind + "Path", kind + "Sha256", kind + "Size"
            transported_path = bundle.file(ref)
            require(row.get(path_key) == ref["path"] and row.get(sha_key) == ref["sha256"]
                    and row.get(size_key) == ref.get("size")
                    and _integer(row.get(size_key), kind + " size") == transported_path.stat().st_size,
                    f"strict Chrome {kind} transport binding differs: {condition_id}")
        require(_same_json(chrome_row.get("state"), captured.get("chromeState")),
                f"strict Chrome state differs from catalog condition: {condition_id}")
        krr_capture_ref = {"path": captured["krrCapturePath"], "sha256": captured["krrCaptureSha256"]}
        krr_capture_file = bundle.file(krr_capture_ref)
        require(chrome_row.get("krrCapturePath") == krr_capture_ref["path"]
                and chrome_row.get("krrCaptureSha256") == krr_capture_ref["sha256"]
                and _integer(chrome_row.get("krrCaptureSize"), "KRR capture size") == krr_capture_file.stat().st_size,
                f"independent stage90 KRR capture binding differs: {condition_id}")
        score = _numeric(chrome_row.get("score"), "independent stage90 score")
        require(math.isfinite(score) and score >= 90,
                f"independent stage90 score is below 90: {condition_id}")
    minimum_score = min(_numeric(row.get("score"), "independent stage90 score")
                        for row in validated_chrome)
    return minimum_score
