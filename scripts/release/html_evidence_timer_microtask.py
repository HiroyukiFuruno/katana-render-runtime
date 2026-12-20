from __future__ import annotations

import math
from html_evidence_fixture_state import _same_json
from html_evidence_types import JsonObject
from html_evidence_values import _numeric, _object, _objects, require


def timer_microtask(evidence: JsonObject, steps: list[JsonObject], expected_state: object | None, report_state: object | None) -> list[JsonObject]:
    if evidence.get("delivery") == "session-load-settled":
        state = _object(evidence.get("state"), "settled timer operation state")
        settled_steps = _objects(evidence.get("steps", []), "settled timer operation step")
        require(
            set(evidence) == {
                "schema", "kind", "status", "sourceSha256Before", "sourceSha256After",
                "preFrame", "postFrame", "target", "state", "steps", "delivery",
            }
            and evidence.get("status") == "observed"
            and set(state) == {"before", "after"}
            and len(settled_steps) == 1
            and set(settled_steps[0]) == {
                "kind", "elapsedMs", "timerRan", "microtaskCheckpoint",
                "stateBefore", "stateAfter", "fixtureStateVerified",
            }
            and settled_steps[0].get("kind") == "host-time-advance"
            and settled_steps[0].get("elapsedMs") == 0
            and settled_steps[0].get("timerRan") is False
            and settled_steps[0].get("microtaskCheckpoint") == "runtime-advance-timers"
            and settled_steps[0].get("fixtureStateVerified") is True
            and expected_state is not None and report_state is not None
            and _same_json(state["before"], state["after"])
            and _same_json(state["before"], settled_steps[0]["stateBefore"])
            and _same_json(state["after"], settled_steps[0]["stateAfter"]),
            "settled timer operation lacks a verified load-settled state",
        )
        require(
            all(_same_json(value, expected_state) for value in (
                state["before"], state["after"],
                settled_steps[0]["stateBefore"], settled_steps[0]["stateAfter"],
                report_state,
            )),
            "settled timer operation differs from its fixture state",
        )
        return []
    require(len(steps) == 1 and set(steps[0]) == {
                "kind", "elapsedMs", "timerRan", "microtaskCheckpoint"
            } and steps[0].get("kind") == "host-time-advance"
            and steps[0].get("timerRan") is True
            and steps[0].get("microtaskCheckpoint") == "runtime-advance-timers",
            "timer operation has no observed timer dispatch")
    elapsed = _numeric(steps[0].get("elapsedMs"), "timer elapsed milliseconds")
    require(math.isfinite(elapsed) and 0 <= elapsed <= 60_000,
            "timer operation elapsed time is outside the supported range")
    return [{"kind": "advance_time", "elapsed_ms": elapsed}]
