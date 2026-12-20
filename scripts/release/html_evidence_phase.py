from __future__ import annotations

import math
from html_evidence_types import JsonObject
from html_evidence_values import _finite_number, _is_finite_zero, _number


def _is_proven_zero_scroll_full_y(sample: JsonObject, value: JsonObject) -> bool:
    frame = value.get("frame")
    viewport = sample.get("viewport")
    frame_viewport = frame.get("viewport") if isinstance(frame, dict) else None
    content_height = frame.get("content_height") if isinstance(frame, dict) else None
    if (
        not isinstance(viewport, dict)
        or not isinstance(frame_viewport, dict)
        or frame_viewport != viewport
    ):
        return False
    height = viewport.get("height")
    scale = _finite_number(viewport.get("scale"))
    content_height_number = _finite_number(content_height)
    if (
        type(height) is not int
        or height <= 0
        or scale is None
        or scale <= 0
        or content_height_number is None
        or content_height_number <= 0
    ):
        return False
    logical_height = height / scale
    return (
        value.get("actual_bottom") is True
        and type(value.get("scroll_steps")) is int
        and value["scroll_steps"] == 0
        and _is_finite_zero(value.get("max_scroll"))
        and _is_finite_zero(value.get("final_scroll_y"))
        and _is_finite_zero(value.get("max_frame_elapsed_ms"))
        and isinstance(frame, dict)
        and _is_finite_zero(frame.get("scroll_y"))
        and math.isfinite(logical_height)
        and math.floor(content_height_number + 0.5) <= logical_height
    )


def _phase_sample(sample: JsonObject, phase: str) -> tuple[float, float]:
    phases = sample.get("phases")
    if not isinstance(phases, dict) or phase not in phases:
        raise ValueError(f"sample is missing phase {phase}")
    value = phases[phase]
    if phase in ("post_operation", "same_session_resize"):
        if not isinstance(value, dict):
            raise ValueError("post_operation must be an object")
        value = value.get("measurement")
    if not isinstance(value, dict):
        raise ValueError(f"phase {phase} must be an object")
    raw_elapsed = value.get("elapsed_ms")
    zero_scroll_full_y = phase == "full_y" and _is_proven_zero_scroll_full_y(sample, value)
    elapsed = (
        0.0
        if zero_scroll_full_y and _is_finite_zero(raw_elapsed)
        else _number(raw_elapsed, f"{phase}.elapsed_ms")
    )
    rss = _number(value.get("peak_rss_bytes"), f"{phase}.peak_rss_bytes")
    return elapsed, rss
