from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
import html_performance_reference as reference_domain
from html_evidence_artifacts import _guard_python_from_proof, _recorded_capacity_state, cargo_build_artifacts
from html_evidence_build_plan import expected_build, selected_historical_lock
from html_evidence_closure import _canonical_build_path, _validate_build_environment
from html_evidence_current_source import _source_for_validation
from html_evidence_git import records_map
from html_evidence_guard import validate_guarded_build_argv
from html_evidence_policy import HARNESS_ROOT, LOCK_SHA
from html_evidence_records import _historical_reference_source
from html_evidence_rust import resolve_rust_tool, validate_rust_tool_pin
from html_evidence_types import FileReader, GitQuery, JsonObject
from html_evidence_values import _array, _integer, _object, _objects, _text, digest, read_json, require, sha256, unique_object


def _validate_build_proof(bundle: FileReader, root: Path, reference: object, arm: str, *,
                           git_query: GitQuery | None = None,
                           reuse_context: object = None,
                           controller_reuse_context: object = None,
                           historical_reference: object = None,
                           fresh_source_root: Path | None = None) -> JsonObject:
    proof_path = bundle.file(reference)
    proof = read_json(proof_path)
    require(proof.get("schema") == "krr-html-performance-build-artifact-v3", "unsupported build artifact schema")
    require(proof.get("arm") == arm and proof.get("buildExit") == 0, "build artifact arm/exit differs")
    require(fresh_source_root is None or historical_reference is not None,
            "fresh historical build requires a selected reference")
    source_root = root if fresh_source_root is None else fresh_source_root
    harness = source_root / HARNESS_ROOT.rstrip("/")
    require(sha256(root / HARNESS_ROOT / "Cargo.lock") == LOCK_SHA,
            "build artifact lock differs")
    historical_lock: tuple[bytes, str] | None = None
    if historical_reference is not None:
        if not isinstance(historical_reference, reference_domain.ActiveReference):
            raise ValueError("unapproved historical reference")
        historical_lock = selected_historical_lock(root, historical_reference, git_query=git_query)
        lock_sha = historical_lock[1]
        require(proof.get("lockSha256") == lock_sha
                and (fresh_source_root is None or sha256(harness / "Cargo.lock") == lock_sha),
                "build artifact lock differs")
    else:
        require(proof.get("lockSha256") == LOCK_SHA and sha256(harness / "Cargo.lock") == LOCK_SHA,
                "build artifact lock differs")
    source_before_ref = _object(proof["sourceBeforeRef"], "build source-before reference")
    source_before = bundle.json(source_before_ref)
    if fresh_source_root is not None:
        from html_performance_source_materialization import verify_selected_source_proof
        if not isinstance(historical_reference, reference_domain.ActiveReference):
            raise ValueError("fresh historical reference is invalid")
        require(proof.get("referenceRole") == "fresh-history-source"
                and source_before.get("root") == str(fresh_source_root),
                "fresh historical build identity differs")
        controller_ref = _object(proof.get("controllerSourceBeforeRef"), "controller source reference")
        controller_pin = {"path": _text(controller_ref.get("path"), "controller source path"),
                          "sha256": _text(controller_ref.get("sha256"), "controller source SHA")}
        bundle.file(controller_ref)
        _source_for_validation(root, bundle.json(controller_ref), git_query=git_query,
                               reuse_context=controller_reuse_context)
        selected_proof = bundle.json(proof.get("selectedSourceProofRef"))
        verify_selected_source_proof(root, fresh_source_root, historical_reference, controller_pin,
                                     selected_proof, git_query=git_query)
    if historical_reference is None:
        current = _source_for_validation(root, source_before, git_query=git_query,
                                         reuse_context=reuse_context)
    else:
        require(reuse_context is None, "historical reference cannot replace source reuse")
        current = _historical_reference_source(root, source_before, historical_reference,
                                               git_query=git_query)
    snapshot_ref = _object(proof["sourceSnapshotRef"], "build source snapshot reference")
    snapshot = bundle.json(snapshot_ref)
    snapshot_records = records_map(snapshot["records"])
    snapshot_digest = hashlib.sha256(json.dumps(snapshot["records"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    require(snapshot_records == current and snapshot.get("digest") == snapshot_digest
            and sha256(bundle.file(snapshot_ref)) == _text(snapshot_ref["sha256"], "source snapshot pin"),
            "build source snapshot differs from current committed source")
    digest(_text(proof.get("buildEnvironmentSha256"), "build environment SHA"))
    tool_versions = _object(proof.get("toolVersions"), "build tool versions")
    actual_environment = dict(os.environ)
    actual_environment["CARGO_TARGET_DIR"] = str(root / "target")
    cargo_tool = resolve_rust_tool(root, "cargo", actual_environment)
    rustc_tool = resolve_rust_tool(root, "rustc", actual_environment)
    require(cargo_tool == resolve_rust_tool(root, "cargo", actual_environment, cwd=harness)
            and rustc_tool == resolve_rust_tool(root, "rustc", actual_environment, cwd=harness),
            "Rust toolchain selection differs between repository and harness")
    validate_rust_tool_pin(proof, "cargo", cargo_tool)
    validate_rust_tool_pin(proof, "rustc", rustc_tool)
    cargo_info = _object(proof.get("cargoExecutable"), "Cargo executable pin")
    cargo_launcher = cargo_tool.launcher
    rustc_launcher = rustc_tool.launcher
    cargo_version = subprocess.check_output([str(cargo_launcher), "-vV"], cwd=root, env=actual_environment, text=True)
    rustc_version = subprocess.check_output([str(rustc_launcher), "-vV"], cwd=root, env=actual_environment, text=True)
    require(tool_versions.get("cargo") == cargo_version and tool_versions.get("rustc") == rustc_version,
            "Cargo/Rustc selected toolchain differs from build receipt")
    config_pins = _objects(proof.get("cargoConfigPins"), "Cargo configuration pins")
    config_paths = [Path(_text(item.get("path"), "Cargo configuration path")) for item in config_pins]
    current_config_paths = _validate_build_environment(proof, root, harness, cargo_launcher, actual_environment)
    require(config_paths == current_config_paths, "Cargo configuration selection differs")
    for item, path in zip(config_pins, config_paths, strict=True):
        bundle.file(item)
        require(path.is_file() and not path.is_symlink() and sha256(path) == _text(item.get("sha256"), "Cargo configuration SHA"),
                "Cargo configuration differs from build receipt")
    raw_pins = _objects(proof.get("rawPins"), "build raw pins")
    raw_by_name = {Path(_text(pin["path"], "raw build path")).name: bundle.file(pin) for pin in raw_pins}
    require(len(raw_by_name) == len(raw_pins) and {"metadata.json", "cargo.jsonl", "guard-cargo.stderr"} <= set(raw_by_name),
            "build raw metadata/Cargo JSON pins absent")
    metadata = _object(json.loads(raw_by_name["metadata.json"].read_text(encoding="utf8"), object_pairs_hook=unique_object),
                       "Cargo metadata")
    build_expected = expected_build(source_root, harness, arm, metadata, actual_environment,
                                    historical_lock=historical_lock)
    require(build_expected.harness == _object(proof["expectedHarness"], "expected harness")
            and build_expected.runtime == _object(proof["expectedRuntime"], "expected runtime"),
            "expected build package records differ")
    selected_binary, artifacts = cargo_build_artifacts(raw_by_name["cargo.jsonl"].read_bytes(), build_expected, root / "target")
    require(artifacts == _object(proof["artifacts"], "build artifacts"), "Cargo JSON artifacts differ from receipt")
    selected = _object(proof.get("selectedBinary"), "selected binary pin")
    frozen = _object(proof.get("frozenBinary"), "frozen binary pin")
    selected_path = _canonical_build_path(selected.get("path"), "selected binary")
    frozen_path = bundle.file(frozen)
    binary_sha = _text(selected.get("sha256"), "selected binary SHA")
    capacity_input = bundle.json(proof["capacityInputRef"])
    require("stateRef" in capacity_input and "protectedRegistryRef" in capacity_input,
            "build capacity input refs are missing")
    registry_ref = _object(capacity_input.get("protectedRegistryRef"), "recorded protected registry")
    state_path, state_sha = _recorded_capacity_state(bundle, capacity_input)
    registry = read_json(bundle.file(registry_ref))
    registry_records = _objects(registry.get("refs"), "recorded protected references")
    protected_paths = [str(Path(_text(record.get("path"), "protected reference path")))
                       for record in registry_records]
    require(registry.get("schema") == "krr-protected-refs-successor-v1"
            and _integer(registry.get("physicalRefCount"), "protected reference count") == len(protected_paths)
            and bool(protected_paths) and len(set(protected_paths)) == len(protected_paths),
            "recorded protected registry differs")
    argv = [_text(value, "build argv item") for value in _array(proof.get("argv"), "build argv")]
    guard_python = _guard_python_from_proof(bundle, proof, root, argv, raw_by_name)
    validate_guarded_build_argv(argv, root, harness, cargo_launcher, arm, state_path, state_sha, protected_paths,
                                guard_python=guard_python)
    require(selected_path == selected_binary
            and sha256(frozen_path) == binary_sha and frozen.get("sha256") == binary_sha,
            "selected/frozen binary differs from Cargo artifact")
    return {"arm": arm, "binarySha256": binary_sha, "head": _text(source_before["head"], "source HEAD"),
            "sourceSnapshotSha256": _text(snapshot_ref["sha256"], "source snapshot SHA"),
            "lockSha256": historical_lock[1] if historical_lock is not None else LOCK_SHA,
            "buildArtifactSha256": sha256(proof_path),
            "cargoExecutableSha256": _text(cargo_info["sha256"], "Cargo executable SHA"),
            "rustcExecutableSha256": sha256(rustc_tool.executable),
            "buildEnvironmentSha256": proof["buildEnvironmentSha256"],
            "toolVersions": proof["toolVersions"], "cargoConfigPins": proof["cargoConfigPins"],
            "cargoLauncher": proof["cargoLauncher"], "rustcLauncher": proof["rustcLauncher"],
            "guardPython": proof["guardPython"]}
