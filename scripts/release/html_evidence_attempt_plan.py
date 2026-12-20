from __future__ import annotations

from pathlib import Path
from html_evidence_bundle import Bundle
from html_evidence_fixture_state import _fixture_expected_state
from html_evidence_operations import catalog_operation_stream
from html_evidence_types import JsonObject, SourceContract
from html_evidence_values import _integer, _object, _objects, _text, digest, require


def attempt_plan(
    bundle: Bundle,
    root: Path,
    expected: JsonObject,
    manifest: JsonObject,
    catalog_expected: object,
    recorded_root: Path,
    is_v3: bool,
    source: SourceContract,
    viewport: JsonObject,
) -> tuple[JsonObject, JsonObject, JsonObject | None, list[JsonObject]]:
    plan = bundle.json(expected["operationPlanRef"])
    dom = bundle.json(expected["domStateRef"])
    operation_ref = _object(expected["operationPlanRef"], "operation reference")
    dom_ref = _object(expected["domStateRef"], "DOM reference")
    link_capture_refs: list[JsonObject] = []
    require(operation_ref["sha256"] == expected["operation_plan_sha256"], "operation plan pin differs")
    if catalog_expected is None:
        require(dom_ref["sha256"] == expected["expected_dom_state_sha256"], "DOM pin differs")
        require(plan["fixture_sha256"] == expected["fixture_sha256"] and plan["operation"] == expected["operation"] and plan["expected_dom_state_sha256"] == expected["expected_dom_state_sha256"] and plan["expected_dom_state_path"] == dom_ref["path"], "operation plan differs")
        require(source["source"]["tests/fixtures/html/interaction-fidelity.html"][0] == expected["fixture_sha256"], "performance fixture is not committed source")
        require(dom["inputSha256"] == expected["fixture_sha256"] and _object(dom["states"], "DOM states")["js"] == {"expanded": True, "result": "opened"}, "actual interaction DOM evidence absent")
    else:
        catalog = _object(catalog_expected, "catalog condition")
        evidence_ref = _object(expected.get("operationEvidenceRef"), "operation evidence reference")
        require(dom_ref == evidence_ref and plan.get("profile") == "catalog-plan84"
                and plan.get("conditionId") == catalog["condition_id"]
                and plan.get("caseId") == catalog["case_id"]
                and plan.get("state") == catalog["state"]
                and plan.get("operationKind") == catalog["operation_kind"]
                and plan.get("fixtureSha256") == expected["fixture_sha256"]
                and plan.get("operationEvidenceSha256") == evidence_ref["sha256"],
                "catalog operation plan/evidence binding differs")
        fixture_relative = Path(_text(catalog["fixture_path"], "catalog fixture path")).relative_to(recorded_root).as_posix()
        require(source["source"].get(fixture_relative, (None,))[0] == expected["fixture_sha256"],
                "catalog fixture is not committed source")
        require(dom.get("status") == "observed" and dom.get("conditionId") == catalog["condition_id"]
                and dom.get("caseId") == catalog["case_id"] and dom.get("boundaryState") == catalog["state"]
                and dom.get("operationKind") == catalog["operation_kind"]
                and dom.get("htmlSha256") == expected["fixture_sha256"],
                "catalog operation evidence is not observed or is mismatched")
        raw_viewport = _object(dom.get("viewport"), "raw catalog viewport")
        evidence_path = _text(evidence_ref["path"], "operation evidence path")
        evidence_sha = _text(evidence_ref["sha256"], "operation evidence SHA")
        operation_evidence = _object(dom.get("operationEvidence"), "raw operation evidence")
        require(raw_viewport == viewport
                and dom.get("binarySha256") == plan.get("evidenceBinarySha256")
                and manifest.get("binarySha256") == plan.get("evidenceBinarySha256")
                and plan.get("operationEvidencePath") == evidence_path
                and plan.get("operationEvidenceSha256") == evidence_sha
                and operation_evidence.get("schema") == "krr-html84-operation-evidence-v1"
                and operation_evidence.get("kind") == catalog.get("operation_kind")
                and operation_evidence.get("sourceSha256Before") == expected["fixture_sha256"]
                and operation_evidence.get("sourceSha256After") == expected["fixture_sha256"]
                and plan.get("operationStream") == catalog_operation_stream(
                    _text(catalog["operation_kind"], "catalog operation kind"), operation_evidence,
                    ((_fixture_expected_state(bundle.file({"path": catalog["fixture_path"],
                                                           "sha256": expected["fixture_sha256"]}))
                      if is_v3 else _fixture_expected_state(root / fixture_relative))
                     if catalog.get("operation_kind") in {
                         "script-await-timer-microtask", "script-await-mutation-delivery",
                         "script-real-events", "script-await-resource-font",
                     } else None),
                    dom.get("state"),
                ),
                "catalog raw report, binary, or replayable operation stream differs")
        capture_path = _text(dom.get("capturePath"), "raw report capture path")
        capture_sha = _text(dom.get("captureSha256"), "raw report capture SHA")
        digest(capture_sha)
        capture_ref: JsonObject = {"path": capture_path, "sha256": capture_sha}
        bundle.file(capture_ref)
        if catalog.get("operation_kind") == "navigation-all-pointer-clicks":
            links = _objects(operation_evidence.get("links"), "raw TOC links")
            for link in links:
                link_path = _text(link.get("capturePath"), "TOC capture path")
                link_sha = _text(link.get("captureSha256"), "TOC capture SHA")
                digest(link_sha)
                reference: JsonObject = {"path": link_path, "sha256": link_sha}
                bundle.file(reference)
                link_capture_refs.append(reference)
            require(len(link_capture_refs) == 3, "catalog TOC capture count differs")
        target = _object(operation_evidence.get("target"), "raw operation target")
        require(target.get("visible") is True
                and _integer(target.get("nodeId"), "raw target node") > 0
                and (catalog.get("target_selector") is None
                     or target.get("selector") == catalog.get("target_selector")),
                "catalog raw operation target differs")
    return plan, dom, capture_ref if catalog_expected is not None else None, link_capture_refs
