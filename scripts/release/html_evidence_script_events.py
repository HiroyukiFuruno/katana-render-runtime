from __future__ import annotations

from html_evidence_fixture_state import _same_json
from html_evidence_pointer import _catalog_pointer_stream
from html_evidence_types import JsonObject
from html_evidence_values import _integer, _object, _objects, _text, require


def script_events(evidence: JsonObject, steps: list[JsonObject], expected_state: object | None, report_state: object | None) -> list[JsonObject]:
    require(evidence.get("delivery") == "session-load"
            and set(evidence) == {
                "schema", "kind", "status", "sourceSha256Before", "sourceSha256After",
                "preFrame", "postFrame", "target", "state", "steps", "delivery", "events",
            }
            and evidence.get("status") == "observed"
            and evidence.get("sourceSha256Before") == evidence.get("sourceSha256After"),
            "script event operation does not prove one fresh fixture load")
    require(len(steps) == 9
            and [step.get("kind") for step in steps] == [
                "move", "down", "up", "text", "key_down", "key_up", "move", "down", "up",
            ], "script event operation steps differ from the actual dispatch order")
    events = _objects(evidence.get("events"), "script event")
    event_types = ["focus", "input", "keydown", "keyup", "click", "submit"]
    require(len(events) == len(event_types)
            and [event.get("type") for event in events] == event_types,
            "script event evidence omits or reorders a dispatched event")
    script_first_pointer = _catalog_pointer_stream(steps[:3])
    script_last_pointer = _catalog_pointer_stream(steps[6:])
    field_id = _integer(steps[0].get("targetNodeId"), "script event field node")
    text_step, down_step, up_step = steps[3:6]
    require(set(text_step) == {"kind", "targetNodeId", "text", "stateBefore", "stateAfter"}
            and text_step.get("text") == "入力"
            and text_step.get("targetNodeId") == field_id
            and set(down_step) == {"kind", "targetNodeId", "key", "stateBefore", "stateAfter"}
            and down_step.get("targetNodeId") == field_id and down_step.get("key") == "Shift"
            and set(up_step) == {"kind", "targetNodeId", "key", "stateBefore", "stateAfter"}
            and up_step.get("targetNodeId") == field_id and up_step.get("key") == "Shift",
            "script event typed input steps differ")
    expected_fields = {
        "focus": {"type", "targetNodeId", "focused", "stateBefore", "stateAfter"},
        "input": {"type", "targetNodeId", "stateBefore", "stateAfter"},
        "keydown": {"type", "targetNodeId", "key", "stateBefore", "stateAfter"},
        "keyup": {"type", "targetNodeId", "key", "stateBefore", "stateAfter"},
        "click": {"type", "targetNodeId", "stateBefore", "stateAfter"},
        "submit": {"type", "targetNodeId", "stateBefore", "stateAfter"},
    }
    require(all(set(event) == expected_fields.get(_text(event.get("type"), "script event type"))
                and _integer(event.get("targetNodeId"), "script event target") > 0
                and "stateBefore" in event and "stateAfter" in event
                for event in events), "script event fields or observed states differ")
    require(events[0].get("focused") is True
            and events[0].get("targetNodeId") == field_id
            and events[1].get("targetNodeId") == field_id
            and events[2].get("targetNodeId") == field_id
            and events[3].get("targetNodeId") == field_id
            and events[2].get("key") == down_step.get("key")
            and events[3].get("key") == up_step.get("key")
            and events[4].get("targetNodeId") == _integer(steps[6].get("targetNodeId"), "submit button node")
            and _same_json(events[4].get("stateBefore"), events[5].get("stateBefore"))
            and _same_json(events[4].get("stateAfter"), events[5].get("stateAfter")),
            "script event records do not bind to the observed dispatch steps")
    for event, step in ((events[1], text_step), (events[2], down_step), (events[3], up_step)):
        require(_same_json(event.get("stateBefore"), step.get("stateBefore"))
                and _same_json(event.get("stateAfter"), step.get("stateAfter")),
                "script event state differs from its actual typed step")
    state = _object(evidence.get("state"), "script event operation state")
    require(set(state) == {"before", "after"}
            and _same_json(state["before"], events[0].get("stateBefore"))
            and _same_json(state["after"], events[5].get("stateAfter"))
            and expected_state is not None and report_state is not None
            and all(_same_json(left, right) for left, right in (
                (events[0].get("stateAfter"), events[1].get("stateBefore")),
                (events[1].get("stateBefore"), text_step.get("stateBefore")),
                (events[1].get("stateAfter"), text_step.get("stateAfter")),
                (events[1].get("stateAfter"), events[2].get("stateBefore")),
                (events[2].get("stateBefore"), down_step.get("stateBefore")),
                (events[2].get("stateAfter"), down_step.get("stateAfter")),
                (events[2].get("stateAfter"), events[3].get("stateBefore")),
                (events[3].get("stateBefore"), up_step.get("stateBefore")),
                (events[3].get("stateAfter"), up_step.get("stateAfter")),
                (events[3].get("stateAfter"), events[4].get("stateBefore")),
                (events[4].get("stateBefore"), events[5].get("stateBefore")),
                (events[4].get("stateAfter"), events[5].get("stateAfter")),
                (state["after"], report_state),
                (report_state, expected_state),
                (events[5].get("stateAfter"), expected_state),
            )),
            "script event operation state differs from its observed event trace")
    text_input: JsonObject = {"kind": "text", "text": text_step["text"]}
    key_down = {"kind": "key_down", "key": down_step["key"]}
    key_up = {"kind": "key_up", "key": up_step["key"]}
    return [*script_first_pointer, text_input, key_down, key_up, *script_last_pointer]
