from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import cast
from collections.abc import Mapping
from collections.abc import Sequence
from html_evidence_bundle import Bundle
from html_evidence_epoch_projection import fixed_source_pair
from html_evidence_execution import execution_binary_refs
from html_evidence_policy import HARNESS_ROOT
from html_evidence_types import JsonObject
from html_evidence_values import _array, _object, _text, digest, require


def _v3_worker_observations(bundle: Bundle, expected: JsonObject, context: JsonObject,
                            builds: Mapping[str, JsonObject]) -> None:
    import local_macos_tool_provenance as provenance

    workers = _object(context.get("systemWorkers"), "v3 system workers")
    binaries = execution_binary_refs(bundle, expected, builds)
    require(set(workers) == set(binaries) == {"baseline", "candidate"},
            "v3 system worker roles differ")
    tool = _object(context.get("toolContext"), "v3 tool context")
    for role, pin in binaries.items():
        observed = _object(workers[role], "v3 worker observation")
        require(set(observed) == {"schema", "worker", "stamp", "platform", "environment_sha256"}
                and observed.get("schema") == "krr-html-system-only-worker-observation-v1"
                and observed.get("worker") == pin and observed.get("platform") == tool.get("platform")
                and observed.get("environment_sha256") == tool.get("environmentSha256"),
                "v3 worker observation differs")
        stamp = _array(observed.get("stamp"), "v3 worker stamp")
        require(len(stamp) == 6 and all(type(item) is int and item >= 0 for item in stamp)
                and stat.S_ISREG(cast(int, stamp[2])) and cast(int, stamp[3]) > 0,
                "v3 worker stamp differs")
        data = bundle.file(pin).read_bytes()
        parsed = provenance._native_dependencies(data)
        require(parsed is not None, "v3 worker is not supported Mach-O")
        if parsed is None:
            raise ValueError("v3 worker is not supported Mach-O")
        dependencies, rpaths = parsed
        require(not rpaths and all(dependency.startswith(("/usr/lib/", "/System/Library/"))
                                   and os.path.normpath(dependency) == dependency
                                   for dependency in dependencies),
                "v3 worker has non-system dependencies or rpaths")
    worker_env = _object(context.get("workerEnvironment"), "v3 worker environment")
    metadata = _object(worker_env.get("metadata"), "v3 worker metadata")
    snapshot = _object(fixed_source_pair(expected).get("snapshot"), "v3 source snapshot")
    require(set(worker_env) == {"schema", "baseEnvironmentSha256", "metadata",
                                "nonMetadataEnvironmentSha256", "nonMetadataKeyNames",
                                "nonMetadataKeyNamesSha256"}
            and worker_env.get("schema") == "krr-html-performance-worker-environment-contract-v1"
            and worker_env.get("baseEnvironmentSha256") == tool.get("environmentSha256")
            and metadata == {"KRR_PERF_RUSTC": "toolContext.rustc",
                             "KRR_PERF_CARGO": "toolContext.cargo",
                             "KRR_PERF_ENVIRONMENT_SHA256": "before-context-sha256",
                             "KRR_PERF_LOCK_PATH": str(Path(_text(
                                 _object(context["liveCheckout"], "live checkout")["root"],
                                 "live root")) / HARNESS_ROOT / "Cargo.lock"),
                             "KRR_PERF_SOURCE_SNAPSHOT_PATH": snapshot.get("path")},
            "v3 worker environment contract differs")


def _v3_json_digest(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf8")).hexdigest()


def _v3_process_stamp(value: object, worker: JsonObject, stamp: list[object]) -> None:
    identity = _object(value, "v3 worker binary identity")
    require(set(identity) == {"path", "sha256", "size", "device", "inode", "mode", "mtimeNs", "ctimeNs"}
            and identity.get("path") == worker.get("path")
            and identity.get("sha256") == worker.get("sha256"), "v3 worker binary identity differs")
    fields: list[int] = []
    for key in ("device", "inode", "mode", "size", "mtimeNs", "ctimeNs"):
        value = identity.get(key)
        if key in {"mtimeNs", "ctimeNs"} and isinstance(value, str):
            require(re.fullmatch(r"0|[1-9][0-9]*", value) is not None,
                    "v3 worker identity timestamp differs")
            value = int(value)
        require(type(value) is int and value >= 0, "v3 worker identity number differs")
        fields.append(cast(int, value))
    require(fields == stamp, "v3 worker execution stamp differs from observed boundary")


def validate_worker_runtime_environment(
    execution: JsonObject, *, non_metadata_environment_sha: str,
    metadata_values: Mapping[str, object], non_metadata_key_names: Sequence[str] | None = None,
    expected_environment_sha: str | None = None,
) -> str:
    """Check one execution against independently authenticated environment inputs."""
    metadata_keys = sorted(("KRR_PERF_RUSTC", "KRR_PERF_CARGO", "KRR_PERF_ENVIRONMENT_SHA256",
                            "KRR_PERF_LOCK_PATH", "KRR_PERF_SOURCE_SNAPSHOT_PATH"))
    require(set(metadata_values) == set(metadata_keys)
            and all(isinstance(value, str) and bool(value) for value in metadata_values.values()),
            "v3 metadata values differ")
    digest(non_metadata_environment_sha)
    names = _array(execution.get("keyNames"), "v3 worker environment keys")
    require(all(isinstance(name, str) and bool(name) for name in names)
            and names == sorted(set(cast(list[str], names)))
            and set(metadata_keys) <= set(cast(list[str], names)),
            "v3 worker process environment differs")
    base_names = [name for name in cast(list[str], names) if name not in metadata_keys]
    require(non_metadata_key_names is None or base_names == list(non_metadata_key_names),
            "v3 worker process environment differs")
    actual_environment_sha = _text(execution.get("actualEnvironmentSha256"), "v3 worker environment SHA")
    digest(actual_environment_sha)
    require(expected_environment_sha is None or actual_environment_sha == expected_environment_sha,
            "v3 actual worker environment changed")
    require(execution.get("keyNamesSha256") == _v3_json_digest(names)
            and execution.get("nonMetadataEnvironmentSha256") == non_metadata_environment_sha
            and execution.get("metadataKeys") == metadata_keys
            and execution.get("metadataValuesSha256") == _v3_json_digest(dict(metadata_values)),
            "v3 worker process environment differs")
    return actual_environment_sha
