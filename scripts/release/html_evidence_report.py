from __future__ import annotations

from html_evidence_phase import _phase_sample
from html_evidence_policy import DISPLAY_COMPLETION_LIMIT_MS, DISPLAY_COMPLETION_PHASES, PHASES
from html_evidence_types import JsonObject
from html_evidence_values import _integer, _nonnegative_number, _object, _objects, require


def _validate_report(
    report: JsonObject, expected: JsonObject, *, allow_empty_samples: bool = False,
) -> tuple[str, list[JsonObject]]:
    arm = report.get("arm")
    expected_arms = _object(expected["arms"], "expected arms")
    if not isinstance(arm, str) or arm not in expected_arms:
        raise ValueError(f"unknown arm provenance: {arm!r}")
    source_sha = report.get("source_sha256")
    if source_sha != expected["fixture_sha256"]:
        raise ValueError("report fixture SHA does not match expected provenance")
    viewport = report.get("viewport")
    if not isinstance(viewport, dict) or set(("width", "height", "scale")) - viewport.keys():
        raise ValueError("report has incomplete viewport provenance")
    if viewport != expected["viewport"]:
        raise ValueError("report viewport does not match expected provenance")
    for key in ("operation_plan_sha256", "operation", "expected_dom_state_sha256"):
        if report.get(key) != expected[key]:
            raise ValueError(f"report metadata mismatch for {key}")
    provenance = report.get("provenance")
    expected_arm = _object(expected_arms[arm], "expected arm")
    if not isinstance(provenance, dict):
        raise ValueError("report has no provenance")
    for key in ("binary_sha256", "source_snapshot_sha256", "deps_lock_sha256"):
        expected_key = {"binary_sha256": "binary_sha256", "source_snapshot_sha256": "source_snapshot_sha256", "deps_lock_sha256": "lock_sha256"}[key]
        if provenance.get(key) != expected_arm.get(expected_key, expected.get(expected_key)):
            raise ValueError(f"{arm} provenance mismatch for {key}")
    for key in ("rustc", "cargo", "environment_sha256"):
        if provenance.get(key) != _object(expected["provenance"], "expected provenance")[key]:
            raise ValueError(f"{arm} provenance mismatch for {key}")
    catalog = expected.get("catalogCondition")
    if catalog is not None:
        identity = _object(catalog, "expected catalog condition")
        evidence_ref = _object(expected["operationEvidenceRef"], "operation evidence reference")
        if (
            report.get("condition_id") != identity["condition_id"]
            or report.get("case_id") != identity["case_id"]
            or report.get("state") != identity["state"]
            or report.get("operation_kind") != identity["operation_kind"]
            or report.get("operation_evidence_ref") != evidence_ref
            or report.get("catalog_condition") != identity
        ):
            raise ValueError("report catalog condition identity differs")
    samples = report.get("samples")
    if not isinstance(samples, list) or (not samples and not allow_empty_samples):
        raise ValueError("report has no samples")
    if report.get("sample_count") != len(samples):
        raise ValueError("sample_count does not match samples")
    sample_objects = _objects(samples, "sample")
    for sample in sample_objects:
        for phase in PHASES:
            elapsed, _ = _phase_sample(sample, phase)
            require(arm != "candidate" or phase not in DISPLAY_COMPLETION_PHASES
                    or elapsed < DISPLAY_COMPLETION_LIMIT_MS,
                    f"candidate {phase} frame completion must be under 3000 ms")
        full_y = _object(_object(sample["phases"], "sample phases")["full_y"], "full-Y phase")
        if arm == "candidate":
            maximum_frame_elapsed = _nonnegative_number(
                full_y.get("max_frame_elapsed_ms"), "full-Y max frame elapsed"
            )
            require(maximum_frame_elapsed < DISPLAY_COMPLETION_LIMIT_MS,
                    "candidate full-Y frame completion must be under 3000 ms")
            scroll_steps = _integer(full_y["scroll_steps"], "full-Y scroll steps")
            max_scroll = _nonnegative_number(full_y.get("max_scroll"), "full-Y max scroll")
            final_scroll = _nonnegative_number(full_y.get("final_scroll_y"), "full-Y final scroll")
            bottom_frame = _object(full_y.get("frame"), "full-Y bottom frame")
            frame_scroll = _nonnegative_number(
                bottom_frame.get("scroll_y"), "full-Y bottom frame scroll"
            )
            full_y_ok = (
                full_y["actual_bottom"] is True
                and max_scroll == final_scroll == frame_scroll
                and scroll_steps >= 0
                and (
                    (scroll_steps > 0 and max_scroll > 0)
                    or (catalog is not None and scroll_steps == 0 and max_scroll == 0)
                )
            )
            require(full_y_ok, "full-Y span incomplete")
        resize = _object(_object(sample["phases"], "sample phases")["same_session_resize"],
                         "same-session resize")
        evidence = _object(resize.get("resize_evidence"), "resize evidence")
        from_viewport = _object(evidence.get("from_viewport"), "resize source viewport")
        to_viewport = _object(evidence.get("to_viewport"), "resize target viewport")
        from_width = _integer(from_viewport.get("width"), "resize source width")
        from_height = _integer(from_viewport.get("height"), "resize source height")
        resize_width = _integer(to_viewport.get("width"), "resize target width")
        resize_height = _integer(to_viewport.get("height"), "resize target height")
        generation_before = _integer(evidence.get("generation_before"), "resize generation before")
        generation_after = _integer(evidence.get("generation_after"), "resize generation after")
        require(from_viewport == expected["viewport"] and to_viewport != from_viewport,
                "same-session resize viewport transition differs")
        expected_resize_width = (from_width - max(from_width // 4, 1)) if from_width > 1 else 2
        require(to_viewport.get("scale") == from_viewport.get("scale")
                and resize_width == expected_resize_width and resize_height == from_height,
                "same-session resize target viewport is invalid")
        require(generation_after > generation_before
                and evidence.get("real_raster_frame") is True,
                "same-session resize did not produce a new raster frame")
        operation = _object(_object(sample["phases"], "sample phases")["post_operation"], "sample operation")
        catalog = expected.get("catalogCondition")
        if catalog is None:
            if operation["operation"] != expected["operation"]:
                raise ValueError("sample operation does not match operation plan")
            if operation["expected_dom_state_sha256"] != expected["expected_dom_state_sha256"]:
                raise ValueError("sample expected-state SHA does not match operation plan")
        else:
            identity = _object(catalog, "expected catalog condition")
            if sample.get("catalog_condition") != {
                "profile": "catalog-plan84",
                "condition_id": identity["condition_id"],
                "case_id": identity["case_id"],
                "state": identity["state"],
                "operation_kind": identity["operation_kind"],
                "operation_evidence_sha256": _object(expected["operationEvidenceRef"], "operation evidence reference")["sha256"],
            }:
                raise ValueError("sample catalog condition identity differs")
    return arm, sample_objects
