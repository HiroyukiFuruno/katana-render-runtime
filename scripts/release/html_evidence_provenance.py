from __future__ import annotations

from pathlib import Path
from collections.abc import Callable
from html_evidence_types import JsonObject
from html_evidence_values import _object, _objects, _text, digest, require, sha256


def provenance_file_refs(report: JsonObject, *,
                         file_resolver: Callable[[JsonObject], Path] | None = None) -> list[JsonObject]:
    refs: dict[str, JsonObject] = {}
    resources = report.get("resourceProvenance")
    if isinstance(resources, dict) and "requests" in resources:
        requests = resources.get("requests")
        if not isinstance(requests, list):
            raise ValueError("resource provenance requests are unavailable")
        for request in requests:
            item = _object(request, "resource provenance request")
            _add_provenance_ref(refs, _text(item.get("bodyPath"), "resource body path"),
                                _provenance_sha(item.get("bytesSha256"), "resource body SHA"), file_resolver)
    fonts = report.get("fontProvenance")
    if not isinstance(fonts, list):
        raise ValueError("font provenance is unavailable")
    for font in fonts:
        item = _object(font, "font provenance")
        require(item.get("fileBytesVerified") is True, "font physical provenance is unavailable")
        _add_provenance_ref(refs, _text(item.get("filePath"), "font file path"),
                            _provenance_sha(item.get("fileSha256"), "font file SHA"), file_resolver)
    return list(refs.values())


def _provenance_sha(value: object, label: str) -> str:
    digest(value)
    return _text(value, label)


def _add_provenance_ref(refs: dict[str, JsonObject], path: str, checksum: str,
                        file_resolver: Callable[[JsonObject], Path] | None = None) -> None:
    pin: JsonObject = {"path": path, "sha256": checksum}
    file_path = Path(path) if file_resolver is None else file_resolver(pin)
    require(file_path.is_file() and not file_path.is_symlink() and sha256(file_path) == checksum,
            "provenance input file differs")
    previous = refs.get(path)
    require(previous is None or previous["sha256"] == checksum,
            "provenance path has conflicting hashes")
    refs[path] = {"path": path, "sha256": checksum}


def _required_context_input_refs(
    expected: JsonObject, snapshot: JsonObject, capture: JsonObject | None,
    links: list[JsonObject], provenance: list[JsonObject], execution_inputs: list[JsonObject],
) -> list[JsonObject]:
    refs = [_object(expected["operationPlanRef"], "operation reference"),
            _object(expected["domStateRef"], "DOM reference"), snapshot, *execution_inputs]
    if capture is not None:
        for key in ("operationEvidenceRef", "catalogManifestRef", "catalogPlanRef",
                    "catalogCaptureValidationRef", "catalogBinaryProofRef", "catalogBuildReportRef",
                    "catalogCaptureBinaryRef", "catalogCurrentBuildReportRef", "chromeCaptureRef",
                    "chromeReceiptRef", "fontIdentityRequestRef", "fontIdentityResponseRef",
                    "fontIdentityProbeBinary"):
            refs.append(_object(expected[key], key))
        refs.extend([capture, *links, *provenance])
    return refs


def validate_context_input_refs(
    before_context: JsonObject, expected: JsonObject, snapshot: JsonObject,
    capture: JsonObject | None, links: list[JsonObject], provenance: list[JsonObject],
    execution_inputs: list[JsonObject],
) -> dict[str, JsonObject]:
    context_rows = _objects(before_context["inputs"], "context inputs")
    context_inputs = {_text(row["path"], "context input path"): row for row in context_rows}
    require(len(context_inputs) == len(context_rows), "duplicate context input")
    refs = _required_context_input_refs(expected, snapshot, capture, links, provenance,
                                        execution_inputs)
    for ref in refs:
        path = _text(ref["path"], "input reference path")
        require(path in context_inputs, "measurement input context is missing")
        item = context_inputs[path]
        require(item["exists"] is True and item["sha256"] == ref["sha256"],
                "measurement input context differs")
    return context_inputs
