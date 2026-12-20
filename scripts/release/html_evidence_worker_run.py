from __future__ import annotations

from typing import cast
from html_evidence_baseline import _validate_worker_lifecycle_identity, _validated_noncomparable_attempt_lifecycle
from html_evidence_bundle import Bundle
from html_evidence_types import JsonObject
from html_evidence_values import _array, _integer, _object, _objects, _text, digest, require
from html_evidence_worker_identity import _v3_json_digest, _v3_process_stamp, validate_worker_runtime_environment


def validate_v3_worker_runtime_execution(
    expected: JsonObject, context: JsonObject, role: str, attempt: JsonObject,
    lifecycle: JsonObject, *, expected_environment_sha: str | None = None,
) -> str:
    """Authenticate one worker execution; caller validates lifecycle role and argv."""
    require(role in {"baseline", "candidate"}, "v3 worker role differs")
    workers = _object(context.get("systemWorkers"), "v3 system workers")
    environment = _object(context.get("workerEnvironment"), "v3 worker environment")
    base_names = _array(environment.get("nonMetadataKeyNames"), "v3 base environment keys")
    require(all(isinstance(name, str) and name for name in base_names)
            and base_names == sorted(set(cast(list[str], base_names)))
            and environment.get("nonMetadataKeyNamesSha256") == _v3_json_digest(base_names),
            "v3 base environment keys differ")
    base_sha = environment.get("nonMetadataEnvironmentSha256")
    digest(base_sha)
    metadata_keys = sorted(("KRR_PERF_RUSTC", "KRR_PERF_CARGO", "KRR_PERF_ENVIRONMENT_SHA256",
                            "KRR_PERF_LOCK_PATH", "KRR_PERF_SOURCE_SNAPSHOT_PATH"))
    require(not set(cast(list[str], base_names)).intersection(metadata_keys),
            "v3 base metadata keys overlap")
    metadata = _object(environment.get("metadata"), "v3 metadata roles")
    provenance = _object(expected.get("provenance"), "v3 provenance")
    before_ref = _object(_object(expected.get("endpointRefs"), "v3 endpoints").get("before"),
                         "v3 before endpoint")
    values = {"KRR_PERF_RUSTC": provenance.get("rustc"),
              "KRR_PERF_CARGO": provenance.get("cargo"),
              "KRR_PERF_ENVIRONMENT_SHA256": before_ref.get("sha256"),
              "KRR_PERF_LOCK_PATH": metadata.get("KRR_PERF_LOCK_PATH"),
              "KRR_PERF_SOURCE_SNAPSHOT_PATH": metadata.get("KRR_PERF_SOURCE_SNAPSHOT_PATH")}
    require(all(isinstance(value, str) and bool(value) for value in values.values()),
            "v3 metadata values differ")
    observed = _object(workers.get(role), "v3 worker boundary observation")
    pin = _object(observed.get("worker"), "v3 worker pin")
    stamp = _array(observed.get("stamp"), "v3 worker stamp")
    require(attempt.get("workerStarted") is True
            and attempt.get("binarySha256Before") == pin.get("sha256")
            and attempt.get("binarySha256After") == pin.get("sha256"),
            "v3 worker attempt binary differs")
    execution = _object(attempt.get("runtimeExecution"), "v3 worker runtime execution")
    require(execution == lifecycle.get("runtimeExecution")
            and set(execution) == {"schema", "binaryIdentityBefore", "binaryIdentityAfter",
                                   "actualEnvironmentSha256", "keyNames", "keyNamesSha256",
                                   "nonMetadataEnvironmentSha256", "metadataKeys", "metadataValuesSha256"}
            and execution.get("schema") == "krr-html-worker-runtime-execution-v1",
            "v3 worker runtime execution differs")
    _v3_process_stamp(execution.get("binaryIdentityBefore"), pin, stamp)
    _v3_process_stamp(execution.get("binaryIdentityAfter"), pin, stamp)
    return validate_worker_runtime_environment(
        execution, non_metadata_environment_sha=_text(base_sha, "v3 base environment SHA"),
        metadata_values=values, non_metadata_key_names=cast(list[str], base_names),
        expected_environment_sha=expected_environment_sha,
    )


def _v3_worker_runtime_execution(bundle: Bundle, expected: JsonObject, manifest: JsonObject,
                                 context: JsonObject) -> None:
    seen: set[str] = set()
    actual_environment_sha: str | None = None
    for order in _objects(manifest.get("order"), "v3 pair order"):
        role = _text(order.get("arm"), "v3 worker role")
        require(role in {"baseline", "candidate"}, "v3 worker role differs")
        attempts = _objects(order.get("workerAttempts"), "v3 worker attempts")
        if not attempts:
            require(manifest.get("measurement_status") == "nonComparable" and order.get("status") == "missing",
                    "v3 worker execution evidence is missing")
            continue
        seen.add(role)
        for attempt in attempts:
            lifecycle = _validated_noncomparable_attempt_lifecycle(bundle, attempt)
            exit_code = _integer(attempt.get("actualExit"), "v3 worker exit")
            sample = _integer(attempt.get("sample"), "v3 worker sample")
            _validate_worker_lifecycle_identity(expected, order, lifecycle, sample=sample, exit_code=exit_code)
            actual_environment_sha = validate_v3_worker_runtime_execution(
                expected, context, role, attempt, lifecycle,
                expected_environment_sha=actual_environment_sha,
            )
    require(seen == {"baseline", "candidate"}, "v3 worker role execution evidence missing")
