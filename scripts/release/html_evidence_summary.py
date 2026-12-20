from __future__ import annotations

from html_evidence_bundle import Bundle
from html_evidence_types import JsonObject, SourceContract
from html_evidence_values import _objects, require


def _validate_noncomparable_raw_streams(
    bundle: Bundle, lifecycle: JsonObject, fragment: str,
) -> None:
    raw = _objects(lifecycle.get("raw"), "worker lifecycle raw streams")
    require(len(raw) == 2, "known baseline worker raw stream count differs")
    stream_data: dict[str, bytes] = {}
    for item in raw:
        pin = {"path": item.get("path"), "sha256": item.get("sha256")}
        path = bundle.file(pin)
        if path.name == "stdout.raw":
            stream_data["stdout"] = path.read_bytes()
        elif path.name == "stderr.raw":
            stream_data["stderr"] = path.read_bytes()
    expected_error = (
        f'Error: RuntimeFailure {{ error: "navigation is not allowed: {fragment}" }}'
    ).encode()
    require(set(stream_data) == {"stdout", "stderr"}
            and stream_data["stderr"].splitlines() == [expected_error],
            "known baseline fragment refusal diagnostic differs")


def _validated_attempt_summary(
    expected: JsonObject, source: SourceContract, comparison_status: str,
    candidate_samples: int | None = None,
    sample_records: int | None = None,
    phase_records: int | None = None,
) -> JsonObject:
    summary: JsonObject = {
        "viewport": expected["viewport"], "source": source,
        "fixture": expected["fixture_sha256"], "operation": expected["operation"],
        "plan": expected["operation_plan_sha256"],
        "dom": expected["expected_dom_state_sha256"],
        "provenance": expected["provenance"], "arms": expected["arms"],
        "comparisonStatus": comparison_status,
    }
    if candidate_samples is not None:
        summary["candidateSamples"] = candidate_samples
    if sample_records is not None:
        summary["sampleRecords"] = sample_records
    if phase_records is not None:
        summary["phaseRecords"] = phase_records
    catalog_keys = (
        "catalogCondition", "catalogManifestRef", "catalogPlanRef",
        "operationEvidenceRef", "catalogCaptureValidationRef",
        "catalogBinaryProofRef", "catalogBuildReportRef", "catalogCaptureBinaryRef",
        "catalogCurrentBuildReportRef", "chromeCaptureRef", "chromeReceiptRef",
        "fontIdentityRequestRef", "fontIdentityResponseRef", "fontIdentityProbeBinary",
    )
    for key in catalog_keys:
        if key in expected:
            summary[key] = expected[key]
    return summary
