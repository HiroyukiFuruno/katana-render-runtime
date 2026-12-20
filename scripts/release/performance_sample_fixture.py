from __future__ import annotations

from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate
from performance_json_fixture import json_object_at


def attempt_samples(expected: JsonObject, width: int, height: int) -> list[JsonObject]:
    samples = []
    for sample in range(5):
        phases: dict[str, object] = {
            p: {
                "elapsed_ms": 10,
                "peak_rss_bytes": 100,
                "frame": {
                    "viewport": expected["viewport"],
                    "pixel_bytes": width * height * 4,
                },
            }
            for p in gate.PHASES
        }
        json_object_at(phases, "full_y").update(
            actual_bottom=True,
            scroll_steps=3,
            max_scroll=1000,
            final_scroll_y=1000,
            max_frame_elapsed_ms=10,
        )
        json_object_at(phases, "full_y", "frame")["scroll_y"] = 1000
        phases["post_operation"] = {
            "operation": expected["operation"],
            "expected_dom_state_sha256": expected["expected_dom_state_sha256"],
            "measurement": phases["post_operation"],
            "generation_before": 1,
            "generation_after": 2,
            "pixel_sha_before": "2" * 64,
            "pixel_sha_after": "3" * 64,
            "visual_change_observed": True,
        }
        resized_viewport = {"width": width - max(width // 4, 1), "height": height, "scale": 1}
        phases["same_session_resize"] = {
            "measurement": {
                "elapsed_ms": 10,
                "peak_rss_bytes": 100,
                "frame": {"viewport": resized_viewport,
                          "pixel_bytes": resized_viewport["width"] * height * 4},
            },
            "resize_evidence": {
                "from_viewport": expected["viewport"],
                "to_viewport": resized_viewport,
                "generation_before": 2,
                "generation_after": 3,
                "real_raster_frame": True,
            },
        }
        samples.append(
            {"sample": sample, "viewport": expected["viewport"], "phases": phases}
        )
    return samples
