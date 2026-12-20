from __future__ import annotations

import unittest
from performance_gate_fixture import JsonObject


class CatalogOperationStreamTestFixture(unittest.TestCase):
    @staticmethod
    def pointer_steps() -> list[JsonObject]:
        return [
            {"kind": kind, "targetNodeId": 7, "x": 12.5, "y": 20.0}
            for kind in ("move", "down", "up")
        ]

    @staticmethod
    def settled_timer_evidence() -> JsonObject:
        state_before = "microtask>ready>timer"
        state_after = "microtask>ready>timer"
        return {
            "schema": "krr-html84-operation-evidence-v1",
            "kind": "script-await-timer-microtask",
            "status": "observed",
            "sourceSha256Before": "a" * 64,
            "sourceSha256After": "a" * 64,
            "preFrame": {"generation": 1, "scrollY": 0},
            "postFrame": {"generation": 1, "scrollY": 0},
            "target": {"visible": True, "nodeId": 1, "selector": "#state"},
            "state": {"before": state_before, "after": state_after},
            "steps": [{
                "kind": "host-time-advance", "elapsedMs": 0, "timerRan": False,
                "microtaskCheckpoint": "runtime-advance-timers",
                "stateBefore": state_before, "stateAfter": state_after, "fixtureStateVerified": True,
            }],
            "delivery": "session-load-settled",
        }

    @staticmethod
    def settled_mutation_evidence() -> tuple[JsonObject, JsonObject]:
        expected: JsonObject = {"log": ["mutation", "resize"]}
        evidence: JsonObject = {
            "schema": "krr-html84-operation-evidence-v1",
            "kind": "script-await-mutation-delivery",
            "status": "observed",
            "sourceSha256Before": "a" * 64,
            "sourceSha256After": "a" * 64,
            "preFrame": {"generation": 1, "scrollY": 0},
            "postFrame": {"generation": 1, "scrollY": 0},
            "target": {"visible": True, "nodeId": 1, "selector": "#observed"},
            "state": {"before": expected, "after": expected},
            "steps": [{"kind": "session-load-settled-observer-state",
                       "stateBefore": expected, "stateAfter": expected}],
            "delivery": "session-load-settled",
        }
        return evidence, expected

    @staticmethod
    def script_event_evidence() -> JsonObject:
        start = {"result": "", "key": ""}
        typed = {"result": "", "key": ""}
        keyed = {"result": "", "key": "Shift"}
        submitted = {"result": "capture>bubble>input>capture>bubble>submit", "key": "Shift"}
        events: list[JsonObject] = [
            {"type": "focus", "targetNodeId": 7, "focused": True,
             "stateBefore": start, "stateAfter": start},
            {"type": "input", "targetNodeId": 7,
             "stateBefore": start, "stateAfter": typed},
            {"type": "keydown", "targetNodeId": 7, "key": "Shift",
             "stateBefore": typed, "stateAfter": keyed},
            {"type": "keyup", "targetNodeId": 7, "key": "Shift",
             "stateBefore": keyed, "stateAfter": keyed},
            {"type": "click", "targetNodeId": 8,
             "stateBefore": keyed, "stateAfter": submitted},
            {"type": "submit", "targetNodeId": 9,
             "stateBefore": keyed, "stateAfter": submitted},
        ]
        steps = [
            *CatalogOperationStreamTestFixture.pointer_steps(),
            {"kind": "text", "targetNodeId": 7, "text": "入力",
             "stateBefore": start, "stateAfter": typed},
            {"kind": "key_down", "targetNodeId": 7, "key": "Shift",
             "stateBefore": typed, "stateAfter": keyed},
            {"kind": "key_up", "targetNodeId": 7, "key": "Shift",
             "stateBefore": keyed, "stateAfter": keyed},
            *[
                {"kind": kind, "targetNodeId": 8, "x": 30.0, "y": 40.0}
                for kind in ("move", "down", "up")
            ],
        ]
        return {
            "schema": "krr-html84-operation-evidence-v1",
            "kind": "script-real-events",
            "status": "observed",
            "sourceSha256Before": "a" * 64,
            "sourceSha256After": "a" * 64,
            "preFrame": {"generation": 1, "scrollY": 0},
            "postFrame": {"generation": 1, "scrollY": 0},
            "target": {"visible": True, "nodeId": 7, "selector": "#field"},
            "steps": steps,
            "events": events,
            "state": {"before": start, "after": submitted},
            "delivery": "session-load",
        }

    @classmethod
    def toc_evidence(cls) -> JsonObject:
        source_sha = "a" * 64
        links: list[JsonObject] = []
        steps: list[JsonObject] = []
        previous_hash = ""
        for index, destination in enumerate(("#a", "#b", "#c")):
            pointer_trace: list[JsonObject] = [
                {"kind": kind, "targetNodeId": 20 + index, "x": 12.0 + index,
                 "y": 20.0, "preFrame": {"generation": index + 1, "scrollY": float(index)},
                 "postFrame": {"generation": index + 1, "scrollY": float(index)}}
                for kind in ("move", "down", "up")
            ]
            steps.extend(pointer_trace)
            links.append({
                "destination": destination,
                "hash": destination,
                "hashBefore": previous_hash,
                "hashAfter": destination,
                "scrollY": float(index),
                "frame": {"generation": index + 1, "contentHeight": 1500.0,
                          "scrollY": float(index)},
                "targetVisible": True,
                "sourceSha256": source_sha,
                "capturePath": f"/captures/toc-{index}.png",
                "captureSha256": str(index + 1) * 64,
                "svgPath": f"/captures/toc-{index}.svg",
                "svgSha256": str(index + 4) * 64,
                "pointerTrace": pointer_trace,
            })
            previous_hash = destination
        return {
            "schema": "krr-html84-operation-evidence-v1",
            "kind": "navigation-all-pointer-clicks",
            "status": "observed",
            "sourceSha256Before": source_sha,
            "sourceSha256After": source_sha,
            "preFrame": {"generation": 1, "scrollY": 0},
            "postFrame": {"generation": 4, "scrollY": 2.0},
            "target": {"visible": True, "nodeId": 20, "selector": "#a"},
            "state": {"before": {}, "after": {}},
            "steps": steps,
            "delivery": "session-load",
            "links": links,
        }
