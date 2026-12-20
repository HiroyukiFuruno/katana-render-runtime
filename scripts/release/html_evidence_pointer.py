from __future__ import annotations

import math
from html_evidence_types import JsonObject
from html_evidence_values import _integer, _numeric, _object, require


def _catalog_pointer_stream(steps: list[JsonObject]) -> list[JsonObject]:
    require(len(steps) >= 3 and len(steps) % 3 == 0,
            "catalog pointer trace must contain complete move/down/up groups")
    stream: list[JsonObject] = []
    for index in range(0, len(steps), 3):
        group = steps[index:index + 3]
        move, down, up = group
        require([step.get("kind") for step in group] == ["move", "down", "up"],
                "catalog pointer trace order differs")
        for step in group:
            expected_fields = {"kind", "targetNodeId", "x", "y"}
            if "preFrame" in step or "postFrame" in step:
                require({"preFrame", "postFrame"} <= set(step)
                        and set(step) <= expected_fields | {"preFrame", "postFrame"},
                        "catalog pointer frame fields differ")
                for frame_key in ("preFrame", "postFrame"):
                    frame = _object(step.get(frame_key), "pointer frame")
                    require(set(frame) in ({"generation", "scrollY"},
                                           {"generation", "contentHeight", "scrollY"})
                            and _integer(frame.get("generation"), "pointer generation") > 0
                            and math.isfinite(_numeric(frame.get("scrollY"), "pointer scroll"))
                            and _numeric(frame.get("scrollY"), "pointer scroll") >= 0
                            and ("contentHeight" not in frame or (
                                math.isfinite(_numeric(frame.get("contentHeight"), "pointer content height"))
                                and _numeric(frame.get("contentHeight"), "pointer content height") >= 0)),
                            "catalog pointer frame identity is incomplete")
            else:
                require(set(step) == expected_fields, "catalog pointer dispatch fields differ")
            require(_integer(step.get("targetNodeId"), "pointer target node") > 0,
                    "catalog pointer trace has no target node")
            for coordinate in ("x", "y"):
                number = _numeric(step.get(coordinate), "pointer " + coordinate)
                require(math.isfinite(number), "catalog pointer coordinate is not finite")
            require(move["targetNodeId"] == down["targetNodeId"] == up["targetNodeId"]
                and move["x"] == down["x"] == up["x"]
                and move["y"] == down["y"] == up["y"],
                "catalog pointer trace target or coordinates differ")
        stream.extend([
            {"kind": "pointer_move", "x": move["x"], "y": move["y"]},
            {"kind": "pointer_down", "x": down["x"], "y": down["y"], "button": 0},
            {"kind": "pointer_up", "x": up["x"], "y": up["y"], "button": 0},
        ])
    return stream
