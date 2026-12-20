from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from collections.abc import Mapping
from html_evidence_binary import CatalogBinaryRefs
from html_evidence_bundle import Bundle
from html_evidence_guard import _cargo_capacity_guard
from html_evidence_types import JsonObject
from html_evidence_values import _object, _text, digest, require, unique_object


def validate_catalog_binary_closure(
    root: Path, bundle: Bundle, manifest_ref: JsonObject, refs: CatalogBinaryRefs,
) -> JsonObject:
    closure = [manifest_ref, refs.proof_ref, refs.build_report_ref,
               refs.binary_ref, refs.current_build_report_ref]
    transported: dict[str, JsonObject] = {}
    for value in closure:
        pin = _object(value, "catalog binary closure file reference")
        logical_path = _text(pin.get("path"), "catalog binary logical path")
        checksum = _text(pin.get("sha256"), "catalog binary logical SHA")
        digest(checksum)
        payload = bundle.file(pin)
        require(payload.is_file() and payload.resolve() == payload and not payload.is_symlink(),
                "catalog binary closure payload is not a canonical regular file")
        row: JsonObject = {"path": logical_path, "sha256": checksum, "payloadPath": str(payload)}
        prior = transported.get(logical_path)
        require(prior is None or prior == row,
                "catalog binary closure logical path has conflicting payloads")
        transported[logical_path] = row
    require(4 <= len(transported) <= 5,
            "catalog binary closure must contain four or five unique files")
    request: JsonObject = {
        "schema": "krr-html84-binary-closure-request-v1",
        "manifest": {"path": manifest_ref["path"], "sha256": manifest_ref["sha256"]},
        "files": list(transported.values()),
    }
    encoded_request = json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
    request_sha = hashlib.sha256(encoded_request).hexdigest()
    with tempfile.TemporaryDirectory(prefix="krr-html-binary-closure-") as directory:
        request_path = Path(directory).resolve(strict=True) / "request.json"
        with request_path.open("xb") as stream:
            stream.write(encoded_request)
        argv = ["bun", "run", "scripts/html/fidelity-acceptance-cli.ts",
                "catalog-stage90-validate-binary-closure", str(request_path)]
        completed = subprocess.run(argv, cwd=root, check=False, capture_output=True)
    require(completed.returncode == 0,
            "strict TypeScript catalog binary closure validation failed")
    result = _object(json.loads(completed.stdout, object_pairs_hook=unique_object),
                     "strict TypeScript catalog binary closure result")
    require(set(result) == {"schema", "requestSha256", "manifest"}
            and result.get("schema") == "krr-html84-binary-closure-result-v1"
            and result.get("requestSha256") == request_sha
            and result.get("manifest") == request["manifest"],
            "strict TypeScript catalog binary closure binding differs")
    return result


def _canonical_build_file(value: object, label: str) -> Path:
    path = Path(_text(value, label))
    require(path.is_absolute() and path.resolve() == path and not path.is_symlink()
            and path.is_file(), label + " must be a canonical regular file")
    return path


def _canonical_build_path(value: object, label: str) -> Path:
    path = Path(_text(value, label))
    require(path.is_absolute() and str(path) == value, label + " must be a canonical absolute path")
    return path


def _validate_build_environment(proof: JsonObject, root: Path, harness: Path, cargo: Path,
                                environment: Mapping[str, str]) -> list[Path]:
    recorded_sha = _text(proof.get("buildEnvironmentSha256"), "build environment SHA")
    digest(recorded_sha)
    capacity = _cargo_capacity_guard()
    capacity.validate_build_selection(harness, environment)
    capacity.validate_build_executable(root, [str(cargo), "build"], environment)
    return capacity.cargo_configuration_paths(harness, environment)
