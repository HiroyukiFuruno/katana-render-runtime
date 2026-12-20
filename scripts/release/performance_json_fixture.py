from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import cast
from performance_gate_fixture import JsonObject
from performance_gate_fixture import gate


def json_object(value: object) -> JsonObject:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise TypeError("fixture value must be a JSON object")
    return cast(JsonObject, value)


def json_array(value: object) -> list[object]:
    if not isinstance(value, list):
        raise TypeError("fixture value must be a JSON array")
    return cast(list[object], value)


def json_text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("fixture value must be text")
    return value


def json_path_name(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError("fixture path must be text")
    return Path(value).name


def json_object_at(value: object, *path: str | int) -> JsonObject:
    current = value
    for part in path:
        if isinstance(current, dict) and isinstance(part, str):
            current = current[part]
        elif isinstance(current, list) and isinstance(part, int):
            current = current[part]
        else:
            raise TypeError("fixture JSON path does not identify an object")
    return json_object(current)


def actual_catalog_operation_kinds() -> dict[str, str]:
    repository = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory() as temporary:
        plan_path = Path(temporary) / "catalog-plan.json"
        subprocess.run(
            ["bun", "scripts/html/fidelity-acceptance-cli.ts",
             "catalog-stage90-plan", str(plan_path)],
            cwd=repository, check=True, capture_output=True, text=True,
        )
        plan = json_object(json.loads(plan_path.read_text()))
    conditions = json_array(plan.get("conditions"))
    return {
        json_text(condition.get("conditionId")): json_text(condition.get("operationKind"))
        for condition in map(json_object, conditions)
    }


def json_array_at(value: object, *path: str | int) -> list[object]:
    current = value
    for part in path:
        if isinstance(current, dict) and isinstance(part, str):
            current = current[part]
        elif isinstance(current, list) and isinstance(part, int):
            current = current[part]
        else:
            raise TypeError("fixture JSON path does not identify an array")
    return json_array(current)


def modify_measurement(report: JsonObject, phase: str, metric: str, value: int) -> None:
    for sample in json_array_at(report, "samples"):
        measured = json_object_at(sample, "phases", phase)
        if phase in ("post_operation", "same_session_resize"):
            measured = json_object_at(measured, "measurement")
        measured[metric] = value


def add_cold_open_tail(report: JsonObject) -> None:
    samples = json_array_at(report, "samples")
    for sample in samples[-2:]:
        json_object_at(sample, "phases", "cold_open")["elapsed_ms"] = 1000


def remove_full_y_phase(report: JsonObject) -> None:
    json_object_at(report, "samples", 0, "phases").pop("full_y")


def violate_quiet_load(manifest: JsonObject) -> None:
    json_object_at(manifest, "order", 0)["load_ratio_after"] = 0.3
    workers = json_array_at(manifest, "order", 0, "workerLoads")
    json_object(workers[-1])["after"] = 0.3


def _set_policy_test_field(value: JsonObject, field: str, replacement: object) -> None:
    policy = gate._object(value["policy"], "measurement policy")
    tests = gate._object(policy["tests"], "paired tests")
    cold_open = gate._object(tests["cold_open"], "cold-open tests")
    elapsed = gate._object(cold_open["elapsed_ms"], "cold-open elapsed test")
    elapsed[field] = replacement
