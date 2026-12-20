from __future__ import annotations

from pathlib import Path
from pathlib import PurePosixPath
from collections.abc import Mapping
from html_evidence_binary import _logical_absolute_path
from html_evidence_bundle import Bundle
from html_evidence_policy import HARNESS_ROOT, LOCK_SHA, baseline_arm_id
from html_evidence_provenance import _required_context_input_refs, validate_context_input_refs
from html_evidence_types import JsonObject
from html_evidence_values import _object, _objects, _text, require


def planned_execution_inputs(root: Path, expected: JsonObject,
                             binaries: Mapping[str, JsonObject]) -> list[JsonObject]:
    arms = _object(expected["arms"], "expected arms")
    baseline = baseline_arm_id(expected)
    require(set(binaries) == {"baseline", "candidate"}, "execution binary roles differ")
    refs: list[JsonObject] = []
    for role, raw_arm in (("baseline", baseline), ("candidate", "candidate")):
        binary = binaries[role]
        arm = _object(arms[raw_arm], "expected arm")
        require(binary.get("sha256") == arm.get("binary_sha256"), "execution binary role differs")
        refs.append(binary)
        refs.append(_object(arm.get("build_artifact_ref"), "execution build artifact"))
    contract = expected.get("referenceParent")
    if isinstance(contract, dict) and contract.get("referenceKind") == "fresh-history-source":
        source_refs = _objects(contract.get("sourceRefs"), "fresh reference source refs")
        require(len(source_refs) == 4, "fresh reference source ref inventory differs")
        refs.extend(source_refs)
    catalog = expected.get("catalogCondition")
    fixture = (_text(_object(catalog, "catalog condition")["fixture_path"], "fixture path")
               if catalog is not None else str(root / "tests/fixtures/html/interaction-fidelity.html"))
    refs.extend([{"path": fixture, "sha256": expected["fixture_sha256"]},
                 {"path": str(root / HARNESS_ROOT / "Cargo.lock"), "sha256": LOCK_SHA}])
    return refs


def authenticated_measurement_input_refs(
    root: Path, before_context: JsonObject, expected: JsonObject, snapshot: JsonObject,
    capture: JsonObject | None, links: list[JsonObject], provenance: list[JsonObject],
    binaries: Mapping[str, JsonObject],
) -> dict[str, JsonObject]:
    """Return only references authenticated by the existing context validator.

    The caller must obtain capture, link and provenance references through the
    existing catalog validators before calling this function.
    """
    require((capture is not None) == (expected.get("catalogCondition") is not None),
            "measurement catalog capture role differs")
    require(capture is not None or not links and not provenance,
            "unexpected measurement input role")
    execution_inputs = planned_execution_inputs(root, expected, binaries)
    validated = validate_context_input_refs(before_context, expected, snapshot, capture,
                                             links, provenance, execution_inputs)
    refs = _required_context_input_refs(expected, snapshot, capture, links, provenance,
                                        execution_inputs)
    paths = {_text(ref["path"], "input reference path") for ref in refs}
    return {path: {"path": path, "sha256": validated[path]["sha256"]} for path in sorted(paths)}


def require_execution_binary_role(row: JsonObject, binary: JsonObject) -> None:
    require(row.get("executable") == binary.get("path")
            and row.get("executable_sha256") == binary.get("sha256"),
            "execution binary differs from role proof")


def execution_binary_refs(bundle: Bundle, expected: JsonObject,
                          validated_builds: Mapping[str, JsonObject] | None) -> dict[str, JsonObject]:
    arms = _object(expected["arms"], "expected arms")
    baseline = baseline_arm_id(expected)
    binaries = {role: _object(bundle.json(_object(arms[arm], "expected arm")
                                         ["build_artifact_ref"]).get("frozenBinary"), "execution frozen binary")
                for role, arm in (("baseline", baseline), ("candidate", "candidate"))}
    contract = expected.get("referenceParent")
    if not isinstance(contract, dict) or contract.get("referenceKind") != "accepted-history-candidate":
        return binaries
    if validated_builds is None or "baseline" not in validated_builds:
        raise ValueError("verified reference parent build is missing")
    build = validated_builds["baseline"]
    arm = _object(arms[baseline], "expected baseline")
    wrapper_ref = _object(arm.get("build_artifact_ref"), "reference wrapper")
    require(wrapper_ref == contract.get("wrapperRef")
            and wrapper_ref.get("sha256") == build.get("buildArtifactSha256"),
            "reference wrapper validation differs")
    wrapper = bundle.json(wrapper_ref)
    manifest_ref = _object(wrapper.get("sourceBundleManifest"), "historical manifest")
    manifest = bundle.json(manifest_ref)
    require(manifest.get("schema") == "krr-html-performance-release-bundle-v1"
            and manifest.get("head") == build.get("head"), "historical manifest identity differs")
    frozen = binaries["baseline"]
    require(frozen.get("sha256") == build.get("binarySha256") == arm.get("binary_sha256"),
            "reference binary identity differs")
    rows = [row for row in _objects(manifest.get("files"), "historical manifest files")
            if row.get("originalPath") == frozen.get("path") and row.get("sha256") == frozen.get("sha256")]
    require(len(rows) == 1, "historical binary transport differs")
    relative = _text(rows[0].get("relativePath"), "historical binary transport path")
    relative_path = PurePosixPath(relative)
    require(bool(relative_path.parts) and not relative_path.is_absolute() and relative_path.as_posix() == relative
            and all(part not in {".", ".."} for part in relative_path.parts),
            "historical binary transport path differs")
    _, manifest_path = _logical_absolute_path(manifest_ref.get("path"), "historical manifest path")
    require(manifest_path.name == "bundle.json", "historical manifest path differs")
    recorded = {"path": str(manifest_path.parent.joinpath(*relative_path.parts)), "sha256": frozen["sha256"]}
    bundle.file(frozen)
    bundle.file(recorded)
    binaries["baseline"] = recorded
    return binaries
