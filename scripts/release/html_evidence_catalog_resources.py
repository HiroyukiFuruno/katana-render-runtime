from __future__ import annotations

import json
from pathlib import Path
from html_evidence_acceptance import _require_html84_acceptance
from html_evidence_binary import validate_catalog_binary_proof
from html_evidence_bundle import Bundle
from html_evidence_closure import validate_catalog_binary_closure
from html_evidence_types import JsonObject
from html_evidence_values import _integer, _object, _text, require


def catalog_resources(
    values: list[JsonObject],
    bundle: Bundle,
    root: Path,
    diagnostic_catalog: bool,
) -> tuple[JsonObject, JsonObject, JsonObject, JsonObject]:
    manifest_refs = {json.dumps(value["catalogManifestRef"], sort_keys=True) for value in values}
    plan_refs = {json.dumps(value["catalogPlanRef"], sort_keys=True) for value in values}
    validation_refs = {json.dumps(value["catalogCaptureValidationRef"], sort_keys=True) for value in values}
    font_request_refs = {json.dumps(value["fontIdentityRequestRef"], sort_keys=True) for value in values}
    font_response_refs = {json.dumps(value["fontIdentityResponseRef"], sort_keys=True) for value in values}
    font_probe_binaries = {json.dumps(value["fontIdentityProbeBinary"], sort_keys=True) for value in values}
    binary_proof_refs = {json.dumps(value["catalogBinaryProofRef"], sort_keys=True) for value in values}
    build_report_refs = {json.dumps(value["catalogBuildReportRef"], sort_keys=True) for value in values}
    capture_binary_refs = {json.dumps(value["catalogCaptureBinaryRef"], sort_keys=True) for value in values}
    current_build_refs = {json.dumps(value["catalogCurrentBuildReportRef"], sort_keys=True) for value in values}
    require(len(manifest_refs) == len(plan_refs) == len(validation_refs) ==
            len(font_request_refs) == len(font_response_refs) == len(font_probe_binaries) ==
            len(binary_proof_refs) == len(build_report_refs) == len(capture_binary_refs) ==
            len(current_build_refs) == 1,
            "catalog attempts do not share manifest, build proof and Chrome validation")
    catalog_manifest_ref = _object(values[0]["catalogManifestRef"], "catalog manifest reference")
    catalog_plan_ref = _object(values[0]["catalogPlanRef"], "catalog plan reference")
    validation_ref = _object(values[0]["catalogCaptureValidationRef"], "Chrome validation reference")
    manifest = bundle.json(catalog_manifest_ref)
    binary_refs = validate_catalog_binary_proof(manifest, bundle.file)
    require(binary_refs.proof_ref == values[0]["catalogBinaryProofRef"]
            and binary_refs.build_report_ref == values[0]["catalogBuildReportRef"]
            and binary_refs.binary_ref == values[0]["catalogCaptureBinaryRef"]
            and binary_refs.current_build_report_ref == values[0]["catalogCurrentBuildReportRef"],
            "transported catalog binary proof refs differ from manifest")
    validate_catalog_binary_closure(root, bundle, catalog_manifest_ref, binary_refs)
    catalog_plan = bundle.json(catalog_plan_ref)
    validation = bundle.json(validation_ref)
    request_ref = _object(values[0]["fontIdentityRequestRef"], "font identity request reference")
    response_ref = _object(values[0]["fontIdentityResponseRef"], "font identity response reference")
    probe_binary = _object(values[0]["fontIdentityProbeBinary"], "font identity probe binary")
    manifest_probe = _object(manifest.get("fontIdentityProbe"), "manifest font identity probe")
    validation_probe = _object(validation.get("fontIdentityProbe"), "validated font identity probe")
    for key, reference in (("request", request_ref), ("response", response_ref)):
        declared = _object(manifest_probe.get(key), "manifest font probe file pin")
        validated = _object(validation_probe.get(key), "validated font probe file pin")
        transported = bundle.file(reference)
        require(declared.get("path") == reference.get("path")
                and declared.get("sha256") == reference.get("sha256")
                and declared.get("sizeBytes") == reference.get("size")
                and validated == reference
                and transported.stat().st_size == _integer(reference.get("size"), "font probe file size"),
                f"font identity {key} transport pin differs")
    require(_object(manifest_probe.get("binary"), "manifest font probe binary") == probe_binary
            and _object(validation_probe.get("binary"), "validated font probe binary") == probe_binary,
            "font identity probe binary pin differs")
    require(validation_probe.get("inventoryMethod") == manifest_probe.get("inventoryMethod")
            and validation_probe.get("inventoryLimit") == manifest_probe.get("inventoryLimit")
            and bool(_text(validation_probe.get("inventoryMethod"), "font inventory method"))
            and bool(_text(validation_probe.get("inventoryLimit"), "font inventory limit")),
            "font identity inventory method/limit differs")
    require(validation.get("schema") == "krr-html84-independent-stage90-validation-v1"
            and validation.get("threshold") == 90
            and validation.get("measurement") == "not-performed"
            and validation.get("manifestPath") == catalog_manifest_ref["path"]
            and validation.get("manifestSha256") == catalog_manifest_ref["sha256"]
            and validation.get("planPath") == catalog_plan_ref["path"]
            and validation.get("planSha256") == catalog_plan_ref["sha256"],
            "transported strict Chrome validation does not bind this catalog manifest/plan")
    _require_html84_acceptance(validation, diagnostic=diagnostic_catalog)
    return manifest, validation, catalog_plan, catalog_plan_ref
