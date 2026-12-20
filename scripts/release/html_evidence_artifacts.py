from __future__ import annotations

import json
import os
from pathlib import Path
from collections.abc import Mapping
from html_evidence_closure import _canonical_build_path
from html_evidence_types import ExpectedBuild, FileReader, JsonObject
from html_evidence_values import _array, _integer, _object, _objects, _text, require, sha256, unique_object


def cargo_build_artifacts(raw: bytes, expected: ExpectedBuild, target: Path) -> tuple[Path, JsonObject]:
    events: list[JsonObject] = []
    terminal_seen = False
    for line in raw.decode("utf8").splitlines():
        require(not terminal_seen or not line.strip(), "nonterminal build-finished event")
        candidate = line.lstrip()
        if not candidate:
            continue
        starts_object = candidate.startswith("{")
        starts_array = candidate.startswith("[")
        starts_scalar = candidate[0] in '\"tfn-0123456789'
        if not (starts_object or starts_array or starts_scalar):
            continue
        try:
            decoded = json.loads(candidate, object_pairs_hook=unique_object)
        except json.JSONDecodeError:
            require(not starts_object, "malformed Cargo JSON object")
            continue
        event = _object(decoded, "Cargo JSON event")
        reason = _text(event["reason"], "Cargo event reason")
        events.append(event)
        terminal_seen = reason == "build-finished"
    finished = [e for e in events if e.get("reason") == "build-finished"]
    require(len(finished) == 1 and finished[0].get("success") is True
            and events[-1] is finished[0], "unique terminal successful build-finished required")
    selected: list[JsonObject] = []
    binary: Path | None = None
    for package, name in ((expected.runtime, "katana_render_runtime"),
                          (expected.harness, "krr-html-performance-harness")):
        rows = [e for e in events if e.get("reason") == "compiler-artifact"
                and _object(e.get("target"), "artifact target").get("name") == name]
        require(len(rows) == 1, "unique runtime/harness compiler-artifact required")
        artifact = rows[0]
        profile = _object(artifact["profile"], "artifact profile")
        actual_target = _object(artifact["target"], "artifact target")
        expected_targets = [t for t in _objects(package["targets"], "expected targets") if t.get("name") == name]
        require(len(expected_targets) == 1, "expected artifact target differs")
        require(artifact.get("package_id") == package["id"] and artifact.get("manifest_path") == package["manifest_path"]
                and all(actual_target.get(k) == expected_targets[0][k] for k in ("name", "kind", "crate_types", "src_path")),
                "artifact package/origin/target differs")
        require(profile.get("opt_level") == "3" and profile.get("test") is False
                and type(artifact.get("fresh")) is bool, "artifact is not release non-test")
        features = [_text(f, "artifact feature") for f in _array(artifact["features"], "artifact features")]
        if package is expected.runtime:
            require(sorted(features) == sorted(_text(f, "expected runtime feature")
                    for f in _array(package["resolvedFeatures"], "expected runtime features")),
                    "runtime artifact features differ")
        if package is expected.harness:
            require(features == [expected.arm], "harness artifact arm features differ")
            binary = _canonical_build_path(artifact["executable"], "artifact executable")
            require(binary == target / "release/krr-html-performance-harness"
                    and str(binary) in [_text(f, "artifact filename") for f in _array(artifact["filenames"], "artifact filenames")],
                    "artifact executable namespace differs")
        else:
            require(artifact["executable"] is None, "runtime library executable differs")
        selected.append(artifact)
    require(binary is not None, "artifact executable missing")
    return _canonical_build_path(str(binary), "artifact executable"), {
        "runtimeArtifact": selected[0], "binaryArtifact": selected[1], "buildFinished": finished[0]}


def _recorded_capacity_state(bundle: FileReader, capacity_input: JsonObject) -> tuple[Path, str]:
    state_ref = _object(capacity_input.get("stateRef"), "recorded prebuild capacity state")
    state_path = _canonical_build_path(state_ref.get("path"), "recorded capacity state path")
    state_sha = _text(state_ref.get("sha256"), "recorded capacity state SHA")
    bundle.file(state_ref)
    return state_path, state_sha


def _guard_python_from_proof(bundle: FileReader, proof: JsonObject, root: Path, argv: list[str],
                             raw_by_name: Mapping[str, Path]) -> Path:
    python = _object(proof.get("guardPython"), "guard Python pin")
    require(set(python) == {"launcher", "executable"}, "guard Python pin fields differ")
    launcher = _canonical_build_path(python.get("launcher"), "guard Python launcher")
    executable = _object(python.get("executable"), "guard Python executable pin")
    _canonical_build_path(executable.get("path"), "guard Python executable")
    payload = bundle.file(executable)
    require(os.access(payload, os.X_OK), "guard Python executable is not executable")
    lifecycle = bundle.json(proof.get("guardLifecycleRef"))
    identity = _object(lifecycle.get("identity"), "guard process identity")
    pid = _integer(identity.get("pid"), "guard process pid")
    require(pid > 0 and identity.get("sessionId") == pid and identity.get("processGroupId") == pid
            and lifecycle.get("schema") == "krr-performance-command-lifecycle-v1"
            and lifecycle.get("role") == "build" and lifecycle.get("cwd") == str(root)
            and lifecycle.get("argv") == argv and lifecycle.get("exitCode") == 0
            and lifecycle.get("groupClosed") is True and lifecycle.get("rawFdsClosed") is True
            and lifecycle.get("failure") is None and lifecycle.get("cleanupFailure") is None,
            "guard process lifecycle differs")
    require(bool(argv) and argv[0] == str(launcher), "guard Python launcher differs from process argv")
    raw = _objects(lifecycle.get("raw"), "guard lifecycle raw files")
    require(len(raw) == 2 and all(sha256(bundle.file(pin)) == sha256(raw_by_name[name])
            for pin, name in zip(raw, ("cargo.jsonl", "guard-cargo.stderr"), strict=True)),
            "guard process raw output differs")
    return launcher
