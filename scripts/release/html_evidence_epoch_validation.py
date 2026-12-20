from __future__ import annotations

from pathlib import Path
from typing import cast
from collections.abc import Mapping
from html_evidence_bundle import Bundle
from html_evidence_epoch_projection import fixed_source_pair
from html_evidence_execution import execution_binary_refs
from html_evidence_live_programs import _v3_live_programs
from html_evidence_program_chain import _v3_program_source
from html_evidence_provenance import provenance_file_refs
from html_evidence_types import GitQuery, JsonObject, SourceEpochV3Validation, SourceRecords
from html_evidence_values import _object, _objects, _text, require


def _v3_epoch_validation(bundle: Bundle, root: Path, expected: JsonObject,
                         builds: Mapping[str, JsonObject], *,
                         git_query: GitQuery | None,
                         memory_policy_version: str | None = None) -> SourceEpochV3Validation:
    from html_performance_epoch_reuse import declared_from_authenticated_refs

    pair = _object(expected["sourcePair"], "v3 source pair")
    fixed_pair = fixed_source_pair(expected)
    snapshot_ref = _object(fixed_pair["snapshot"], "v3 source snapshot")
    origin_root = Path(_text(bundle.json(fixed_pair["before"]).get("root"), "fixed epoch root"))
    fixed_context = bundle.json(pair["epochContextRef"])
    fixed_fields = {"schema", "source", "inputs", "toolContext", "programSource"}
    require(set(fixed_context) in (fixed_fields, fixed_fields | {"measurementCapacityBindingRef"}),
            "fixed epoch context fields differ")
    measurement_binding = (_object(fixed_context["measurementCapacityBindingRef"],
                                   "measurement capacity binding")
                           if "measurementCapacityBindingRef" in fixed_context else None)
    endpoints = [bundle.json(pair[key]) for key in ("beforeContextRef", "endContextRef")]
    program_records = _v3_program_source(origin_root, fixed_context, endpoints, git_query=git_query,
                                         memory_policy_version=memory_policy_version)
    endpoint_records = [_v3_live_programs(origin_root, _object(endpoint.get("liveCheckout"), "live checkout"))
                        for endpoint in endpoints]
    all_records = [program_records, *endpoint_records]
    def program_refs(records: SourceRecords) -> dict[str, JsonObject]:
        return {
            path: {"path": str(origin_root / path if path in program_records
                               and item == program_records[path]
                               else origin_root / "tmp/html-performance-programs" / item[0] / path),
                   "sha256": item[0]}
            for path, item in records.items()
        }
    old_expected = {**expected, "sourcePair": fixed_pair}
    dom = bundle.json(expected["domStateRef"])
    capture: JsonObject | None = None
    links: list[JsonObject] = []
    resources: dict[str, JsonObject] = {}
    if expected.get("catalogCondition") is not None:
        capture = {"path": _text(dom.get("capturePath"), "capture path"),
                   "sha256": _text(dom.get("captureSha256"), "capture SHA")}
        evidence = _object(dom.get("operationEvidence"), "operation evidence")
        catalog = _object(expected["catalogCondition"], "catalog condition")
        if catalog.get("operation_kind") == "navigation-all-pointer-clicks":
            links = [{"path": _text(row.get("capturePath"), "link path"),
                      "sha256": _text(row.get("captureSha256"), "link SHA")}
                     for row in _objects(evidence.get("links"), "link captures")]
        for ref in provenance_file_refs(dom, file_resolver=bundle.file):
            resources[_text(ref.get("path"), "resource path")] = ref
    binaries = execution_binary_refs(bundle, expected, builds)
    pins = [_object(pair.get(key), "v3 context pin")
            for key in ("epochContextRef", "beforeContextRef", "endContextRef")]
    projections = [declared_from_authenticated_refs(bundle, origin_root, bundle.json(pin), old_expected,
                   snapshot_ref, capture, links, resources, {}, binaries, program_refs(records),
                   program_records=records, measurement_binding=measurement_binding)
                   for pin, records in zip(pins, all_records, strict=True)]
    return SourceEpochV3Validation(
        _text(pins[0].get("sha256"), "v3 context SHA"),
        _text(pins[1].get("sha256"), "v3 context SHA"),
        _text(pins[2].get("sha256"), "v3 context SHA"),
        cast(JsonObject, projections[0]), cast(JsonObject, projections[1]),
        cast(JsonObject, projections[2]),
    )
