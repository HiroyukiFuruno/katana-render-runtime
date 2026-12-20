from __future__ import annotations

from html_evidence_policy import PHASES
from html_evidence_types import JsonObject
from html_evidence_values import _array, _integer, _numeric, _object, _text, digest, require


def validate_measurement_sample(
    sample: JsonObject, expected: JsonObject, plan: JsonObject, *, candidate: bool,
) -> None:
    """Validate the frame and operation evidence of one real worker sample."""
    viewport = _object(expected["viewport"], "viewport")
    require(sample.get("viewport") == viewport, "worker viewport differs")
    phases = _object(sample.get("phases"), "sample phases")
    require(set(phases) == set(PHASES), "incomplete sample/phase coverage")
    for phase in PHASES:
        measured = _object(phases[phase], "measured phase")
        if phase in ("post_operation", "same_session_resize"):
            measured = _object(measured["measurement"], "post-operation measurement")
        frame = _object(measured["frame"], "measured frame")
        expected_frame_viewport = viewport
        if phase == "same_session_resize":
            resize = _object(phases[phase], "same-session resize")
            resize_evidence = _object(resize["resize_evidence"], "resize evidence")
            expected_frame_viewport = _object(resize_evidence["to_viewport"], "resize target viewport")
        expected_pixels = (_integer(expected_frame_viewport["width"], "frame viewport width")
                           * _integer(expected_frame_viewport["height"], "frame viewport height") * 4)
        require(frame["viewport"] == expected_frame_viewport and frame["pixel_bytes"] == expected_pixels,
                "actual rendered viewport differs")
    if candidate:
        _validate_candidate_operation(phases, expected, plan)


def _validate_candidate_operation(phases: JsonObject, expected: JsonObject, plan: JsonObject) -> None:
    operation = _object(phases["post_operation"], "post operation")
    catalog_expected = expected.get("catalogCondition")
    if catalog_expected is None:
        digest(operation["pixel_sha_before"])
        digest(operation["pixel_sha_after"])
        require(_numeric(operation["generation_after"], "generation after") > _numeric(operation["generation_before"], "generation before") and operation["pixel_sha_before"] != operation["pixel_sha_after"] and operation["visual_change_observed"] is True, "operation did not produce a changed frame")
        return
    operation_evidence = _object(operation.get("catalog_operation"), "catalog operation result")
    catalog = _object(catalog_expected, "catalog condition")
    require(operation_evidence.get("condition_id") == catalog["condition_id"]
            and operation_evidence.get("case_id") == catalog["case_id"]
            and operation_evidence.get("state") == catalog["state"]
            and operation_evidence.get("operation_kind") == catalog["operation_kind"]
            and operation_evidence.get("operation_evidence_sha256") == _object(expected["operationEvidenceRef"], "operation evidence ref")["sha256"],
            "catalog post-operation identity differs")
    if not plan["operationStream"]:
        require(operation_evidence.get("delivery") == "measured-close-and-new-session-open",
                "catalog static state did not use a measured close/reopen")
    else:
        dispatched = _array(operation_evidence.get("dispatched_inputs"), "dispatched catalog inputs")
        expected_kinds = [{"pointer_move": "pointer_move", "pointer_down": "pointer_down",
                           "pointer_up": "pointer_up", "text": "text", "key_down": "key_down",
                           "key_up": "key_up", "scroll": "scroll", "advance_time": "advance_time"}[_text(_object(item, "catalog operation stream item")["kind"], "catalog operation kind")]
                          for item in _array(plan["operationStream"], "operation stream")]
        require(dispatched == expected_kinds, "catalog dispatched inputs differ from observed operation stream")
